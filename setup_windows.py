"""Install public dependencies locally. Never copy device state from another PC."""
from pathlib import Path
import hashlib
import io
import json
import os
import subprocess
import sys
import urllib.request
import venv
import zipfile

ROOT = Path(__file__).resolve().parent
WORK = ROOT / "work"
IPH = WORK / "iph" / "iph.exe"
URL = "https://github.com/HyunSeob/iphone-cli/releases/download/v0.1.21/iph-windows-x86_64.zip"
SHA256 = "6ec3e47de979b3940f70e46a58d6f9919b56124034311317b3830299d8d03da8"


def install_cli(data):
    if hashlib.sha256(data).hexdigest() != SHA256:
        raise SystemExit("Unexpected iphone-cli checksum. Installation stopped.")
    IPH.parent.mkdir(exist_ok=True, parents=True)
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        for name in ("LICENSE", "LICENSE.idevice", "LICENSE.jktcp", "iph.exe"):
            (IPH.parent / name).write_bytes(z.read(name))


def bind():
    os.environ.update(IPH_STATE_DIR=str(WORK / "state"), IPH_CONFIG_DIR=str(WORK / "config"))
    devices = json.loads(subprocess.check_output([IPH, "devices"], timeout=20))["devices"]
    paired = [d for d in devices if d.get("connection") == "usb" and d.get("paired")]
    if len(paired) != 1 or not paired[0].get("model", "").startswith("iPad"):
        raise SystemExit("Connect exactly one trusted USB iPad, unlock it, then run setup_windows.py --bind.")
    target = WORK / "target.txt"
    if target.exists() and target.read_text(encoding="utf-8-sig").strip() != paired[0]["udid"]:
        raise SystemExit("Different device. Stop the console and remove work/target.txt only if switching devices.")
    target.write_text(paired[0]["udid"], encoding="utf-8")
    print("USB iPad selected. Run app\\Open-iPad.cmd.")


if __name__ == "__main__":
    if sys.platform != "win32":
        raise SystemExit("Windows only")
    if sys.argv[1:] == ["--bind"]:
        if not IPH.exists():
            raise SystemExit("Run setup_windows.py first.")
    elif sys.argv[1:]:
        raise SystemExit("Usage: python setup_windows.py [--bind]")
    else:
        WORK.mkdir(exist_ok=True)
        venv.create(WORK / "v", with_pip=True)
        python = WORK / "v" / "Scripts" / "python.exe"
        subprocess.check_call([python, "-m", "pip", "install", "-r", ROOT / "requirements.txt"])
        with urllib.request.urlopen(URL, timeout=90) as response:
            install_cli(response.read())
    bind()
