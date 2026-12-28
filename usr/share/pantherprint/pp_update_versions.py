"""Version and filename conventions used by signed PantherPrint updates."""
import re

_VERSION = re.compile(r"(\d{1,6})\.(\d{1,6})\.(\d{1,6})(?:-beta\.(\d{1,6})(?:\.(\d{1,6}))?)?", re.ASCII)


def version_key(value):
    match = _VERSION.fullmatch(value) if isinstance(value, str) else None
    if not match:
        raise ValueError("version")
    major, minor, patch = map(int, match.groups()[:3])
    return (major, minor, patch, int(match[4] is None), int(match[4] or 0), int(match[5] or 0))


def package_versions(value):
    """Return canonical RPM version/release and the planned Debian version."""
    key = version_key(value)
    if key[3]:
        raise ValueError("beta version required")
    base = ".".join(map(str, key[:3]))
    beta = str(key[4]) + (("." + str(key[5])) if key[5] else "")
    if value != base + "-beta." + beta:
        raise ValueError("noncanonical version")
    return base, "0.beta." + beta, base + "~beta." + beta + "-1"


def expected_filename(value, fmt="rpm"):
    base, release, deb = package_versions(value)
    if fmt == "rpm":
        return f"pantherprint-{base}-{release}.noarch.rpm"
    if fmt == "deb":
        return f"pantherprint_{deb}_all.deb"
    raise ValueError("package format")


def rpm_version(version, release, epoch, arch):
    if epoch not in ("", "(none)", "0") or arch != "noarch":
        raise ValueError("unsupported RPM epoch or architecture")
    match = re.fullmatch(r"0\.beta\.(\d{1,6})(?:\.(\d{1,6}))?", release, re.ASCII)
    if not match:
        raise ValueError("unsupported RPM release")
    value = f"{version}-beta.{match[1]}" + (f".{match[2]}" if match[2] else "")
    version_key(value)
    return value


def deb_version(version, arch):
    if arch != "all":
        raise ValueError("unsupported Debian architecture")
    match = re.fullmatch(r"(\d{1,6}\.\d{1,6}\.\d{1,6})~beta\.(\d{1,6})(?:\.(\d{1,6}))?-1", version, re.ASCII)
    if not match:
        raise ValueError("unsupported Debian version")
    value = f"{match[1]}-beta.{match[2]}" + (f".{match[3]}" if match[3] else "")
    version_key(value)
    return value
