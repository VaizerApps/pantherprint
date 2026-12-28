#!/usr/bin/env python3
"""Build a binary RPM using the local RPM 4.18 build library when rpmbuild is absent."""
import ctypes as C
from pathlib import Path
import sys
import os
import rpm

if len(sys.argv) != 3:
    sys.exit("Használat: epit-rpm-konyvtarral.py SPEC TOPDIR")
spec_path, topdir = (str(Path(x).resolve()) for x in sys.argv[1:])
tmp = Path(topdir) / "tmp"
tmp.mkdir(exist_ok=True)
os.environ["TMPDIR"] = str(tmp)
rpm.addMacro("_tmppath", str(tmp))
uncompress = tmp / "rpmuncompress"
uncompress.write_text('#!/bin/sh\n[ "$1" = "-x" ] || exit 1\nexec /usr/bin/tar -xzf "$2"\n')
uncompress.chmod(0o755)
rpm.addMacro("__rpmuncompress", str(uncompress))
rpm.addMacro("__spec_install_post", "%{nil}")
rpm.addMacro("__check_files", "%{nil}")
rpm.addMacro("_topdir", topdir)
rpm.addMacro("_buildhost", "localhost")
build = C.CDLL("librpmbuild.so.9")
core = C.CDLL("librpm.so.9")
ptr = C.c_void_p
core.rpmtsCreate.restype = ptr
core.rpmtsFree.argtypes = [ptr]
build.rpmSpecParse.argtypes = [C.c_char_p, C.c_uint, C.c_char_p]
build.rpmSpecParse.restype = ptr
build.rpmSpecFree.argtypes = [ptr]

class BuildArguments(C.Structure):
    _fields_ = [("pkgFlags", C.c_uint32), ("buildAmount", C.c_uint32),
                ("buildRootOverride", C.c_char_p), ("cookie", C.c_char_p),
                ("rootdir", C.c_char_p)]

build.rpmSpecBuild.argtypes = [ptr, ptr, C.POINTER(BuildArguments)]
build.rpmSpecBuild.restype = C.c_int
ts = core.rpmtsCreate()
spec = build.rpmSpecParse(spec_path.encode(), 0, None)
if not ts or not spec:
    sys.exit("A spec feldolgozása sikertelen.")
try:
    # prep, build, install, file check, binary package
    args = BuildArguments(0, 1 | 2 | 4 | 32 | 128, None, None, b"/")
    result = build.rpmSpecBuild(ts, spec, C.byref(args))
finally:
    build.rpmSpecFree(spec)
    core.rpmtsFree(ts)
sys.exit(result)
