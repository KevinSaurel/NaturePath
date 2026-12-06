import threading
import time
import unittest

from naturepath.feedback import (
    STATE_FEEDBACK_MAPPING,
    VisitorFeedbackController,
    normalize_condition,
)
from unittest.mock import Mock

from naturepath.hardware import Hardware, SimulatedHardware


class _SpyRLock:
    def __init__(self):
        self._lock = threading.RLock()
        self.depth = 0

    def __enter__(self):
        self._lock.acquire()
        self.depth += 1
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        self.depth -= 1
        self._lock.release()
        return False


class VisitorFeedbackTest(unittest.TestCase):
    def test_all_four_states_have_distinct_non_colour_outputs(self):
        masks = {}
        titles = {}
        for state in ('good', 'caution', 'poor', 'unavailable'):
            hw = SimulatedHardware()
            ctrl = VisitorFeedbackController(hw)
            ctrl.update_condition(state, reason=f'Reason {state}', now=1.0)
            self.assertEqual(hw.led_bar_mask, 0)
            self.assertFalse(any(line.strip() for line in hw.lcd_lines))
            ctrl.handle_button_sample(True, now=1.1)
            self.assertTrue(ctrl.handle_button_sample(True, now=1.2))
            masks[state] = (hw.led_bar_mask, STATE_FEEDBACK_MAPPING[state]['blink_alt_mask'])
            titles[state] = hw.lcd_lines[0].strip()
            self.assertEqual(hw.lcd_lines[1].strip(), f'Reason {state}'[:16])
            self.assertTrue(hw.buzzer_on)
            ctrl.tick(now=6.2, poll_button=False)
            self.assertFalse(any(line.strip() for line in hw.lcd_lines))
            self.assertEqual(hw.led_bar_mask, 0)
            self.assertFalse(hw.buzzer_on or hw.button_led_on)

        self.assertEqual(masks, {'good': (0x3FC, None), 'caution': (0x002, None),
                                 'poor': (0x001, None), 'unavailable': (0x002, 0x000)})
        self.assertEqual(len(set(masks.values())), 4)
        self.assertEqual(len(set(titles.values())), 4)

    def test_unavailable_blinks_temporally_and_handles_stale_or_invalid_states(self):
        hw = SimulatedHardware()
        ctrl = VisitorFeedbackController(hw, blink_interval_s=0.5)

        self.assertEqual(normalize_condition('good', stale=True), 'unavailable')
        self.assertEqual(normalize_condition('unknown_state'), 'unavailable')

        ctrl.update_condition('good', stale=True, now=10.0)
        ctrl.handle_button_sample(True, now=9.9)
        ctrl.handle_button_sample(True, now=10.0)
        first_mask = hw.led_bar_mask
        self.assertEqual(first_mask, STATE_FEEDBACK_MAPPING['unavailable']['led_mask'])
        self.assertNotEqual(first_mask, 0)
        self.assertNotEqual(first_mask, STATE_FEEDBACK_MAPPING['good']['led_mask'])

        ctrl.tick(now=10.6, poll_button=False)
        second_mask = hw.led_bar_mask
        self.assertEqual(second_mask, STATE_FEEDBACK_MAPPING['unavailable']['blink_alt_mask'])
        self.assertEqual(second_mask, 0)
        self.assertNotEqual(first_mask, second_mask)
        ctrl.tick(now=11.2, poll_button=False)
        self.assertEqual(hw.led_bar_mask, 0x002)

    def test_button_debounce_and_repeated_presses_trigger_bounded_buzzer(self):
        hw = SimulatedHardware()
        ctrl = VisitorFeedbackController(hw, debounce_s=0.05, ack_led_s=0.4)
        ctrl.update_condition('poor', reason='Steep wet slope', now=1.0)

        # Short bounce pulse (< 50 ms) must be ignored
        self.assertFalse(ctrl.handle_button_sample(True, now=1.10))
        self.assertFalse(ctrl.handle_button_sample(False, now=1.12))
        self.assertEqual(ctrl.press_count, 0)
        self.assertFalse(hw.buzzer_on)

        # Valid press held >= 50 ms triggers once, even if held longer
        self.assertFalse(ctrl.handle_button_sample(True, now=1.20))
        self.assertTrue(ctrl.handle_button_sample(True, now=1.26))
        self.assertFalse(ctrl.handle_button_sample(True, now=1.40))
        self.assertEqual(ctrl.press_count, 1)
        self.assertTrue(hw.buzzer_on)
        self.assertTrue(hw.button_led_on)

        # Advance clock past all 3 bounded pulses (3 * 0.08 + 2 * 0.08 = 0.40s)
        for step in range(1, 15):
            ctrl.tick(now=1.26 + step * 0.04, poll_button=False)

        self.assertFalse(hw.buzzer_on)
        self.assertFalse(hw.button_led_on)

        # Release and press a second time -> triggers reliably again
        ctrl.handle_button_sample(False, now=2.00)
        ctrl.handle_button_sample(False, now=2.06)
        ctrl.handle_button_sample(True, now=2.10)
        self.assertTrue(ctrl.handle_button_sample(True, now=2.16))
        self.assertEqual(ctrl.press_count, 2)
        self.assertTrue(hw.buzzer_on)

        ctrl.tick(now=3.00, poll_button=False)
        self.assertFalse(hw.buzzer_on)

    def test_actuator_exception_resets_outputs_safely_and_keeps_worker_alive(self):
        hw = SimulatedHardware()
        ctrl = VisitorFeedbackController(hw, debounce_s=0.02, ack_led_s=1.0)
        ctrl.update_condition('poor', reason='Steep slope', now=1.0)

        ctrl.handle_button_sample(True, now=1.10)
        ctrl.handle_button_sample(True, now=1.15)
        self.assertTrue(hw.buzzer_on)
        self.assertTrue(hw.button_led_on)

        def failing_lcd(line1, line2=''):
            raise OSError('Simulated I2C bus failure')

        hw.set_lcd = failing_lcd
        ctrl.start(poll_interval_s=0.01)
        time.sleep(0.05)

        self.assertTrue(ctrl._thread.is_alive())
        self.assertFalse(hw.buzzer_on)
        self.assertFalse(hw.button_led_on)
        self.assertEqual(hw.led_bar_mask, 0)
        self.assertIn('OSError', ctrl.last_error)

        ctrl.stop()

    def test_tick_holds_lock_during_button_read_and_auto_degrades_when_stale(self):
        hw = SimulatedHardware()
        spy_lock = _SpyRLock()
        lock_depths = []

        orig_read_button = hw.read_button

        def tracked_read_button():
            lock_depths.append(spy_lock.depth)
            return orig_read_button()

        hw.read_button = tracked_read_button
        ctrl = VisitorFeedbackController(hw, lock=spy_lock, stale_after_s=2.0)

        ctrl.update_condition('good', reason='Dry trail', now=10.0)
        ctrl.tick(now=11.0, poll_button=True)
        self.assertEqual(lock_depths, [1])
        self.assertEqual(ctrl.condition, 'good')

        # Advancing past stale_after_s degrades automatically to 'unavailable'
        ctrl.handle_button_sample(True, now=12.2)
        ctrl.handle_button_sample(True, now=12.3)
        ctrl.tick(now=12.5, poll_button=False)
        self.assertEqual(ctrl.condition, 'unavailable')
        self.assertEqual(hw.lcd_lines[0].strip(), 'Trail: UNAVAIL')
        self.assertEqual(hw.lcd_lines[1].strip(), 'Stale trail data')

    def test_same_message_reappears_after_custom_timeout_on_cached_lcd(self):
        lcd = Hardware.__new__(Hardware)
        lcd.bus, lcd.lcd_ready, lcd.lcd_lines = Mock(), True, None
        hw = SimulatedHardware()
        hw.set_lcd = lcd.set_lcd
        ctrl = VisitorFeedbackController(hw, info_display_s=0.5)
        ctrl.update_condition('good', now=1)
        for start in (2, 4):
            ctrl.handle_button_sample(False, now=start - 0.2)
            ctrl.handle_button_sample(False, now=start - 0.1)
            ctrl.handle_button_sample(True, now=start)
            self.assertTrue(ctrl.handle_button_sample(True, now=start + 0.1))
            self.assertEqual(lcd.lcd_lines[0].strip(), 'Trail: GOOD')
            ctrl.tick(now=start + 0.6, poll_button=False)
            self.assertEqual(lcd.lcd_lines, (' ' * 16, ' ' * 16))
            lcd.bus.reset_mock()
            ctrl.tick(now=start + 0.7, poll_button=False)
            lcd.bus.write_byte_data.assert_not_called()

    def test_shutdown_leaves_outputs_in_defined_safe_state(self):
        hw = SimulatedHardware()
        ctrl = VisitorFeedbackController(hw, debounce_s=0.05)
        ctrl.update_condition('caution', reason='Muddy path', now=1.0)
        ctrl.handle_button_sample(True, now=1.10)
        ctrl.handle_button_sample(True, now=1.16)
        self.assertTrue(hw.buzzer_on)
        self.assertTrue(hw.button_led_on)

        ctrl.shutdown()
        hw.close()

        self.assertFalse(hw.buzzer_on)
        self.assertFalse(hw.button_led_on)
        self.assertEqual(hw.led_bar_mask, 0)
        self.assertEqual(hw.lcd_lines[0].strip(), '')
        self.assertEqual(hw.lcd_lines[1].strip(), '')
        self.assertTrue(hw.closed)


if __name__ == '__main__':
    unittest.main()