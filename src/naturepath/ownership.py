"""Cross-process Grove ownership shared by acquisition and calibration on Linux."""
import fcntl
import os
from contextlib import ExitStack
from pathlib import Path

SYSTEM_LOCK = Path('/run/lock/naturepath-grove.lock')
CALIBRATION_DIR = Path('data/calibration')


def hardware_lease(directory=CALIBRATION_DIR):
    """Return an acquired lease. Close it only after closing the device."""
    directory.mkdir(parents=True, exist_ok=True)
    with ExitStack() as locks:
        for path in (SYSTEM_LOCK, directory / '.hardware.lock'):
            flags = os.O_RDONLY | os.O_NOFOLLOW
            try:
                fd = os.open(path, flags)
            except FileNotFoundError:
                fd = os.open(path, flags | os.O_CREAT, 0o644)
            locks.callback(os.close, fd)
            try:
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError as exc:
                raise RuntimeError(f'Hardware busy ({path})') from exc
        return locks.pop_all()
