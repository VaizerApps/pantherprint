#!/usr/bin/env python3
"""Verified local package updates. No shell, terminal or direct privilege escalation."""
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import stat
import subprocess
import sys
import tempfile

from pp_release_verify import verify_release_signature
from pp_update_versions import expected_filename, version_key, rpm_version, deb_version

LIMIT = 100 * 1024 * 1024
SIGNATURE_LIMIT = 16384


def run_readonly(args):
    result = subprocess.run(args, stdin=subprocess.DEVNULL, capture_output=True,
                            text=True, errors="replace", timeout=15, check=False,
                            env=dict(os.environ, LC_ALL="C"))
    if result.returncode:
        raise ValueError("Csomagadatok lekérdezése sikertelen: " + result.stderr.strip()[:1000])
    return result.stdout.strip()


def require(command):
    path = shutil.which(command)
    if not path:
        raise ValueError("Hiányzó csomagkezelő vagy ellenőrző eszköz: " + command)
    return path


def parse_rpm(text):
    lines = text.splitlines()
    if len(lines) != 1:
        raise ValueError("Nem egyértelmű RPM-azonosító")
    fields = lines[0].split("\t")
    if len(fields) != 5 or fields[0] != "pantherprint":
        raise ValueError("A csomag nem PantherPrint")
    name, epoch, version, release, arch = fields
    logical = rpm_version(version, release, epoch, arch)
    return ("rpm", name, version, release, "0", arch, logical)


def parse_deb(text):
    lines = text.splitlines()
    if len(lines) != 1:
        raise ValueError("Nem egyértelmű DEB-azonosító")
    fields = lines[0].split("\t")
    if len(fields) != 3 or fields[0] != "pantherprint":
        raise ValueError("A csomag nem PantherPrint")
    name, version, arch = fields
    return ("deb", name, version, "", "", arch, deb_version(version, arch))


def file_identity(fmt, path):
    if fmt == "rpm":
        return parse_rpm(run_readonly([require("rpm"), "-qp", "--qf",
            "%{NAME}\\t%{EPOCH}\\t%{VERSION}\\t%{RELEASE}\\t%{ARCH}\\n", str(path)]))
    if fmt == "deb":
        values = [run_readonly([require("dpkg-deb"), "-f", str(path), field])
                  for field in ("Package", "Version", "Architecture")]
        return parse_deb("\t".join(values))
    raise ValueError("Ismeretlen csomagformátum")


def installed_identity(fmt):
    if fmt == "rpm":
        return parse_rpm(run_readonly([require("rpm"), "-q", "--qf",
            "%{NAME}\\t%{EPOCH}\\t%{VERSION}\\t%{RELEASE}\\t%{ARCH}\\n", "pantherprint"]))
    if fmt == "deb":
        text = run_readonly([require("dpkg-query"), "-W",
            "-f=${db:Status-Status}\\t${Package}\\t${Version}\\t${Architecture}\\n", "pantherprint"])
        status, sep, fields = text.partition("\t")
        if not sep or status != "installed":
            raise ValueError("A PantherPrint nincs telepítve")
        return parse_deb(fields)
    raise ValueError("Ismeretlen csomagformátum")


def detect_installed_format():
    """Choose the package database that actually owns the installed application."""
    found = []
    for fmt in ("rpm", "deb"):
        try:
            installed_identity(fmt)
        except (ValueError, OSError, subprocess.SubprocessError):
            continue
        found.append(fmt)
    if len(found) != 1:
        raise ValueError("backend")
    return found[0]


def validate_package_metadata(package, version, fmt):
    if not isinstance(package, dict) or package.get("format", "rpm") != fmt:
        raise ValueError("manifest")
    if "test_only" in package and (type(package["test_only"]) is not bool or package["test_only"]):
        raise ValueError("manifest")
    for field in ("id", "signature_id"):
        if not isinstance(package.get(field), str) or not re.fullmatch(r"[A-Za-z0-9_-]{10,150}", package[field]):
            raise ValueError("manifest")
    size, digest = package.get("size"), package.get("sha256")
    if type(size) is not int or not 0 < size <= LIMIT or not isinstance(digest, str) or not re.fullmatch(r"[a-f0-9]{64}", digest):
        raise ValueError("manifest")
    if package.get("filename") != expected_filename(version, fmt):
        raise ValueError("manifest")
    return dict(package, format=fmt)


def select_manifest_package(data, version, need_update):
    """Keep the original single-RPM manifest compatible with older clients."""
    if "packages" not in data:
        package = data.get("package")
        if package is None or (isinstance(package, dict) and package.get("test_only") is True):
            if need_update:
                raise ValueError("manifest")
            return None
        if not isinstance(package, dict):
            raise ValueError("manifest")
        fmt = package.get("format", "rpm")
        validated = validate_package_metadata(package, version, fmt)
        if need_update and detect_installed_format() != fmt:
            raise ValueError("backend")
        return validated
    packages = data["packages"]
    if not isinstance(packages, dict) or not packages or any(fmt not in ("rpm", "deb") for fmt in packages):
        raise ValueError("manifest")
    validated = {fmt: validate_package_metadata(package, version, fmt) for fmt, package in packages.items()}
    if "package" in data:
        legacy = validate_package_metadata(data["package"], version, "rpm")
        if "rpm" not in validated or legacy != validated["rpm"]:
            raise ValueError("manifest")
    if not need_update:
        return None
    fmt = detect_installed_format()
    if fmt not in validated:
        raise ValueError("backend")
    return validated[fmt]


def validate_request(request):
    if not isinstance(request, dict):
        raise ValueError("Hiányzó frissítési adatok")
    fmt, version = request.get("format", "rpm"), request.get("version")
    if fmt not in ("rpm", "deb") or request.get("filename") != expected_filename(version, fmt):
        raise ValueError("Hibás csomagnév vagy formátum")
    size, digest = request.get("size"), request.get("sha256")
    if type(size) is not int or not 0 < size <= LIMIT or not isinstance(digest, str) or not re.fullmatch(r"[a-f0-9]{64}", digest):
        raise ValueError("Hibás csomagméret vagy ellenőrzőösszeg")
    return fmt, version, size, digest


def read_regular_file(path, limit):
    """Read a bounded regular file without following a final symlink."""
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC)
    try:
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode) or info.st_size > limit:
            raise ValueError("Érvénytelen csomagfájl")
        with os.fdopen(fd, "rb", closefd=False) as stream:
            return stream.read(limit + 1)
    finally:
        os.close(fd)


def native_rpm_installer():
    """Select the system urpmi only on supported blackPanther releases."""
    try:
        import platform
        release = platform.freedesktop_os_release()
        if release.get("ID") != "blackpantheros" or release.get("VERSION_ID") not in ("22.1", "27.1"):
            return None
        for path in ("/usr/sbin/urpmi", "/usr/bin/urpmi"):
            try:
                info = os.stat(path)
            except OSError:
                continue
            if (stat.S_ISREG(info.st_mode) and info.st_uid == 0
                    and not info.st_mode & 0o022 and os.access(path, os.X_OK)):
                return [path, "--auto", "--no-uninstall"]
    except (OSError, ValueError):
        pass
    return None


def install_update_privileged(request):
    """Run only inside the installed, administrator-authorized helper."""
    if os.geteuid() != 0:
        raise ValueError("A telepítéshez rendszergazdai jogosultság szükséges")
    fmt, version, size, digest = validate_request(request)
    source = Path(request["path"])
    if (not source.is_absolute() or not re.fullmatch(
            r"(?:[1-9][0-9]{0,2}-)?" + re.escape(request["filename"]), source.name)):
        raise ValueError("Hibás csomagútvonal")
    sidecar = source.with_name("." + source.name + ".asc")
    payload = read_regular_file(source, size)
    if len(payload) != size or hashlib.sha256(payload).hexdigest() != digest:
        raise ValueError("A csomag mérete vagy SHA256 értéke eltér")
    magic = bytes.fromhex("edabeedb") if fmt == "rpm" else b"!<arch>\n"
    if not payload.startswith(magic):
        raise ValueError("Hibás csomagformátum")
    signature = read_regular_file(sidecar, SIGNATURE_LIMIT)
    verify_release_signature(payload, signature)
    native = native_rpm_installer() if fmt == "rpm" else None
    # The privileged helper stages only verified bytes in a root-owned directory.
    with tempfile.TemporaryDirectory(prefix="pantherprint-update-") as directory:
        root = Path(directory)
        staged = root / expected_filename(version, fmt)
        staged.write_bytes(payload)
        staged.chmod(0o644)
        root.chmod(0o755)
        target = file_identity(fmt, staged)
        if target[-1] != version:
            raise ValueError("A csomag verziója eltér a jóváhagyott verziótól")
        before = installed_identity(fmt)
        if version_key(target[-1]) <= version_key(before[-1]):
            raise ValueError("A célverzió nem újabb a telepítettnél")
        if native:
            # Keep urpmi's normal signature checks and dependency resolution.
            command = [*native, str(staged)]
            environment = {"PATH": "/usr/sbin:/usr/bin:/sbin:/bin", "HOME": "/root",
                           "LANG": "C", "LC_ALL": "C"}
        else:
            command = [require("pkcon"), "--noninteractive", "--allow-untrusted",
                       "install-local", str(staged)]
            environment = None
        result = subprocess.run(command, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                stderr=subprocess.STDOUT, text=True, errors="replace",
                                start_new_session=True, check=False, env=environment)
        if result.stdout:
            print(result.stdout[-65536:], flush=True)
        if result.returncode != 0:
            raise ValueError("A PackageKit hibakódja " + str(result.returncode))
        if installed_identity(fmt) != target:
            raise ValueError("A telepített csomag nem egyezik a célcsomaggal")
        return target


def install_update(request):
    """Request graphical authorization for the installed, fixed helper."""
    fmt, version, size, digest = validate_request(request)
    helper = "/usr/libexec/pantherprint/pp-install-helper"
    if not os.path.isfile(helper):
        raise ValueError("Hiányzik a telepítősegéd. A frissítés nem indítható.")
    result = subprocess.run(
        [require("pkexec"), helper, json.dumps(request)],
        stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        text=True, errors="replace", check=False)
    if result.returncode:
        raise ValueError("A jogosultságkérés vagy telepítés sikertelen (" +
                         str(result.returncode) + "): " + result.stderr[-4000:] +
                         "\n" + result.stdout[-4000:])
    lines = result.stdout.splitlines()
    if not lines or not lines[-1].startswith("PPPRIV_OK:"):
        raise ValueError("Hiányzik a telepítősegéd visszajelzése")
    try:
        target = json.loads(lines[-1][len("PPPRIV_OK:"):])
    except ValueError as exc:
        raise ValueError("Hibás telepítési visszajelzés") from exc
    if not isinstance(target, list) or len(target) != 7:
        raise ValueError("Hibás csomagazonosító")
    if target[0] != fmt or target[1] != "pantherprint" or target[-1] != version:
        raise ValueError("Eltérő telepített csomag")
    target = tuple(target)
    if installed_identity(fmt) != target:
        raise ValueError("A telepített csomag nem egyezik a célcsomaggal")
    return target


def installation_confirmed(code, normal_exit, output, request):
    """The UI may restart only after the helper confirms the exact installed target."""
    if code != 0 or not normal_exit:
        return False
    lines = bytes(output).splitlines()
    marker = b"PPUPDATE_OK:"
    if not lines or not lines[-1].startswith(marker):
        return False
    try:
        identity = json.loads(lines[-1][len(marker):])
        return (isinstance(identity, list) and len(identity) == 7
                and identity[0] == request.get("format", "rpm")
                and identity[1] == "pantherprint" and identity[-1] == request["version"])
    except (ValueError, TypeError, KeyError):
        return False


def main():
    try:
        if len(sys.argv) != 2:
            raise ValueError("Hiányzó frissítési kérés")
        request = json.loads(sys.argv[1])
        target = install_update(request)
        print("PPUPDATE_OK:" + json.dumps(target), flush=True)
        return 0
    except (ValueError, KeyError, TypeError, OSError, subprocess.SubprocessError) as exc:
        print("PPUPDATE_ERROR:" + str(exc), file=sys.stderr, flush=True)
        return 1


if __name__ == "__main__":
    sys.exit(main())
