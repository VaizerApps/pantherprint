#!/usr/bin/env python3
"""Build a PantherPrint binary package without installing build dependencies."""
import argparse
import gzip
import io
import os
from pathlib import Path
import re
import shutil
import subprocess
import tarfile
import tempfile

ROOT = Path(__file__).resolve().parents[1]
VERSION = "0.5.0~beta.38-1"

def tar_bytes(directory):
    stream = io.BytesIO()
    with tarfile.open(fileobj=stream, mode="w", format=tarfile.GNU_FORMAT) as archive:
        def normalize(info):
            info.uid = info.gid = 0
            info.uname = info.gname = "root"
            return info
        archive.add(directory, arcname=".", filter=normalize)
    return gzip.compress(stream.getvalue(), compresslevel=9, mtime=0)

def ar_member(name, content):
    header = f"{name + '/':<16}{0:<12}{0:<6}{0:<6}{'100644':<8}{len(content):<10}\x60\n"
    if len(header) != 60:
        raise ValueError("Invalid ar header")
    return header.encode("ascii") + content + (b"\n" if len(content) % 2 else b"")

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=ROOT / "dist")
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    target = args.output.resolve() / f"pantherprint_{VERSION}_all.deb"
    if target.exists():
        raise SystemExit(f"Output already exists: {target}")
    control = (ROOT / "debian/control").read_text().split("\n\n")[1]
    control = control.replace("Package: pantherprint\n", f"Package: pantherprint\nVersion: {VERSION}\n", 1)
    with tempfile.TemporaryDirectory(prefix="pantherprint-deb-") as tmp:
        stage = Path(tmp)
        payload, metadata = stage / "payload", stage / "control"
        payload.mkdir()
        metadata.mkdir()
        shutil.copytree(ROOT / "usr", payload / "usr", symlinks=True)
        doc = payload / "usr/share/doc/pantherprint"
        doc.mkdir(parents=True, exist_ok=True)
        shutil.copy2(ROOT / "debian/copyright", doc / "copyright")
        (metadata / "control").write_text(control.strip() + "\n")
        for path in payload.rglob("__pycache__"):
            shutil.rmtree(path)
        if shutil.which("dpkg-deb"):
            shutil.copytree(metadata, payload / "DEBIAN")
            subprocess.run(["dpkg-deb", "--root-owner-group", "--build", str(payload), str(target)], check=True)
        else:
            data = b"!<arch>\n" + ar_member("debian-binary", b"2.0\n")
            data += ar_member("control.tar.gz", tar_bytes(metadata))
            data += ar_member("data.tar.gz", tar_bytes(payload))
            with target.open("xb") as out:
                out.write(data)
    print(target)

if __name__ == "__main__":
    main()
