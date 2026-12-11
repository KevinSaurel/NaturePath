"""Non-blocking visitor feedback controller for LCD, LED bar, buzzer, and button."""
import math
import sqlite3
import threading
import time
from datetime import datetime, timedelta, timezone

_UNSET = object()


def _utc_now():
    return datetime.now(timezone.utc)


def _deadline(value):
    """Accept only explicit UTC ISO timestamps from the classifier."""
    if not isinstance(value, str):
        return None
    try:
        parsed = datetime.fromisoformat(value)
        return parsed if parsed.utcoffset() == timedelta(0) else None
    except (ValueError, OverflowError):
        return None

VALID_CONDITIONS = ('good', 'caution', 'poor', 'unavailable')

# Non-colour-dependent feedback mapping: each state has distinct LCD text,
# distinct LED patterns (steady green/yellow/red; blinking yellow for unavailable),
# and bounded acoustic pulse patterns triggered on button press.
STATE_FEEDBACK_MAPPING = {
    'good': {
        'lcd_title': 'Trail: GOOD',
        'default_reason': 'Low severity',
        'led_mask': 0x3FC,        # 8 upper segments (bits 2..9)
        'blink_alt_mask': None,
        'buzzer_pulses': ((0.08, 0.0),),
    },
    'caution': {
        'lcd_title': 'Trail: CAUTION',
        'default_reason': 'Check conditions',
        'led_mask': 0x002,        # Yellow segment (bit 1)
        'blink_alt_mask': None,
        'buzzer_pulses': ((0.08, 0.08), (0.08, 0.0)),
    },
    'poor': {
        'lcd_title': 'Trail: POOR',
        'default_reason': 'High severity',
        'led_mask': 0x001,        # 1 end segment (bit 0)
        'blink_alt_mask': None,
        'buzzer_pulses': ((0.08, 0.08), (0.08, 0.08), (0.08, 0.0)),
    },
    'unavailable': {
        'lcd_title': 'Trail: UNAVAIL',
        'default_reason': 'Data unavailable',
        'led_mask': 0x002,        # Yellow segment (bit 1)
        'blink_alt_mask': 0x000,  # Blink yellow/off; LCD identifies unavailable
        'buzzer_pulses': ((0.14, 0.0),),
    },
}


def normalize_condition(condition, stale=False):
    """Map unknown, missing, or stale states safely to 'unavailable'."""
    if stale or not condition:
        return 'unavailable'
    normalized = str(condition).strip().lower()
    return normalized if normalized in VALID_CONDITIONS else 'unavailable'


class VisitorFeedbackController:
    """Coordinates visitor button debounce and bounded physical outputs."""

    def __init__(
        self,
        hardware,
        lock=None,
        debounce_s=0.05,
        ack_led_s=0.5,
        info_display_s=5.0,
        blink_interval_s=0.6,
        stale_after_s=None,
        utc_now=_utc_now,
        recorded_summary=None,
    ):
        self.hardware = hardware
        self.lock = lock or threading.RLock()
        self.debounce_s = float(debounce_s)
        self.ack_led_s = float(ack_led_s)
        self.info_display_s = float(info_display_s)
        if not math.isfinite(self.info_display_s) or self.info_display_s <= 0:
            raise ValueError('Display duration must be positive and finite')
        self.blink_interval_s = float(blink_interval_s)
        self.stale_after_s = None if stale_after_s is None else float(stale_after_s)

        self.condition = 'unavailable'
        self.reason = STATE_FEEDBACK_MAPPING['unavailable']['default_reason']
        self.press_count = 0
        self.last_error = None

        self._last_condition_at = None
        self._valid_until = None
        self._utc_now = utc_now
        self._raw_pressed = False
        self._raw_changed_at = None
        self._debounced_pressed = False

        self._buzzer_steps = []
        self._buzzer_phase_until = 0.0
        self._buzzer_active = False

        self._ack_led_until = 0.0
        self._info_until = 0.0
        self._blink_phase = False
        self._last_blink_at = 0.0
        self._stopped = False

        self._recorded_summary = recorded_summary
        self._recorded_count = None
        self._summary_thread = None
        self._thread = None
        self._stop_event = threading.Event()

    def _clear_active_pulses(self):
        self._buzzer_steps = []
        self._buzzer_active = False
        self._buzzer_phase_until = 0.0
        self._ack_led_until = 0.0
        self._info_until = 0.0

    def _safe_reset_outputs(self):
        """Best-effort reset of each actuator independently so one failure cannot leave outputs active."""
        for fn in (
            lambda: self.hardware.set_buzzer(False),
            lambda: self.hardware.set_button_led(False),
            lambda: self.hardware.set_led_bar(0),
            lambda: self.hardware.set_lcd('', ''),
        ):
            try:
                fn()
            except Exception as exc:
                self.last_error = f'{type(exc).__name__}: {exc}'

    def _apply_stale_timeout(self, now):
        if self._recorded_summary is not None:
            return  # Historical captures were validated when the operator saved them.
        deadline_expired = (self._valid_until is not None
                            and self._utc_now() > self._valid_until)
        receipt_expired = (self.stale_after_s is not None
                           and self._last_condition_at is not None
                           and now - self._last_condition_at > self.stale_after_s)
        if self.condition != 'unavailable' and (deadline_expired or receipt_expired):
            self.condition = 'unavailable'
            self.reason = 'Stale trail data'
            self._blink_phase = False
            self._last_blink_at = now

    def update_condition(self, condition, reason=None, stale=False, now=None,
                         *, valid_until=_UNSET):
        """Classifier callers must pass valid_until, including None.

        Omitting it is reserved for explicit manual/fixture feedback, not live
        classifier results. A supplied invalid or expired deadline fails closed.
        """
        ts = time.monotonic() if now is None else float(now)
        resolved = normalize_condition(condition, stale=stale)
        spec = STATE_FEEDBACK_MAPPING[resolved]
        clean_reason = (str(reason).strip() if reason else '') or spec['default_reason']

        with self.lock:
            if self._stopped:
                return self.condition
            deadline = _deadline(valid_until)
            if valid_until is not _UNSET and resolved != 'unavailable':
                if deadline is None:
                    resolved, clean_reason = 'unavailable', 'Data unavailable'
                elif self._utc_now() > deadline:
                    resolved, clean_reason = 'unavailable', 'Stale trail data'
            self._valid_until = deadline if resolved != 'unavailable' else None
            changed = (resolved != self.condition) or (clean_reason != self.reason)
            self.condition = resolved
            self.reason = clean_reason
            self._last_condition_at = ts
            if changed:
                self._blink_phase = False
                self._last_blink_at = ts
            self._render_outputs(ts)
            return self.condition

    def handle_button_sample(self, pressed, now=None):
        """Debounce raw button samples and trigger feedback on rising press edge."""
        ts = time.monotonic() if now is None else float(now)
        raw = bool(pressed)

        with self.lock:
            if self._stopped:
                return False

            if raw != self._raw_pressed:
                self._raw_pressed = raw
                self._raw_changed_at = ts

            if (
                self._raw_pressed != self._debounced_pressed
                and self._raw_changed_at is not None
                and (ts - self._raw_changed_at) >= self.debounce_s
            ):
                self._debounced_pressed = self._raw_pressed
                if self._debounced_pressed:
                    self._trigger_visitor_feedback(ts)
                    return True
            return False

    def _trigger_visitor_feedback(self, now):
        self._apply_stale_timeout(now)
        self._last_blink_at = now
        self._blink_phase = False
        self.press_count += 1
        spec = STATE_FEEDBACK_MAPPING[self.condition]
        self._ack_led_until = now + self.ack_led_s
        self._info_until = now + self.info_display_s

        # Build bounded non-blocking (on_duration, off_duration) pulse queue.
        self._buzzer_steps = [(float(on_s), float(off_s)) for on_s, off_s in spec['buzzer_pulses'] if on_s > 0]
        if self._buzzer_steps:
            on_s, _ = self._buzzer_steps[0]
            self._buzzer_active = True
            self._buzzer_phase_until = now + on_s
        else:
            self._buzzer_active = False
            self._buzzer_phase_until = 0.0

        self._render_outputs(now)

    def _advance_buzzer(self, now):
        if not self._buzzer_steps:
            self._buzzer_active = False
            return
        while self._buzzer_steps and now >= self._buzzer_phase_until:
            on_s, off_s = self._buzzer_steps[0]
            if self._buzzer_active:
                if off_s > 0:
                    self._buzzer_active = False
                    self._buzzer_phase_until += off_s
                else:
                    self._buzzer_steps.pop(0)
                    if self._buzzer_steps:
                        next_on, _ = self._buzzer_steps[0]
                        self._buzzer_active = True
                        self._buzzer_phase_until += next_on
                    else:
                        self._buzzer_active = False
            else:
                self._buzzer_steps.pop(0)
                if self._buzzer_steps:
                    next_on, _ = self._buzzer_steps[0]
                    self._buzzer_active = True
                    self._buzzer_phase_until += next_on
                else:
                    self._buzzer_active = False

    def _render_outputs(self, now):
        self._apply_stale_timeout(now)
        spec = STATE_FEEDBACK_MAPPING[self.condition]

        if now >= self._info_until:
            self._clear_active_pulses()
            self._safe_reset_outputs()
            return
        if spec['blink_alt_mask'] is not None:
            if self._last_blink_at == 0.0:
                self._last_blink_at = now
            elif (now - self._last_blink_at) >= self.blink_interval_s:
                self._blink_phase = not self._blink_phase
                self._last_blink_at = now
            mask = spec['blink_alt_mask'] if self._blink_phase else spec['led_mask']
        else:
            mask = spec['led_mask']

        line1 = spec['lcd_title']
        if self._recorded_summary is not None:
            line1 = {
                'good': 'Trail: Good',
                'caution': 'Trail: Caution',
                'poor': 'Trail: Poor',
                'unavailable': 'Trail: Unknown',
            }[self.condition]
        # Keep the entire condition label visible on the 16-column LCD.
        # The integrated button LED already acknowledges the press.

        try:
            self.hardware.set_buzzer(self._buzzer_active)
            self.hardware.set_button_led(now < self._ack_led_until)
            self.hardware.set_led_bar(mask)
            self.hardware.set_lcd(line1, self.reason)
            self.last_error = None
        except Exception as exc:
            self.last_error = f'{type(exc).__name__}: {exc}'
            self._clear_active_pulses()
            self._safe_reset_outputs()

    def tick(self, now=None, poll_button=True):
        """Advance button debounce, buzzer pulses, and blink timers under self.lock."""
        ts = time.monotonic() if now is None else float(now)
        triggered = False

        with self.lock:
            if self._stopped:
                return False

            if poll_button and hasattr(self.hardware, 'read_button'):
                try:
                    reading = self.hardware.read_button()
                except Exception as exc:
                    self.last_error = f'{type(exc).__name__}: {exc}'
                    self._clear_active_pulses()
                    self._apply_stale_timeout(ts)
                    self._safe_reset_outputs()
                    return False
                if not reading.get('ok'):
                    self.last_error = str(reading.get('error', 'Button unavailable'))
                    self._clear_active_pulses()
                    self._apply_stale_timeout(ts)
                    self._safe_reset_outputs()
                    return False
                triggered = self.handle_button_sample(reading.get('pressed', False), now=ts)

            self._advance_buzzer(ts)
            self._render_outputs(ts)
        return triggered

    def _refresh_recorded(self):
        # Read outside the hardware lock. The button worker renders the snapshot.
        try:
            summary = self._recorded_summary()
            count = summary['recorded_count']
            state = summary['state']
            if summary['first_poor']:
                distance = summary['first_poor']['distance_m']
                reason = f"Danger at {distance}m"
            elif summary['first_caution']:
                distance = summary['first_caution']['distance_m']
                reason = f"Careful at {distance}m"
            elif state == 'good':
                reason = 'Enjoy your walk!'
            elif count == 0:
                reason = 'No trail data'
            else:
                reason = f"{count}/{summary['total_count']} recorded"
        except (sqlite3.Error, OSError, ValueError, LookupError, TypeError):
            count = None
            state, reason = 'unavailable', 'Database error'
        with self.lock:
            if count == 0 and self._recorded_count:
                self._clear_active_pulses()
            if count is not None:
                self._recorded_count = count
            if state != self.condition:
                self._buzzer_steps.clear()
                self._buzzer_active = False
                self._blink_phase = False
            self.condition, self.reason = state, reason

    def start(self, poll_interval_s=0.02):
        """Run non-blocking button/output polling on a background daemon thread."""
        if self._thread and self._thread.is_alive():
            return
        self._stopped = False
        self._stop_event.clear()

        def _worker():
            while not self._stop_event.is_set():
                try:
                    self.tick(poll_button=True)
                except Exception as exc:
                    with self.lock:
                        self.last_error = f'{type(exc).__name__}: {exc}'
                        self._clear_active_pulses()
                        self._safe_reset_outputs()
                self._stop_event.wait(poll_interval_s)

        if self._recorded_summary is not None:
            def read_summaries():
                while not self._stop_event.is_set():
                    self._refresh_recorded()
                    self._stop_event.wait(0.25)

            self._summary_thread = threading.Thread(target=read_summaries, name='naturepath-trail', daemon=True)
            self._summary_thread.start()

        self._thread = threading.Thread(target=_worker, name='naturepath-feedback', daemon=True)
        self._thread.start()

    def stop(self):
        """Stop background polling and leave all outputs in a defined safe state."""
        self._stop_event.set()
        if self._thread and self._thread.is_alive():
            # Do not release the shared hardware while the worker still uses it.
            self._thread.join()
        if self._summary_thread is not None:
            self._summary_thread.join()
        self.shutdown()

    def shutdown(self):
        """Reset buzzer, button LED, LED bar, and LCD to a defined offline state."""
        with self.lock:
            self._stopped = True
            self._clear_active_pulses()
            self._safe_reset_outputs()
