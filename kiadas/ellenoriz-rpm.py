#!/usr/bin/env python3
"""Compare RPM file metadata and digests against the extracted release source."""
import hashlib
from pathlib import Path
import posixpath
import subprocess
import sys

rpm, root = sys.argv[1:]
usr = Path(root) / "usr"

def query(fmt):
    return subprocess.check_output(["rpm", "-qp", "--qf", fmt, rpm], text=True)

def fail(message):
    sys.exit("HIBA: " + message)

if query("%{NAME}-%{VERSION}-%{RELEASE}.%{ARCH}") != "pantherprint-0.5.0-0.beta.37.noarch":
    fail("Eltérő RPM-verzió")
requirements = subprocess.check_output(["rpm", "-qp", "--requires", rpm], text=True).splitlines()
if "printing-system" not in requirements or "cups-common" not in requirements:
    fail("Hiányzik a nyomtatási rendszer RPM-függősége")
algo = query("%{FILEDIGESTALGO}").strip()
if algo not in ("1", "8", "(none)"):
    fail("Ismeretlen fájlellenőrzőösszeg")
digest = hashlib.sha256 if algo == "8" else hashlib.md5
expected = {}
for path in usr.rglob("*"):
    name = "/usr/" + path.relative_to(usr).as_posix()
    if path.is_symlink():
        expected[name] = ("link", str(path.readlink()))
    elif path.is_file():
        expected[name] = ("file", path.read_bytes())

rows = query("[%{FILENAMES}\t%{FILEDIGESTS}\t%{FILEMODES:perms}"
             "\t%{FILEUSERNAME}\t%{FILEGROUPNAME}\t%{FILELINKTOS}\n]")
checked = set()
for row in rows.splitlines():
    name, checksum, mode, owner, group, link = row.split("\t")
    if mode.startswith("d"):
        continue
    if name not in expected or name in checked or owner != "root" or group != "root":
        fail("Váratlan fájl vagy tulajdonos " + name)
    kind, data = expected[name]
    if kind == "link":
        def destination(target):
            return posixpath.normpath(posixpath.join(posixpath.dirname(name), target))
        if not mode.startswith("l") or destination(link) != destination(data):
            fail("Eltérő hivatkozás " + name)
    else:
        variants = [data]
        if data.startswith(b"#!/usr/bin/env python3\n"):
            variants.append(data.replace(b"#!/usr/bin/env python3\n", b"#!/usr/bin/python3\n", 1))
        if not mode.startswith("-") or checksum not in {digest(v).hexdigest() for v in variants}:
            fail("Eltérő tartalom " + name)
    if name.startswith("/usr/libexec/pantherprint/") and mode != "-rwxr-xr-x":
        fail("Hibás segédjogosultság " + name)
    checked.add(name)
if not checked or checked != set(expected):
    fail("Hiányzó forrásfájlok")
for option in ("--scripts", "--triggers"):
    if subprocess.check_output(["rpm", "-qp", option, rpm]).strip():
        fail("Váratlan RPM-szkript " + option)
print("Egyező fájlok:", len(checked))
