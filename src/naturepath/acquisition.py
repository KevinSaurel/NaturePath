"""Periodic Grove collector. Run with python -m naturepath.acquisition."""
import argparse
import json
import math
import signal
import sys
import threading
import time
from contextlib import ExitStack, closing, contextmanager
from pathlib import Path
from datetime import datetime, timezone

from .hardware import Hardware, SimulatedHardware
from .ownership import hardware_lease
from .sample import DEFAULT_INTERVAL_S, MAX_INTERVAL_S, MIN_INTERVAL_S, level_reference, make_sample


@contextmanager
def open_device(simulate=False):
    """Yield (device, io_lock) for acquisition and future in-process feedback."""
    with ExitStack() as stack:
        if not simulate:
            stack.enter_context(hardware_lease())
        device = SimulatedHardware() if simulate else Hardware()
        stack.enter_context(closing(device))
        yield device, threading.RLock()


def check_config(interval, node_id):
    if not math.isfinite(interval) or not MIN_INTERVAL_S <= interval <= MAX_INTERVAL_S:
        raise ValueError('Interval must be between 0.001 and 86400 seconds')
    if not node_id.strip():
        raise ValueError('Node ID must not be empty')


def collect(device, io_lock, stop, emit, *, node_id, interval=DEFAULT_INTERVAL_S, profile=None,
            monotonic=time.monotonic):
    """Synchronously emit snapshots until stop is set. Skip elapsed deadlines."""
    check_config(interval, node_id)
    reference = level_reference(profile, device.mode)
    deadline = monotonic()
    while not stop.is_set():
        with io_lock:
            readings = device.read()
        emit(make_sample(readings, node_id=node_id, mode=device.mode, now=time.time(),
                         interval=interval, reference=reference))
        deadline += interval
        now = monotonic()
        if now > deadline:
            deadline += (math.floor((now - deadline) / interval) + 1) * interval
        stop.wait(max(0, deadline - now))


def visitor_emit(controller, profile, config, emit, save=None):
    """Classify the same acquisition sample; never open a second device."""
    from .classification import classify

    def publish(sample):
        result = classify(sample, profile, config=config,
                          evaluated_at=datetime.now(timezone.utc).isoformat())
        reason = {'good': 'Low severity', 'caution': 'Use caution',
                  'poor': 'High severity', 'unavailable': 'Data unavailable'}
        if controller is not None:
            controller.update_condition(result['state'], reason=reason[result['state']],
                                        valid_until=result['valid_until'])
        if save is not None:
            save(sample, result)
        if emit is not None:
            emit(sample)
    return publish


def acquisition_parser(description):
    parser = argparse.ArgumentParser(description=description)
    parser.add_argument('--interval', type=float, default=DEFAULT_INTERVAL_S)
    parser.add_argument('--info-display-s', type=float, default=5.0,
                        help='Visitor consultation duration in seconds (default: 5)')
    parser.add_argument('--node-id', default='naturepath-01')
    parser.add_argument('--profile', type=Path, help='Experimental calibration profile JSON')
    return parser


def run(args, emit_sample, *, save=None, adc_domains=None, recorded_summary=None):
    stop = threading.Event()

    def request_stop(signum, frame):
        stop.set()

    try:
        with ExitStack() as stack:
            for sig in (signal.SIGINT, signal.SIGTERM):
                previous = signal.signal(sig, request_stop)
                stack.callback(signal.signal, sig, previous)
            if args.visitor_feedback:
                from .classification import IndexConfig, load_calibration_profile
                from .feedback import VisitorFeedbackController
                profile = load_calibration_profile(args.profile)
                config = IndexConfig(acquisition_interval_s=args.interval, adc_domains=adc_domains)
            device, lock = stack.enter_context(open_device(args.simulate))
            emit = emit_sample
            if args.visitor_feedback:
                controller = VisitorFeedbackController(device, lock=lock, recorded_summary=recorded_summary,
                                                       info_display_s=args.info_display_s)
                stack.callback(controller.stop)
                controller.update_condition('unavailable', valid_until=None)
                controller.start()
                live_controller = controller if recorded_summary is None else None
                emit = visitor_emit(live_controller, profile, config, emit, save)
            collect(device, lock, stop, emit, node_id=args.node_id,
                    interval=args.interval, profile=args.profile)
    except Exception as exc:
        print(f'Acquisition failed: {type(exc).__name__}: {exc}', file=sys.stderr)
        return 1
    return 0


def main(argv=None):
    parser = acquisition_parser(__doc__)
    parser.add_argument('--simulate', action='store_true')
    parser.add_argument('--visitor-feedback', action='store_true',
                        help='Enable local LTCI visitor outputs on the shared device')
    args = parser.parse_args(argv)
    if args.visitor_feedback and args.profile is None:
        parser.error('--visitor-feedback requires --profile')
    try:
        check_config(args.interval, args.node_id)
    except ValueError as exc:
        parser.error(str(exc))

    def output(sample):
        print(json.dumps(sample, allow_nan=False), flush=True)

    return run(args, output)


if __name__ == '__main__':
    sys.exit(main())
