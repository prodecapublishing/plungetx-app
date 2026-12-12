#!/usr/bin/env python3
"""Make an App Store cert and profile, or revoke a cert created earlier in the job.

Prints ids and HTTP status only. Never prints the key, JWT, or certificate bytes.
"""
import base64
import json
import os
import plistlib
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

API = "https://api.appstoreconnect.apple.com"
BUNDLE = "com.plungetx.app"
TEAM = "S7AR9S7F9C"
PROFILE_NAME = "PlungeTXAppStore"
WATCH_BUNDLE = "com.plungetx.app.watchkitapp"
WATCH_PROFILE = "PlungeTXWatchAppStore"
HK = "com.apple.developer.healthkit"
HK_ACCESS = "com.apple.developer.healthkit.access"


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


def healthkit_on(ents):
    value = (ents or {}).get(HK)
    return value is True or value == 1


def describe_profile(data):
    ents = data.get("Entitlements") or {}
    print(f"Profile com.apple.developer.healthkit: {'yes' if healthkit_on(ents) else 'no'}.")
    print(f"Profile com.apple.developer.healthkit.access: {'yes' if HK_ACCESS in ents else 'no'}.")
    return healthkit_on(ents)


def decode_profile(path):
    decoded = subprocess.check_output(["security", "cms", "-D", "-i", str(path)])
    return plistlib.loads(decoded)


def drop_stale_profiles(token, bundle_uuid, profile_name=PROFILE_NAME):
    """Always make a new App Store profile. Older ones predate HealthKit on the App ID."""
    status, profiles = api(
        token, "GET", "/v1/profiles?filter[profileType]=IOS_APP_STORE&include=bundleId&limit=50"
    )
    if status != 200 or profiles is None:
        raise SystemExit(f"Could not list App Store profiles (HTTP {status}).")
    for item in profiles.get("data") or []:
        rel = ((item.get("relationships") or {}).get("bundleId") or {}).get("data") or {}
        bundle_id = rel.get("id")
        if not bundle_id:
            linked_status, linked = api(token, "GET", f"/v1/profiles/{item['id']}/bundleId")
            if linked_status == 200 and linked:
                bundle_id = (linked.get("data") or {}).get("id")
        name = (item.get("attributes") or {}).get("name") or ""
        if bundle_id == bundle_uuid or name == profile_name:
            api(token, "DELETE", f"/v1/profiles/{item['id']}")
            print(f"Removed previous App Store profile {item['id']}.")


def install_profile(token, bundle_uuid, cert_id, work, profile_name=PROFILE_NAME, filename="profile.mobileprovision"):
    status, profile = api(token, "POST", "/v1/profiles", {
        "data": {
            "type": "profiles",
            "attributes": {"name": profile_name, "profileType": "IOS_APP_STORE"},
            "relationships": {
                "bundleId": {"data": {"type": "bundleIds", "id": bundle_uuid}},
                "certificates": {"data": [{"type": "certificates", "id": cert_id}]},
            },
        }
    })
    if status not in (200, 201) or not profile:
        raise SystemExit(f"Could not create an App Store profile (HTTP {status}).")
    profile_id = profile["data"]["id"]
    raw_profile = work / filename
    raw_profile.write_bytes(base64.b64decode(profile["data"]["attributes"]["profileContent"]))
    parsed = decode_profile(raw_profile)
    if describe_profile(parsed):
        return profile_id, raw_profile, parsed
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
            "attributes": {"name": profile_name, "profileType": "IOS_APP_STORE"},
            "relationships": {
                "bundleId": {"data": {"type": "bundleIds", "id": bundle_uuid}},
                "certificates": {"data": [{"type": "certificates", "id": cert_id}]},
            },
        }
    })
    if status not in (200, 201) or not profile:
        raise SystemExit(f"Could not recreate the App Store profile (HTTP {status}).")
    profile_id = profile["data"]["id"]
    raw_profile.write_bytes(base64.b64decode(profile["data"]["attributes"]["profileContent"]))
    parsed = decode_profile(raw_profile)
    if not describe_profile(parsed):
        raise SystemExit("Fresh App Store profile is missing com.apple.developer.healthkit.")
    return profile_id, raw_profile, parsed


def find_bundle(token, identifier):
    """The App ID whose identifier is exactly this one, or None."""
    status, bundles = api(token, "GET", f"/v1/bundleIds?filter[identifier]={identifier}&limit=50")
    if status != 200 or bundles is None:
        raise SystemExit(f"Could not look up bundle id {identifier} (HTTP {status}).")
    for item in bundles.get("data") or []:
        if (item.get("attributes") or {}).get("identifier") == identifier:
            return item["id"]
    return None


def ensure_bundle(token, identifier, name):
    """Find the App ID, registering it with HealthKit if it does not exist yet."""
    found = find_bundle(token, identifier)
    if found:
        return found
    status, created = api(token, "POST", "/v1/bundleIds", {
        "data": {
            "type": "bundleIds",
            "attributes": {"identifier": identifier, "name": name, "platform": "IOS"},
        }
    })
    if status not in (200, 201) or not created:
        raise SystemExit(f"Could not register bundle id {identifier} (HTTP {status}).")
    bundle_uuid = created["data"]["id"]
    api(token, "POST", "/v1/bundleIdCapabilities", {
        "data": {
            "type": "bundleIdCapabilities",
            "attributes": {"capabilityType": "HEALTHKIT"},
            "relationships": {"bundleId": {"data": {"type": "bundleIds", "id": bundle_uuid}}},
        }
    })
    print(f"Registered bundle id {identifier} with HealthKit.")
    return bundle_uuid


def install_into_xcode(raw_profile, profile_uuid):
    profile_bytes = raw_profile.read_bytes()
    for folder in (
        Path.home() / "Library/MobileDevice/Provisioning Profiles",
        Path.home() / "Library/Developer/Xcode/UserData/Provisioning Profiles",
    ):
        folder.mkdir(parents=True, exist_ok=True)
        (folder / f"{profile_uuid}.mobileprovision").write_bytes(profile_bytes)


def prepare():
    token = tok()
    # filter[identifier] matches by prefix, so com.plungetx.app also returns
    # com.plungetx.app.watchkitapp. Match the identifier exactly.
    bundle_uuid = find_bundle(token, BUNDLE)
    if not bundle_uuid:
        raise SystemExit(f"Could not find bundle id {BUNDLE}.")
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

    drop_stale_profiles(token, bundle_uuid)
    _profile_id, raw_profile, parsed = install_profile(token, bundle_uuid, cert_id, work)
    profile_uuid = parsed.get("UUID") or ""
    if not profile_uuid:
        raise SystemExit("App Store profile has no UUID.")
    install_into_xcode(raw_profile, profile_uuid)
    Path(os.environ["RUNNER_TEMP"], "profile_uuid.txt").write_text(profile_uuid)
    print("Installed fresh App Store profile PlungeTXAppStore.")

    watch_uuid = ensure_bundle(token, WATCH_BUNDLE, "PlungeTX Watch")
    drop_stale_profiles(token, watch_uuid, WATCH_PROFILE)
    _watch_id, watch_raw, watch_parsed = install_profile(
        token, watch_uuid, cert_id, work, WATCH_PROFILE, "watch.mobileprovision"
    )
    watch_profile_uuid = watch_parsed.get("UUID") or ""
    if not watch_profile_uuid:
        raise SystemExit("Watch App Store profile has no UUID.")
    install_into_xcode(watch_raw, watch_profile_uuid)
    Path(os.environ["RUNNER_TEMP"], "watch_profile_uuid.txt").write_text(watch_profile_uuid)
    print("Installed fresh App Store profile PlungeTXWatchAppStore.")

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
  <dict>
    <key>com.plungetx.app</key><string>PlungeTXAppStore</string>
    <key>com.plungetx.app.watchkitapp</key><string>PlungeTXWatchAppStore</string>
  </dict>
  <key>uploadSymbols</key><true/>
  <key>manageAppVersionAndBuildNumber</key><false/>
</dict></plist>
"""
    Path(os.environ["RUNNER_TEMP"], "ExportOptions.plist").write_text(plist)
    Path(os.environ["RUNNER_TEMP"], "profile_name.txt").write_text("PlungeTXAppStore")
    print("Manual App Store signing material is ready.")


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "--revoke":
        revoke(sys.argv[2])
    else:
        prepare()
