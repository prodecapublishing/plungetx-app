#!/usr/bin/env python3
"""Create an App Store distribution certificate and profile with the API key.

Prints status only. Never prints the key, the JWT, or the certificate bytes.
"""
import base64
import json
import os
import subprocess
import time
import urllib.error
import urllib.request
from pathlib import Path

API = "https://api.appstoreconnect.apple.com"
BUNDLE = "com.plungetx.app"
TEAM = "S7AR9S7F9C"


def b64url(raw):
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode()


def der_to_raw(sig):
    if sig[0] != 0x30:
        raise SystemExit("The API signature helper got an unexpected ECDSA blob.")
    i = 2

    def read_int(buf, idx):
        if buf[idx] != 0x02:
            raise SystemExit("The API signature helper got an unexpected ECDSA integer.")
        length = buf[idx + 1]
        idx += 2
        val = buf[idx:idx + length]
        idx += length
        return val[-32:].rjust(32, b"\x00"), idx

    r, i = read_int(sig, i)
    s, i = read_int(sig, i)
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
            parsed = json.loads(raw)
            first = (parsed.get("errors") or [{}])[0]
            title = first.get("title") or ""
            detail = first.get("detail") or ""
            code = first.get("code") or ""
        except json.JSONDecodeError:
            title = "unparsed response"
        print(f"API {method} {path} -> {err.code} {code} {title}")
        if detail:
            print(detail[:400])
        return err.code, None


def main():
    kid = os.environ["ASC_KEY_ID"]
    iss = os.environ["ASC_ISSUER_ID"]
    key_path = os.environ["ASC_KEY_PATH"]
    work = Path(os.environ["RUNNER_TEMP"]) / "signing"
    work.mkdir(parents=True, exist_ok=True)
    token = make_jwt(key_path, kid, iss)

    status, listed = api(token, "GET", f"/v1/bundleIds?filter[identifier]={BUNDLE}&limit=1")
    if status == 403:
        raise SystemExit(
            "The API key cannot manage certificates or profiles. "
            "PlungeTX CI is App Manager, and cloud signing needs Admin. "
            "Revoke it and create an Admin key, then update the three secrets."
        )
    if status != 200 or not listed or not listed.get("data"):
        raise SystemExit(f"Could not find bundle id {BUNDLE} (HTTP {status}).")
    bundle_uuid = listed["data"][0]["id"]
    print(f"Found bundle id record for {BUNDLE}.")

    key_file = work / "distribution.key"
    csr_file = work / "distribution.csr"
    subprocess.check_call([
        "openssl", "req", "-new", "-newkey", "rsa:2048", "-nodes",
        "-keyout", str(key_file), "-out", str(csr_file),
        "-subj", "/CN=PlungeTX CI/O=BLAMB INVESTMENTS LLC/C=US",
    ], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    csr = csr_file.read_text()
    status, created = api(token, "POST", "/v1/certificates", {
        "data": {
            "type": "certificates",
            "attributes": {"certificateType": "DISTRIBUTION", "csrContent": csr},
        }
    })
    if status == 403:
        raise SystemExit(
            "Apple refused to create a distribution certificate (HTTP 403). "
            "An App Manager key cannot do that. Create an Admin API key and update the secrets."
        )
    if status not in (200, 201) or not created:
        raise SystemExit(f"Could not create a distribution certificate (HTTP {status}).")
    cert_id = created["data"]["id"]
    cert_b64 = created["data"]["attributes"]["certificateContent"]
    cer_path = work / "distribution.cer"
    cer_path.write_bytes(base64.b64decode(cert_b64))
    print(f"Created distribution certificate {cert_id}.")

    status, profile = api(token, "POST", "/v1/profiles", {
        "data": {
            "type": "profiles",
            "attributes": {"name": f"PlungeTX App Store {os.environ.get('GITHUB_RUN_NUMBER', 'ci')}", "profileType": "IOS_APP_STORE"},
            "relationships": {
                "bundleId": {"data": {"type": "bundleIds", "id": bundle_uuid}},
                "certificates": {"data": [{"type": "certificates", "id": cert_id}]},
            },
        }
    })
    if status not in (200, 201) or not profile:
        raise SystemExit(f"Could not create an App Store profile (HTTP {status}).")
    profile_name = profile["data"]["attributes"]["name"]
    profile_bytes = base64.b64decode(profile["data"]["attributes"]["profileContent"])
    profile_path = Path.home() / "Library/MobileDevice/Provisioning Profiles" / f"{profile['data']['id']}.mobileprovision"
    profile_path.parent.mkdir(parents=True, exist_ok=True)
    profile_path.write_bytes(profile_bytes)
    print(f"Installed App Store profile {profile_name}.")

    password = base64.b64encode(os.urandom(24)).decode()
    print(f"::add-mask::{password}")
    keychain = work / "appstore.keychain-db"
    pem = work / "distribution.pem"
    p12 = work / "distribution.p12"
    subprocess.check_call(["openssl", "x509", "-inform", "DER", "-in", str(cer_path), "-out", str(pem)], stdout=subprocess.DEVNULL)
    subprocess.check_call([
        "openssl", "pkcs12", "-export", "-inkey", str(key_file), "-in", str(pem),
        "-out", str(p12), "-passout", f"pass:{password}",
    ], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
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

    plist = f"""<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
  <key>method</key><string>app-store-connect</string>
  <key>signingStyle</key><string>manual</string>
  <key>teamID</key><string>{TEAM}</string>
  <key>signingCertificate</key><string>Apple Distribution</string>
  <key>provisioningProfiles</key>
  <dict><key>{BUNDLE}</key><string>{profile_name}</string></dict>
  <key>uploadSymbols</key><true/>
  <key>manageAppVersionAndBuildNumber</key><false/>
  <key>destination</key><string>export</string>
</dict></plist>
"""
    export_plist = Path(os.environ["RUNNER_TEMP"]) / "ExportOptions.plist"
    export_plist.write_text(plist)
    Path(os.environ["RUNNER_TEMP"], "profile_name.txt").write_text(profile_name)
    print("Distribution certificate and App Store profile are ready.")


if __name__ == "__main__":
    main()
