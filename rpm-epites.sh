#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
echo "Kizárólag helyi Beta 38 tesztcsomag készül."
BUILD="$(mktemp -d "$ROOT/rpm-build-XXXXXX")"
mkdir -p "$BUILD"/{BUILD,BUILDROOT,RPMS,SOURCES,SPECS,SRPMS}
tar -C "$(dirname "$ROOT")" --exclude='__pycache__' --exclude='*.pyc' \
    -czf "$BUILD/SOURCES/PantherPrint-kozos-beta38.tar.gz" \
    --transform="s,^$(basename "$ROOT")/usr,PantherPrint-kozos-beta38/usr," "$(basename "$ROOT")/usr"
cp "$ROOT/pantherprint.spec" "$BUILD/SPECS/"
if command -v rpmbuild >/dev/null; then
    rpmbuild --define "_topdir $BUILD" -bb "$BUILD/SPECS/pantherprint.spec"
else
    /usr/bin/python3 "$ROOT/kiadas/epit-rpm-konyvtarral.py" "$BUILD/SPECS/pantherprint.spec" "$BUILD"
fi
echo "Elkészült RPM-ek"
find "$BUILD/RPMS" -name '*.rpm' -print
