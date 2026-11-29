"""Non-blocking visitor feedback controller for LCD, LED bar, buzzer, and button."""
import threading
import time

VALID_CONDITIONS = ('good', 'caution', 'poor', 'unavailable')

# Non-colour-dependent feedback mapping: each state has distinct LCD text,
# distinct LED segment count/position (plus temporal blink for unavailable),
# and bounded acoustic pulse patterns triggered on button press.
STATE_FEEDBACK_MAPPING = {
    'good': {
        'lcd_title': 'Trail: GOOD',
        'default_reason': 'Clear conditions',
        'led_mask': 0x3FC,        # 8 upper segments (bits 2..9)
        'blink_alt_mask': None,
        'buzzer_pulses': ((0.08, 0.0),),
    },
    'caution': {
        'lcd_title': 'Trail: CAUTION',
        'default_reason': 'Check conditions',
        'led_mask': 0x00E,        # 3 lower-mid segments (bits 1..3)
        'blink_alt_mask': None,
        'buzzer_pulses': ((0.08, 0.08), (0.08, 0.0)),
    },
    'poor': {
        'lcd_title': 'Trail: POOR',
        'default_reason': 'Unsafe trail',
        'led_mask': 0x001,        # 1 end segment (bit 0)
        'blink_alt_mask': None,
        'buzzer_pulses': ((0.08, 0.08), (0.08, 0.08), (0.08, 0.0)),
    },
    'unavailable': {
        'lcd_title': 'Trail: UNAVAIL',
        'default_reason': 'Data unavailable',
        'led_mask': 0x2AA,        # Alternating odd segments (1010101010)
        'blink_alt_mask': 0x155,  # Alternating even segments (0101010101)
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
        info_display_s=4.0,
        blink_interval_s=0.6,
        stale_after_s=None,
    ):
        self.hardware = hardware
        self.lock = lock or threading.RLock()
        self.debounce_s = float(debounce_s)
        self.ack_led_s = float(ack_led_s)
        self.info_display_s = float(info_display_s)
        self.blink_interval_s = float(blink_interval_s)
        self.stale_after_s = None if stale_after_s is None else float(stale_after_s)

        self.condition = 'unavailable'
        self.reason = STATE_FEEDBACK_MAPPING['unavailable']['default_reason']
        self.press_count = 0
        self.last_error = None

        self._last_condition_at = None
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

        self._thread = None
        self._stop_event = threading.Event()

    def _clear_active_pulses(self):
        self._buzzer_steps = []
        self._buzzer_active = False
        self._buzzer_phase_until = 0.0
        self._ack_led_until = 0.0
        self._info_until = 0.0

    def _safe_reset_outputs(self, lcd_line2='Output error'):
        """Best-effort reset of each actuator independently so one failure cannot leave outputs active."""
        for fn in (
            lambda: self.hardware.set_buzzer(False),
            lambda: self.hardware.set_button_led(False),
            lambda: self.hardware.set_led_bar(0),
            lambda: self.hardware.set_lcd('NaturePath', lcd_line2),
        ):
            try:
                fn()
            except Exception:
                pass

    def _apply_stale_timeout(self, now):
        if (
            self.stale_after_s is not None
            and self._last_condition_at is not None
            and (now - self._last_condition_at) > self.stale_after_s
            and self.condition != 'unavailable'
        ):
            self.condition = 'unavailable'
            self.reason = 'Stale trail data'
            self._blink_phase = False
            self._last_blink_at = now

    def update_condition(self, condition, reason=None, stale=False, now=None):
        """Update current trail condition without sounding the buzzer."""
        ts = time.monotonic() if now is None else float(now)
        resolved = normalize_condition(condition, stale=stale)
        spec = STATE_FEEDBACK_MAPPING[resolved]
        clean_reason = (str(reason).strip() if reason else '') or spec['default_reason']

        with self.lock:
            if self._stopped:
                return self.condition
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
        if now < self._info_until:
            line1 = f"{spec['lcd_title'][:12]} BTN"

        try:
            self.hardware.set_buzzer(self._buzzer_active)
            self.hardware.set_button_led(now < self._ack_led_until)
            self.hardware.set_led_bar(mask)
            self.hardware.set_lcd(line1, self.reason)
            self.last_error = None
        except Exception as exc:
            self.last_error = f'{type(exc).__name__}: {exc}'
            self._clear_active_pulses()
            self._safe_reset_outputs(lcd_line2='Output error')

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
                    self._safe_reset_outputs(lcd_line2='Input error')
                    return False
                if reading.get('ok'):
                    triggered = self.handle_button_sample(reading.get('pressed', False), now=ts)

            self._advance_buzzer(ts)
            self._render_outputs(ts)
        return triggered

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
                        self._safe_reset_outputs(lcd_line2='Output error')
                self._stop_event.wait(poll_interval_s)

        self._thread = threading.Thread(target=_worker, name='naturepath-feedback', daemon=True)
        self._thread.start()

    def stop(self):
        """Stop background polling and leave all outputs in a defined safe state."""
        self._stop_event.set()
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=1.0)
        self.shutdown()

    def shutdown(self):
        """Reset buzzer, button LED, LED bar, and LCD to a defined offline state."""
        with self.lock:
            self._stopped = True
            self._clear_active_pulses()
            self._safe_reset_outputs(lcd_line2='System offline')