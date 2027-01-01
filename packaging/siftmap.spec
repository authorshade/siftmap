# Builds dist/siftmap.exe, see Development in the README.
from importlib.metadata import distributions, version
from pathlib import Path

from PyInstaller.utils.hooks import collect_data_files
from PyInstaller.utils.win32.versioninfo import (
    FixedFileInfo,
    StringFileInfo,
    StringStruct,
    StringTable,
    VarFileInfo,
    VarStruct,
    VSVersionInfo,
)

here = Path(SPECPATH)
number = version("siftmap")
four = tuple(int(part) for part in number.split(".")) + (0,)

details = {
    "FileDescription": "siftmap",
    "ProductName": "siftmap",
    "FileVersion": number,
    "ProductVersion": number,
    "OriginalFilename": "siftmap.exe",
    "LegalCopyright": "MIT License",
}
info = VSVersionInfo(
    ffi=FixedFileInfo(filevers=four, prodvers=four),
    kids=[
        StringFileInfo([StringTable("040904B0", [StringStruct(k, v) for k, v in details.items()])]),
        VarFileInfo([VarStruct("Translation", [0x409, 1200])]),
    ],
)


def write_licenses(target: Path) -> None:
    """The exe contains these packages, so their licenses have to travel with it."""
    parts = []
    for dist in sorted(distributions(), key=lambda d: d.name.lower()):
        texts = [
            f.locate().read_text("utf-8", "replace")
            for f in dist.files or []
            if any(word in f.name.upper() for word in ("LICENSE", "LICENCE", "COPYING", "NOTICE"))
            and f.suffix not in (".py", ".pyc")
        ]
        name = dist.metadata["License-Expression"] or dist.metadata["License"] or ""
        title = f"{dist.name} {dist.version}  {name.splitlines()[0] if name else ''}".rstrip()
        parts.append("\n\n".join([f"{'=' * 70}\n{title}", *texts]))
    target.parent.mkdir(exist_ok=True)
    target.write_text("\n\n".join(parts), "utf-8")


write_licenses(Path(DISTPATH) / "licenses.txt")

analysis = Analysis(
    [str(here / "start.py")],
    datas=collect_data_files("siftmap"),
    hiddenimports=["pi_heif", "fastembed"],
    excludes=["tkinter", "matplotlib", "pandas", "sympy", "torch", "IPython", "pytest"],
)
exe = EXE(
    PYZ(analysis.pure),
    analysis.scripts,
    analysis.binaries,
    analysis.datas,
    name="siftmap",
    icon=str(here / "siftmap.ico"),
    version=info,
    console=False,
    upx=False,
)
