"""Moving files to the system trash, and refusing when they would not land there.

On Windows the shell deletes a file for good, without a word, when the drive has no
recycle bin, when the bin is switched off, or when the file does not fit in it.
"""

import os
import shutil
import sys
from pathlib import Path

from send2trash import send2trash

DRIVE_FIXED = 3
_BIN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Explorer\BitBucket\Volume"


class TrashError(Exception):
    pass


def move_to_trash(path: Path) -> None:
    if sys.platform == "win32":
        reason = _windows_problem(path)
        if reason:
            raise TrashError(reason)
    try:
        send2trash(str(path))
    except OSError as exc:
        raise TrashError(exc.strerror or str(exc)) from exc
    if path.exists():
        raise TrashError("The file is still there, it may be open in another program")


def _windows_problem(path: Path) -> str | None:
    import ctypes
    import winreg

    kernel32 = ctypes.windll.kernel32
    mount = ctypes.create_unicode_buffer(1024)
    if not kernel32.GetVolumePathNameW(str(path), mount, len(mount)):
        return "Could not tell which drive the file is on"
    if kernel32.GetDriveTypeW(mount.value) != DRIVE_FIXED:
        return "This drive has no recycle bin, the file would be lost for good"

    # Until the user changes something Windows uses about 5% of the drive.
    capacity = shutil.disk_usage(mount.value).total // 20
    volume = ctypes.create_unicode_buffer(64)
    if kernel32.GetVolumeNameForVolumeMountPointW(mount.value, volume, len(volume)):
        guid = volume.value[volume.value.index("{") : volume.value.index("}") + 1]
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, rf"{_BIN_KEY}\{guid}") as key:
                if _value(winreg, key, "NukeOnDelete"):
                    return "The recycle bin is turned off for this drive"
                megabytes = _value(winreg, key, "MaxCapacity")
                if megabytes:
                    capacity = megabytes * 1024 * 1024
        except FileNotFoundError:
            pass
    if os.path.getsize(path) >= capacity:
        return "The file is larger than the recycle bin, it would be lost for good"
    return None


def _value(winreg, key, name: str) -> int:
    try:
        return int(winreg.QueryValueEx(key, name)[0])
    except (FileNotFoundError, ValueError, TypeError):
        return 0
