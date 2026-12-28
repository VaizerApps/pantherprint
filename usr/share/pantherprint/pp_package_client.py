#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Run package operations without a terminal or shell. Authorization is handled by polkit."""
import os
from pathlib import Path
import re
import shutil
import sys

NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.+-]{0,127}\Z")


def install_command(packages):
    """Return a subprocess argument list, or None when no graphical authorization route exists."""
    packages = list(dict.fromkeys(packages))
    if not packages or not all(isinstance(p, str) and NAME.fullmatch(p) for p in packages):
        return None
    if not shutil.which("pkcon") or not shutil.which("pkexec"):
        return None
    return [sys.executable, str(Path(__file__).resolve()), "install", *packages]


def isolated_command(command):
    """Detach privileged commands from the controlling terminal."""
    if command and Path(command[0]).name == "pkexec":
        return [sys.executable, str(Path(__file__).resolve()), "authorize", *command[1:]]
    return command


# Optional capabilities used by the print, scan and document tools.
COMPONENTS = (
    (("scanimage",), ("sane-backends",)),
    (("qpdf",), ("qpdf",)),
    (("pdfinfo", "pdftoppm", "pdftohtml", "pdftocairo"), ("poppler", "poppler-utils")),
    (("gs",), ("ghostscript",)),
    (("tesseract",), ("tesseract", "tesseract-ocr")),
    (("snmpwalk",), ("net-snmp-utils",)),
    (("hp-info",), ("hplip",)),
    (("avahi-browse",), ("avahi",)),
    (("ipptool",), ("cups", "cups-ipp-utils")),
    (("libreoffice", "soffice"), ("libreoffice-core",)),
)


HUNGARIAN_OCR_PACKAGES = ("tesseract-hun", "tesseract-ocr-hun", "tesseract-ocr-traineddata-hun", "tesseract-langpack-hun")
ENGLISH_OCR_PACKAGES = ("tesseract-eng", "tesseract-ocr-eng")


def ocr_languages(program):
    """Return the data visible to Tesseract, or None if the probe fails."""
    import subprocess
    try:
        result = subprocess.run([program, "--list-langs"], stdin=subprocess.DEVNULL,
                                capture_output=True, text=True, errors="replace",
                                timeout=5, check=False)
    except (OSError, subprocess.SubprocessError):
        return None
    if result.returncode != 0:
        return None
    return {line.strip() for line in result.stdout.splitlines()}


def has_hungarian_ocr(program):
    return 'hun' in (ocr_languages(program) or set())


def has_writer():
    """Check the Writer module, which may be separate from LibreOffice core."""
    import subprocess
    for command in (("rpm", "-q", "--quiet", "libreoffice-writer"),
                    ("dpkg-query", "-W", "-f=${Status}", "libreoffice-writer")):
        executable = shutil.which(command[0])
        if executable:
            try:
                result = subprocess.run([executable, *command[1:]], capture_output=True,
                                        text=True, timeout=5, check=False)
                if command[0] == "rpm":
                    return result.returncode == 0
                return result.returncode == 0 and result.stdout.strip() == "install ok installed"
            except (OSError, subprocess.SubprocessError):
                return False
    return bool(shutil.which("lowriter"))


def missing_components(which=shutil.which, has_hungarian=None,
                       writer_present=has_writer, has_english=None):
    missing = []
    for tools, candidates in COMPONENTS:
        # The office suite has alternative executable names.
        absent = not any(which(t) for t in tools) if tools == ("libreoffice", "soffice") else any(not which(t) for t in tools)
        if absent:
            missing.append(candidates)
    if not writer_present():
        missing.append(("libreoffice-writer",))
    tesseract = which("tesseract")
    if tesseract and has_hungarian is None and has_english is None:
        languages = ocr_languages(tesseract)
        # An unsuccessful probe is unknown, not proof that data is absent.
        if languages is not None:
            if 'hun' not in languages:
                missing.append(HUNGARIAN_OCR_PACKAGES)
            if 'eng' not in languages:
                missing.append(ENGLISH_OCR_PACKAGES)
    else:
        if not tesseract or (has_hungarian is not None and not has_hungarian(tesseract)):
            missing.append(HUNGARIAN_OCR_PACKAGES)
        if not tesseract or (has_english is not None and not has_english(tesseract)):
            missing.append(ENGLISH_OCR_PACKAGES)
    return missing


def is_winshell_271():
    """Only apply the WinShell package names on the identified distribution."""
    import shlex
    try:
        values = {}
        for line in Path("/etc/os-release").read_text(encoding="utf-8").splitlines():
            if "=" in line and not line.startswith("#"):
                key, value = line.split("=", 1)
                parts = shlex.split(value)
                values[key] = parts[0] if parts else ""
        return (values.get("ID") == "blackpantheros"
                and values.get("VERSION_ID") == "27.1"
                and "winshell" in values.get("PRETTY_NAME", "").lower())
    except (OSError, ValueError):
        return False


def expand_winshell_packages(packages):
    """Include the package names providing dependencies on WinShell 27.1."""
    extra = {
        "tesseract": ("tesseract-eng",),
        "tesseract-hun": ("tesseract-eng",),
        "tesseract-langpack-hun": ("tesseract-eng",),
        "net-snmp-utils": ("perl-Mail-Sender",),
        "libreoffice-core": ("lib64boost_thread1.92.0", "lib64boost_locale1.92.0"),
        "libreoffice-writer": ("lib64boost_thread1.92.0", "lib64boost_locale1.92.0"),
    }
    result = []
    for package in packages:
        result.extend(extra.get(package, ()))
        result.append(package)
    return list(dict.fromkeys(result))



def native_urpmq_command():
    import stat
    for script in ("/usr/bin/urpmq", "/usr/sbin/urpmq"):
        try:
            info = os.stat(script, follow_symlinks=False)
            if (not stat.S_ISREG(info.st_mode) or info.st_uid != 0 or info.st_mode & 0o022):
                continue
            with open(script, "rb") as source:
                if source.readline(256).strip() != b"#!/usr/bin/perl":
                    continue
            if os.access("/usr/bin/perl", os.X_OK):
                return ["/usr/bin/perl", script, "--list"]
        except OSError:
            continue
    raise OSError("Native urpmq is unavailable")


def resolve_urpmi_components(groups):
    """Match optional components against enabled URPMI media."""
    import subprocess
    try:
        result = subprocess.run(
            native_urpmq_command(), stdin=subprocess.DEVNULL, capture_output=True,
            text=True, errors="replace", timeout=30, check=True,
            env=dict(os.environ, LC_ALL="C"))
    except (OSError, subprocess.SubprocessError):
        return {"packages": [], "unavailable": [group[0] for group in groups]}
    names = {line.strip() for line in result.stdout.splitlines()}
    packages, unavailable = [], []
    for group in groups:
        if group == ("cups", "cups-ipp-utils"):
            group = ("cups-common", "cups-ipp-utils", "cups")
        found = next((name for name in group if name in names), None)
        if found:
            packages.append(found)
        else:
            unavailable.append(group[0])
    return {"packages": list(dict.fromkeys(packages)), "unavailable": unavailable}


def resolve_components():
    """Read-only repository lookups, run in a worker process."""
    import subprocess
    program = shutil.which("pkcon")
    packages, unavailable = [], []
    groups = missing_components()
    if is_winshell_271():
        result = resolve_urpmi_components(groups)
        result['packages'] = expand_winshell_packages(result['packages'])
        return result
    for candidates in groups:
        found = None
        for name in candidates:
            if not program:
                break
            try:
                result = subprocess.run(
                    [program, "--noninteractive", "resolve", name],
                    stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE, timeout=30, check=False,
                    env=dict(os.environ, LC_ALL="C"))
                output = (result.stdout + result.stderr).decode("utf-8", "replace").lower()
                missing = any(text in output for text in (
                    "package not found", "no packages were found", "could not find any available package",
                    "no package found", "command failed"))
                # A zero exit code alone is not evidence that resolve found a package.
                listed = re.search(r"(?m)^\s*(?:available|installed)\s+" +
                                   re.escape(name.lower()) + r"(?:-(?=\d)|[;\s]|$)", output)
                if result.returncode == 0 and not missing and listed:
                    found = name
                    break
            except (OSError, subprocess.TimeoutExpired):
                continue
        if found:
            packages.append(found)
        else:
            unavailable.append(candidates[0])
    return {"packages": list(dict.fromkeys(packages)), "unavailable": unavailable}


def repository_failure(output):
    text = output.lower()
    return any(marker in text for marker in (
        "nothing provides", "package not found", "could not find any available package",
        "could not find any available packages", "transaction dependencies",
        "függőségei nem oldhatók fel", "függősége nem oldható fel",
        "conflicts with file", "conflicts with",
    ))


def authorized_install(packages):
    """One polkit invocation for the entire installation and any fallback."""
    import subprocess
    if not packages or not all(isinstance(p, str) and NAME.fullmatch(p) for p in packages):
        return 2
    pkexec = "/usr/bin/pkexec"
    helper = "/usr/libexec/pantherprint/pp-component-install-helper"
    if not os.access(pkexec, os.X_OK) or not os.access(helper, os.X_OK):
        print("Graphical authorization is unavailable.", file=sys.stderr, flush=True)
        return 3
    try:
        return subprocess.call([pkexec, helper, *dict.fromkeys(packages)],
                               stdin=subprocess.DEVNULL)
    except OSError as exc:
        print(str(exc), file=sys.stderr, flush=True)
        return 3


def main(args):
    if not args:
        return 2
    mode, *values = args
    if mode == "plan":
        import json
        print(json.dumps(resolve_components()), flush=True)
        return 0
    if mode == "install":
        # No privileged retries here. The fixed, installed helper owns the
        # whole operation after a single authorization.
        try:
            os.setsid()
        except OSError:
            pass
        return authorized_install(values)
    elif mode == "wizard":
        program = "/usr/bin/package-wizard"
        if len(values) != 1 or not NAME.fullmatch(values[0]) or not os.access(program, os.X_OK):
            return 3
        command = [program, "--install", values[0]]
    elif mode == "authorize":
        program = shutil.which("pkexec")
        if not program or not values:
            return 3
        command = [program, *values]
    else:
        return 2
    try:
        # Without a controlling terminal pkexec cannot fall back to a text password prompt.
        os.setsid()
        fd = os.open(os.devnull, os.O_RDONLY)
        os.dup2(fd, 0)
        if fd != 0:
            os.close(fd)
        os.execv(program, command)
    except OSError as exc:
        print(str(exc), file=sys.stderr)
        return 3


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
