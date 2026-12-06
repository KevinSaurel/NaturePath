"""Integration regressions for the NP-12 completion."""
import unittest
from datetime import datetime, timedelta, timezone
from unittest.mock import Mock, patch

from naturepath.acquisition import visitor_emit
from naturepath.feedback import VisitorFeedbackController
from naturepath.hardware import SimulatedHardware


class FeedbackDeadlineTest(unittest.TestCase):
    def setUp(self):
        self.clock = datetime(2026, 11, 30, 12, 0, tzinfo=timezone.utc)
        self.hw = SimulatedHardware()
        self.ctrl = VisitorFeedbackController(self.hw, utc_now=lambda: self.clock)

    def test_deadline_is_inclusive_and_expires_without_new_sample_or_button(self):
        deadline = (self.clock + timedelta(seconds=1)).isoformat()
        self.ctrl.update_condition('good', valid_until=deadline, now=10)
        self.ctrl.handle_button_sample(True, now=10.1)
        self.ctrl.handle_button_sample(True, now=10.2)
        self.clock += timedelta(seconds=1)
        self.ctrl.tick(now=11, poll_button=False)
        self.assertEqual(self.ctrl.condition, 'good')
        self.clock += timedelta(microseconds=1)
        self.ctrl.tick(now=11.1, poll_button=False)
        self.assertEqual(self.ctrl.condition, 'unavailable')
        self.assertEqual(self.hw.lcd_lines[1].strip(), 'Stale trail data')

    def test_invalid_missing_and_expired_classifier_deadlines(self):
        for value in (None, '', 'not a date', '2026-11-30T12:30:00',
                      '2026-11-30T13:30:00+01:00',
                      (self.clock - timedelta(seconds=1)).isoformat()):
            with self.subTest(value=value):
                self.ctrl.update_condition('poor', valid_until=value, now=10)
                self.assertEqual(self.ctrl.condition, 'unavailable')

    def test_expiry_before_button_and_recovery(self):
        deadline = (self.clock + timedelta(seconds=1)).isoformat()
        self.ctrl.update_condition('poor', valid_until=deadline, now=10)
        self.ctrl.handle_button_sample(True, now=10.1)
        self.clock += timedelta(seconds=2)
        self.ctrl.handle_button_sample(True, now=10.2)
        self.assertEqual(self.ctrl.condition, 'unavailable')
        deadline = (self.clock + timedelta(seconds=2)).isoformat()
        self.ctrl.update_condition('caution', valid_until=deadline, now=10.3)
        self.assertEqual(self.ctrl.condition, 'caution')
        self.assertEqual(self.hw.lcd_lines[0].strip(), 'Trail: CAUTION')

    def test_classifier_callback_forwards_absolute_deadline_and_sample(self):
        controller, emit, profile, config = Mock(), Mock(), object(), object()
        deadline = self.clock.isoformat()
        sample = {'timestamp': deadline}
        with patch('naturepath.classification.classify', return_value={
            'state': 'poor', 'valid_until': deadline}) as classify:
            visitor_emit(controller, profile, config, emit)(sample)
        self.assertIs(classify.call_args.args[0], sample)
        self.assertIs(classify.call_args.kwargs['config'], config)
        controller.update_condition.assert_called_once_with(
            'poor', reason='High severity', valid_until=deadline)
        emit.assert_called_once_with(sample)

    def test_button_read_error_does_not_leave_buzzer_running(self):
        self.ctrl.update_condition('poor', now=1)
        self.ctrl.handle_button_sample(True, now=1.1)
        self.ctrl.handle_button_sample(True, now=1.2)
        self.assertTrue(self.hw.buzzer_on)
        self.hw.read_button = lambda: {'ok': False, 'error': 'disconnected'}
        self.ctrl.tick(now=1.3)
        self.assertFalse(self.hw.buzzer_on)
        self.assertEqual(self.hw.led_bar_mask, 0)
        self.assertEqual(self.hw.lcd_lines[1].strip(), '')
