#!/usr/bin/env python3
"""Make an App Store cert and profile, or revoke a cert created earlier in the job.

Prints ids and HTTP status only. Never prints the key, JWT, or certificate bytes.
"""
import base64
import json
import os
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

API = "https://api.appstoreconnect.apple.com"
BUNDLE = "com.plungetx.app"
TEAM = "S7AR9S7F9C"
PROFILE_NAME = "PlungeTX App Store"


def b64url(raw):
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode()


def der_to_raw(sig):
    if sig[0] != 0x30:
        raise SystemExit("Unexpected ECDSA signature.")
    i = 2

    def read_int(buf, idx):
        if buf[idx] != 0x02:
            raise SystemExit("Unexpected ECDSA integer.")
        length = buf[idx + 1]
        idx += 2
        val = buf[idx:idx + length]
        return val[-32:].rjust(32, b"\x00"), idx + length

    r, i = read_int(sig, i)
    s, _ = read_int(sig, i)
    return r + s


def make_jwt(key_path, kid, iss):
    now = int(time.time())
    header = b64url(json.dumps({"alg": "ES256", "kid": kid, "typ": "JWT"}, separators=(",", ":")).encode())
    payload = b64url(json.dumps({
        "iss": iss, "iat": now, "exp": now + 600, "aud": "appstoreconnect-v1"
    }, separators=(",", ":")).encode())
    signing = f"{header}.{payload}".encode()
    der = subprocess.check_output(["openssl", "dgst", "-sha256", "-sign", key_path], input=signing)
    return f"{header}.{payload}.{b64url(der_to_raw(der))}"


def api(token, method, path, body=None):
    data = None if body is None else json.dumps(body).encode()
    req = urllib.request.Request(
        API + path,
        data=data,
        method=method,
        headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(req) as res:
            raw = res.read()
            return res.status, json.loads(raw) if raw else {}
    except urllib.error.HTTPError as err:
        raw = err.read().decode("utf-8", "replace")
        title = detail = code = ""
        try:
            first = (json.loads(raw).get("errors") or [{}])[0]
            title = first.get("title") or ""
            detail = first.get("detail") or ""
            code = first.get("code") or ""
        except json.JSONDecodeError:
            title = "unparsed response"
        print(f"API {method} {path} -> {err.code} {code} {title}")
        if detail:
            print(detail[:400])
        return err.code, None


def tok():
    return make_jwt(os.environ["ASC_KEY_PATH"], os.environ["ASC_KEY_ID"], os.environ["ASC_ISSUER_ID"])


def revoke(cert_id):
    status, _ = api(tok(), "DELETE", f"/v1/certificates/{cert_id}")
    if status not in (204, 200, 404):
        raise SystemExit(f"Could not revoke certificate {cert_id} (HTTP {status}).")
    print(f"Revoked distribution certificate {cert_id}.")


def make_room(token):
    status, listed = api(token, "GET", "/v1/certificates?filter[certificateType]=DISTRIBUTION&limit=20")
    if status != 200 or listed is None:
        raise SystemExit(f"Could not list distribution certificates (HTTP {status}).")
    certs = listed.get("data") or []
    certs.sort(key=lambda item: (item.get("attributes") or {}).get("expirationDate") or "")
    print(f"Distribution certificates on the team: {len(certs)}.")
    while len(certs) >= 2:
        oldest = certs.pop(0)
        status, _ = api(token, "DELETE", f"/v1/certificates/{oldest['id']}")
        if status not in (204, 200):
            raise SystemExit(f"Could not revoke oldest distribution certificate (HTTP {status}).")
        print(f"Revoked oldest distribution certificate {oldest['id']} to stay under the cap.")


def prepare():
    token = tok()
    status, bundles = api(token, "GET", "/v1/bundleIds?filter[identifier]=com.plungetx.app&limit=1")
    if status != 200 or not bundles or not bundles.get("data"):
        raise SystemExit(f"Could not find bundle id com.plungetx.app (HTTP {status}).")
    bundle_uuid = bundles["data"][0]["id"]
    make_room(token)

    work = Path(os.environ["RUNNER_TEMP"]) / "signing"
    work.mkdir(parents=True, exist_ok=True)
    key_file = work / "distribution.key"
    csr_file = work / "distribution.csr"
    subprocess.check_call([
        "openssl", "req", "-new", "-newkey", "rsa:2048", "-nodes",
        "-keyout", str(key_file), "-out", str(csr_file),
        "-subj", "/CN=PlungeTX CI/O=BLAMB INVESTMENTS LLC/C=US",
    ])
    status, created = api(token, "POST", "/v1/certificates", {
        "data": {
            "type": "certificates",
            "attributes": {"certificateType": "DISTRIBUTION", "csrContent": csr_file.read_text()},
        }
    })
    if status not in (200, 201) or not created:
        raise SystemExit(f"Could not create a distribution certificate (HTTP {status}).")
    cert_id = created["data"]["id"]
    Path(os.environ["RUNNER_TEMP"], "cert_id.txt").write_text(cert_id)
    cer_path = work / "distribution.cer"
    cer_path.write_bytes(base64.b64decode(created["data"]["attributes"]["certificateContent"]))
    print(f"Created distribution certificate {cert_id}.")

    status, profiles = api(token, "GET", "/v1/profiles?filter[profileType]=IOS_APP_STORE&limit=50")
    if status == 200 and profiles:
        for item in profiles.get("data") or []:
            if (item.get("attributes") or {}).get("name") == "PlungeTX App Store":
                api(token, "DELETE", f"/v1/profiles/{item['id']}")
                print(f"Removed previous profile {item['id']}.")

    status, profile = api(token, "POST", "/v1/profiles", {
        "data": {
            "type": "profiles",
            "attributes": {"name": "PlungeTX App Store", "profileType": "IOS_APP_STORE"},
            "relationships": {
                "bundleId": {"data": {"type": "bundleIds", "id": bundle_uuid}},
                "certificates": {"data": [{"type": "certificates", "id": cert_id}]},
            },
        }
    })
    if status not in (200, 201) or not profile:
        raise SystemExit(f"Could not create an App Store profile (HTTP {status}).")
    profile_id = profile["data"]["id"]
    profile_bytes = base64.b64decode(profile["data"]["attributes"]["profileContent"])
    raw_profile = work / "profile.mobileprovision"
    raw_profile.write_bytes(profile_bytes)
    decoded = subprocess.check_output(["security", "cms", "-D", "-i", str(raw_profile)])
    has_health = b"com.apple.developer.healthkit" in decoded
    print(f"Profile contains HealthKit: {'yes' if has_health else 'no'}.")
    if not has_health:
        api(token, "POST", "/v1/bundleIdCapabilities", {
            "data": {
                "type": "bundleIdCapabilities",
                "attributes": {"capabilityType": "HEALTHKIT"},
                "relationships": {"bundleId": {"data": {"type": "bundleIds", "id": bundle_uuid}}},
            }
        })
        api(token, "DELETE", f"/v1/profiles/{profile_id}")
        status, profile = api(token, "POST", "/v1/profiles", {
            "data": {
                "type": "profiles",
                "attributes": {"name": "PlungeTX App Store", "profileType": "IOS_APP_STORE"},
                "relationships": {
                    "bundleId": {"data": {"type": "bundleIds", "id": bundle_uuid}},
                    "certificates": {"data": [{"type": "certificates", "id": cert_id}]},
                },
            }
        })
        if status not in (200, 201) or not profile:
            raise SystemExit(f"Could not recreate the App Store profile (HTTP {status}).")
        profile_id = profile["data"]["id"]
        profile_bytes = base64.b64decode(profile["data"]["attributes"]["profileContent"])
        raw_profile.write_bytes(profile_bytes)
        decoded = subprocess.check_output(["security", "cms", "-D", "-i", str(raw_profile)])
        print(f"Recreated profile contains HealthKit: {'yes' if b'com.apple.developer.healthkit' in decoded else 'no'}.")
    for folder in (
        Path.home() / "Library/MobileDevice/Provisioning Profiles",
        Path.home() / "Library/Developer/Xcode/UserData/Provisioning Profiles",
    ):
        folder.mkdir(parents=True, exist_ok=True)
        (folder / f"{profile_id}.mobileprovision").write_bytes(profile_bytes)
    Path(os.environ["RUNNER_TEMP"], "profile_uuid.txt").write_text(profile_id)
    print("Installed App Store profile PlungeTX App Store.")

    password = base64.b64encode(os.urandom(24)).decode()
    print(f"::add-mask::{password}")
    keychain = work / "appstore.keychain-db"
    pem = work / "distribution.pem"
    p12 = work / "distribution.p12"
    subprocess.check_call(["openssl", "x509", "-inform", "DER", "-in", str(cer_path), "-out", str(pem)])
    # macOS `security import` rejects the default OpenSSL 3 PKCS#12 MAC.
    subprocess.check_call([
        "openssl", "pkcs12", "-export", "-legacy", "-inkey", str(key_file), "-in", str(pem),
        "-out", str(p12), "-passout", f"pass:{password}",
    ])
    subprocess.check_call(["security", "create-keychain", "-p", password, str(keychain)])
    subprocess.check_call(["security", "set-keychain-settings", "-lut", "21600", str(keychain)])
    subprocess.check_call(["security", "unlock-keychain", "-p", password, str(keychain)])
    subprocess.check_call([
        "security", "import", str(p12), "-k", str(keychain), "-P", password, "-A",
        "-T", "/usr/bin/codesign", "-T", "/usr/bin/security",
    ])
    subprocess.check_call([
        "security", "set-key-partition-list", "-S", "apple-tool:,apple:,codesign:", "-s",
        "-k", password, str(keychain),
    ], stdout=subprocess.DEVNULL)
    existing = subprocess.check_output(["security", "list-keychains", "-d", "user"], text=True)
    names = [line.strip().strip('"') for line in existing.splitlines() if line.strip()]
    subprocess.check_call(["security", "list-keychains", "-d", "user", "-s", str(keychain), *names])
    subprocess.check_call(["security", "default-keychain", "-s", str(keychain)])

    plist = """<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
  <key>method</key><string>app-store-connect</string>
  <key>signingStyle</key><string>manual</string>
  <key>teamID</key><string>S7AR9S7F9C</string>
  <key>signingCertificate</key><string>Apple Distribution</string>
  <key>provisioningProfiles</key>
  <dict><key>com.plungetx.app</key><string>PlungeTX App Store</string></dict>
  <key>uploadSymbols</key><true/>
  <key>manageAppVersionAndBuildNumber</key><false/>
</dict></plist>
"""
    Path(os.environ["RUNNER_TEMP"], "ExportOptions.plist").write_text(plist)
    Path(os.environ["RUNNER_TEMP"], "profile_name.txt").write_text("PlungeTX App Store")
    print("Manual App Store signing material is ready.")


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "--revoke":
        revoke(sys.argv[2])
    else:
        prepare()
