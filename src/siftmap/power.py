import ctypes
import sys
from collections.abc import Iterator
from contextlib import contextmanager

POWER_THROTTLING = 4
EXECUTION_SPEED = 1


@contextmanager
def full_speed() -> Iterator[None]:
    """Keep Windows from moving a scan to the slow cores when its window is in the background.

    On a processor with both kinds of cores that made a scan five times slower.
    """
    _throttling(EXECUTION_SPEED)
    try:
        yield
    finally:
        _throttling(0)  # back to whatever Windows decides


def _throttling(control: int) -> None:
    if sys.platform != "win32":
        return
    kernel32 = ctypes.WinDLL("kernel32")
    kernel32.GetCurrentProcess.restype = ctypes.c_void_p
    # version, which settings we control, and their state: 0 is off
    state = (ctypes.c_ulong * 3)(1, control, 0)
    kernel32.SetProcessInformation(
        ctypes.c_void_p(kernel32.GetCurrentProcess()),
        POWER_THROTTLING,
        ctypes.byref(state),
        ctypes.sizeof(state),
    )
