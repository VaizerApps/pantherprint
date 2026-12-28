#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
OUT="${1:?Add meg az új kimeneti könyvtár teljes útvonalát.}"
FPR="A8580AA9BBC5548A5147EFE77397A8A7D6DF0C5B"
NAME="pantherprint-0.5.0-0.beta.37.noarch.rpm"
[[ "$OUT" = /* && ! -e "$OUT" ]] || { echo "HIBA: új, abszolút kimeneti út kell."; exit 1; }
for tool in rpmbuild rpm gpg gpgv; do
    command -v "$tool" >/dev/null || { echo "HIÁNYZIK: $tool"; exit 1; }
done
gpg --list-secret-keys "$FPR" >/dev/null

echo "===== FORRÁSTESZTEK ====="
(cd "$ROOT"; PYTHONDONTWRITEBYTECODE=1 /usr/bin/python3 -m unittest discover -s tests -q)
echo "===== RPM ÉPÍTÉS ====="
bash "$ROOT/rpm-epites.sh" > "$ROOT/epites.log" 2>&1 || {
    tail -60 "$ROOT/epites.log"; exit 1;
}
mapfile -d '' FILES < <(find "$ROOT" -type f -path "*/RPMS/noarch/$NAME" -print0)
[[ "${#FILES[@]}" -eq 1 ]] || { echo "HIBA: nem egyértelmű RPM."; exit 1; }
rpm -K --nosignature "${FILES[0]}"
/usr/bin/python3 "$ROOT/kiadas/ellenoriz-rpm.py" "${FILES[0]}" "$ROOT"

STAGE="$(mktemp -d "$HOME/PantherPrint-beta37-alairas-XXXXXX")"
trap 'rm -rf -- "$STAGE"' EXIT
cp -- "${FILES[0]}" "$STAGE/$NAME"
echo "===== GPG ALÁÍRÁS ====="
gpg --armor --local-user "$FPR" --output "$STAGE/$NAME.asc" --detach-sign "$STAGE/$NAME"
STATUS="$(gpg --batch --status-fd 1 --verify "$STAGE/$NAME.asc" "$STAGE/$NAME")"
printf '%s\n' "$STATUS" | awk -v f="$FPR" \
    '$2=="VALIDSIG" && ($3==f || $NF==f) {ok=1} END {exit !ok}'
mkdir -- "$OUT"
cp -- "$STAGE/$NAME" "$STAGE/$NAME.asc" "$OUT/"
echo "===== KÉSZ ====="
sha256sum "$OUT/$NAME"
echo "Aláírt csomagok: $OUT"
