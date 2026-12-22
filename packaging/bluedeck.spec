# PyInstaller recipe. Run from the project folder: pyinstaller packaging/bluedeck.spec
import os
import re
import sys

from PyInstaller.utils.hooks import collect_submodules

root = os.path.dirname(SPECPATH)
source = os.path.join(root, "src")
version = re.search(r'__version__ = "([\d.]+)"', open(os.path.join(source, "bluedeck", "__init__.py")).read())[1]
hidden = ["pycaw.pycaw", "pycaw.constants"]
info = None
if sys.platform == "win32":
    hidden += collect_submodules("bleak.backends.winrt") + [
        "winrt.windows.foundation", "winrt.windows.foundation.collections", "winrt.windows.storage.streams",
        "winrt.windows.media.control", "winrt.windows.devices.bluetooth", "winrt.windows.devices.radios",
        "winrt.windows.devices.bluetooth.advertisement", "winrt.windows.devices.enumeration",
        "winrt.windows.devices.bluetooth.genericattributeprofile"]
    from PyInstaller.utils.win32.versioninfo import (FixedFileInfo, StringFileInfo, StringStruct, StringTable,
                                                     VarFileInfo, VarStruct, VSVersionInfo)
    numbers = tuple(int(n) for n in version.split(".")) + (0,)
    info = VSVersionInfo(
        ffi=FixedFileInfo(filevers=numbers, prodvers=numbers),
        kids=[StringFileInfo([StringTable("040904B0", [
            StringStruct("FileDescription", "BlueDeck"), StringStruct("ProductName", "BlueDeck"),
            StringStruct("FileVersion", version), StringStruct("ProductVersion", version),
            StringStruct("OriginalFilename", "BlueDeck.exe"),
            StringStruct("LegalCopyright", "MIT licence. Unofficial, not affiliated with oraimo.")])]),
            VarFileInfo([VarStruct("Translation", [1033, 1200])])])

a = Analysis([os.path.join(source, "bluedeck", "__main__.py")], pathex=[source], hiddenimports=hidden,
             datas=[(os.path.join(source, "bluedeck", "web"), "bluedeck/web"),
                    (os.path.join(root, "LICENSE"), "."), (os.path.join(root, "THIRD_PARTY_NOTICES.md"), "."),
                    (os.path.join(root, "licenses"), "licenses")],
             excludes=["tkinter", "unittest", "pydoc", "PIL", "numpy", "setuptools", "pip"])
exe = EXE(PYZ(a.pure), a.scripts, exclude_binaries=True, name="BlueDeck", console=False, upx=False,
          icon=os.path.join(source, "bluedeck", "web", "icon.ico"), version=info)
coll = COLLECT(exe, a.binaries, a.datas, name="BlueDeck", upx=False)
