#!/usr/bin/env python3
"""Create and sign a staged Beta 39 manifest after uploading the signed RPM."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "usr/share/pantherprint"))
from pp_release_verify import verify_release_signature

FINGERPRINT = "A8580AA9BBC5548A5147EFE77397A8A7D6DF0C5B"
VERSION = "0.5.0-beta.39"
FILENAME = "pantherprint-0.5.0-0.beta.39.noarch.rpm"
CHANGELOG = ("Beta 39 – Natív blackPanther csomagkezelő használata az RPM-frissítéshez.")


def make_manifest(payload, rpm_id, signature_id):
    for identifier in (rpm_id, signature_id):
        if not re.fullmatch(r"[A-Za-z0-9_-]{10,150}", identifier):
            raise ValueError("Érvénytelen Drive-fájlazonosító")
    if rpm_id == signature_id:
        raise ValueError("Az RPM és az aláírás azonosítója eltérő kell legyen")
    if not 0 < len(payload) <= 100 * 1024 * 1024:
        raise ValueError("Érvénytelen csomagméret")
    return {"schema": 1, "channel": "beta", "available": True, "version": VERSION,
            "package": {"test_only": False, "id": rpm_id, "signature_id": signature_id,
                        "sha256": hashlib.sha256(payload).hexdigest(),
                        "size": len(payload), "filename": FILENAME},
            "changelog": CHANGELOG}

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rpm", required=True, type=Path)
    parser.add_argument("--rpm-id", required=True)
    parser.add_argument("--signature-id", required=True)
    parser.add_argument("--output", required=True, type=Path,
                        help="Új helyi könyvtár a jegyzéknek és aláírásának")
    args = parser.parse_args()
    if args.rpm.name != FILENAME:
        parser.error("Eltérő RPM-fájlnév")
    identity = subprocess.check_output(
        ["rpm", "-qp", "--qf", "%{NAME}-%{VERSION}-%{RELEASE}.%{ARCH}", str(args.rpm)],
        text=True)
    if identity != "pantherprint-0.5.0-0.beta.39.noarch":
        parser.error("Eltérő RPM-verzió")
    subprocess.run(["rpm", "-K", "--nosignature", str(args.rpm)], check=True)
    checked = subprocess.run(["rpm", "-Kv", str(args.rpm)], capture_output=True,
                             text=True, env=__import__("os").environ | {"LC_ALL": "C"})
    if (checked.returncode or "NOKEY" in checked.stdout or "NOT OK" in checked.stdout
            or not any("Signature" in line and ": OK" in line for line in checked.stdout.splitlines())):
        parser.error("Az RPM natív aláírása nem igazolható a helyi RPM-kulcstárral.")
    payload = args.rpm.read_bytes()
    if not payload.startswith(bytes.fromhex("edabeedb")):
        parser.error("Az állomány nem RPM")
    verify_release_signature(payload, Path(str(args.rpm) + ".asc").read_bytes())
    data = make_manifest(payload, args.rpm_id, args.signature_id)
    args.output.mkdir(parents=True, exist_ok=False)
    manifest = args.output / "version.json"
    manifest.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    subprocess.run(["gpg", "--armor", "--local-user", FINGERPRINT, "--output",
                    str(manifest) + ".asc", "--detach-sign", str(manifest)], check=True)
    verify_release_signature(manifest.read_bytes(), Path(str(manifest) + ".asc").read_bytes())
    print("Aláírt jegyzék:", args.output)

if __name__ == "__main__":
    main()
