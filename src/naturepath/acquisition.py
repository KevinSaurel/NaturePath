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


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--simulate', action='store_true')
    parser.add_argument('--interval', type=float, default=DEFAULT_INTERVAL_S)
    parser.add_argument('--node-id', default='naturepath-01')
    parser.add_argument('--profile', type=Path, help='Experimental calibration profile JSON')
    args = parser.parse_args(argv)
    try:
        check_config(args.interval, args.node_id)
    except ValueError as exc:
        parser.error(str(exc))
    stop = threading.Event()

    def request_stop(signum, frame):
        stop.set()

    def output(sample):
        print(json.dumps(sample, allow_nan=False), flush=True)

    try:
        with ExitStack() as stack:
            for sig in (signal.SIGINT, signal.SIGTERM):
                previous = signal.signal(sig, request_stop)
                stack.callback(signal.signal, sig, previous)
            device, lock = stack.enter_context(open_device(args.simulate))
            collect(device, lock, stop, output, node_id=args.node_id,
                    interval=args.interval, profile=args.profile)
    except Exception as exc:
        print(f'Acquisition failed: {type(exc).__name__}: {exc}', file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())
