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


MUSIC = (
    "audio/music/first-light.mp3",
    "audio/music/soft-rain.mp3",
    "audio/music/stillness.mp3",
    "audio/music/afterburn.mp3",
)


def healthkit_on(data):
    if not isinstance(data, dict):
        return False
    value = data.get(KEY)
    if value is True or value == 1:
        return True
    ents = data.get("Entitlements") or {}
    value = ents.get(KEY)
    return value is True or value == 1


def require_file():
    data = plistlib.loads(ENT.read_bytes())
    if data.get(KEY) is not True:
        raise SystemExit(f"{ENT} is missing {KEY}")
    if "com.apple.developer.healthkit.access" in data and data["com.apple.developer.healthkit.access"] not in ([], None):
        raise SystemExit("HealthKit access list must stay empty. Clinical records are not used.")
    watch_ent = plistlib.loads((ROOT / "ios/App/Watch/Watch.entitlements").read_bytes())
    if watch_ent.get(KEY) is not True:
        raise SystemExit("ios/App/Watch/Watch.entitlements is missing " + KEY)
    pbx = (ROOT / "ios/App/App.xcodeproj/project.pbxproj").read_text()
    if pbx.count("CODE_SIGN_ENTITLEMENTS = Watch/Watch.entitlements;") < 2:
        raise SystemExit("The watch target does not point at Watch/Watch.entitlements.")
    if pbx.count("CODE_SIGN_ENTITLEMENTS = App/App.entitlements;") < 2:
        raise SystemExit("CODE_SIGN_ENTITLEMENTS does not point at the committed App/App.entitlements.")
    workflow = (ROOT / ".github/workflows/ios.yml").read_text()
    archive = workflow.split("xcodebuild archive", 1)[-1].split("xcodebuild", 1)[0]
    export = workflow.split("-exportArchive", 1)[-1].split("python3", 1)[0]
    if "CODE_SIGNING_ALLOWED=NO" in archive:
        raise SystemExit("The App Store archive disables signing, so HealthKit would not be embedded.")
    if "CODE_SIGN_ENTITLEMENTS=" not in archive and "CODE_SIGN_ENTITLEMENTS" not in archive:
        raise SystemExit("The App Store archive does not pass CODE_SIGN_ENTITLEMENTS.")
    if "CODE_SIGN_STYLE=Manual" not in archive:
        raise SystemExit("The App Store archive is not manual signing.")
    script = (ROOT / "scripts/asc-distribute.py").read_text()
    if "PlungeTXWatch:CODE_SIGN_ENTITLEMENTS=Watch/Watch.entitlements" not in archive:
        raise SystemExit("The App Store archive does not sign the watch app with its entitlements.")
    if "<string>manual</string>" not in script or "com.plungetx.app" not in script or "com.plungetx.app.watchkitapp" not in script:
        raise SystemExit("Export options are not manual, or they do not map com.plungetx.app.")
    if "ExportOptions.plist" not in export:
        raise SystemExit("The App Store export is not using the manual export options.")
    print("HealthKit entitlement is wired into the signed archive.")


def require_ipa(ipa):
    dest = Path(ipa).resolve().parent / "entitlement-check"
    dest.mkdir(exist_ok=True)
    with zipfile.ZipFile(ipa) as zf:
        names = zf.namelist()
        if not any(name.startswith("Payload/") for name in names):
            raise SystemExit("IPA has no Payload app.")
        for rel in MUSIC:
            hits = [name for name in names if name.endswith(rel)]
            if not hits:
                listed = [name for name in names if "audio/music" in name.lower()]
                raise SystemExit(f"IPA is missing {rel}. Music entries: {listed}")
            print(f"Bundled music path: {hits[0]}")
        zf.extractall(dest)
    app = next(dest.glob("Payload/*.app"))
    require_signed(app, "Signed IPA")
    watch = app / "Watch" / "PlungeTXWatch.app"
    if not watch.is_dir():
        raise SystemExit("IPA has no Apple Watch app at Watch/PlungeTXWatch.app.")
    require_signed(watch, "Signed watch app")


def require_signed(app, label):
    signed = subprocess.run(
        ["codesign", "-d", "--entitlements", ":-", str(app)],
        check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
    )
    if not healthkit_on(plistlib.loads(signed.stdout)):
        raise SystemExit(f"{label} is missing com.apple.developer.healthkit.")
    print(f"{label} contains com.apple.developer.healthkit.")
    provision = app / "embedded.mobileprovision"
    if not provision.is_file():
        raise SystemExit(f"{label} has no embedded.mobileprovision.")
    decoded = subprocess.check_output(["security", "cms", "-D", "-i", str(provision)])
    if not healthkit_on(plistlib.loads(decoded)):
        raise SystemExit(f"{label}: embedded profile is missing com.apple.developer.healthkit.")
    print(f"{label}: embedded profile contains com.apple.developer.healthkit.")


if __name__ == "__main__":
    require_file()
    if len(sys.argv) > 1:
        require_ipa(sys.argv[1])
