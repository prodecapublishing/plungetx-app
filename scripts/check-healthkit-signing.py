#!/usr/bin/env python3
"""Confirm HealthKit is in the entitlements, and in an IPA when one is passed."""
import plistlib
import subprocess
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ENT = ROOT / "ios/App/App/App.entitlements"
KEY = "com.apple.developer.healthkit"


def require_file():
    data = plistlib.loads(ENT.read_bytes())
    if data.get(KEY) is not True:
        raise SystemExit(f"{ENT} is missing {KEY}")
    if "com.apple.developer.healthkit.access" in data and data["com.apple.developer.healthkit.access"] not in ([], None):
        raise SystemExit("HealthKit access list must stay empty. Clinical records are not used.")
    workflow = (ROOT / ".github/workflows/ios.yml").read_text()
    archive = workflow.split("xcodebuild archive", 1)[-1].split("xcodebuild", 1)[0]
    if "CODE_SIGNING_ALLOWED=NO" in archive:
        raise SystemExit("The App Store archive disables signing, so HealthKit would not be embedded.")
    if "CODE_SIGN_ENTITLEMENTS=" not in archive and "CODE_SIGN_ENTITLEMENTS" not in archive:
        raise SystemExit("The App Store archive does not pass CODE_SIGN_ENTITLEMENTS.")
    print("HealthKit entitlement is wired into the signed archive.")


def require_ipa(ipa):
    dest = Path(ipa).resolve().parent / "entitlement-check"
    dest.mkdir(exist_ok=True)
    with zipfile.ZipFile(ipa) as zf:
        if not any(name.startswith("Payload/") for name in zf.namelist()):
            raise SystemExit("IPA has no Payload app.")
        zf.extractall(dest)
    app = next(dest.glob("Payload/*.app"))
    out = subprocess.check_output(["codesign", "-d", "--entitlements", ":-", str(app)], stderr=subprocess.STDOUT)
    text = out.decode("utf-8", "replace")
    if KEY not in text:
        raise SystemExit("Signed app is missing com.apple.developer.healthkit.\n" + text[:1500])
    print("Signed IPA contains com.apple.developer.healthkit.")


if __name__ == "__main__":
    require_file()
    if len(sys.argv) > 1:
        require_ipa(sys.argv[1])
