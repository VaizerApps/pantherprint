# PantherPrint Beta 39 kiadás

A forrás nem tartalmaz kész RPM-et vagy DEB-et.

## Változás

BlackPantherOS 22.1 és WinShell 27.1 alatt az új frissítő a rendszer
root tulajdonú urpmi programját használja, ha elérhető. A letöltött csomag
méretét, SHA-256 értékét és a rögzített kiadói kulccsal készített külön
GPG-aláírást továbbra is ellenőrzi. Az urpmi saját ellenőrzései érvényben
maradnak. Más rendszereken megmarad a PackageKit útvonal.

A Beta 38 frissítője még a régi telepítési útvonalat használja. Ha az
megakad a need-untrusted hibán, a Beta 39 első telepítését a rendszer
csomagkezelőjével kell elvégezni a kiadás ellenőrzése után.

## Kiadói sorrend

1. Építsd meg az RPM-et a szokásos rpm-epites.sh szkripttel.
2. A kész RPM másolatán készíts natív RPM-aláírást a PantherPrint
   Release Signing kulccsal. A kulcs ujjlenyomata
   A8580AA9BBC5548A5147EFE77397A8A7D6DF0C5B.
   Példa RPM 4 rendszeren
   `rpmsign --define "_gpg_name A8580AA9BBC5548A5147EFE77397A8A7D6DF0C5B" --addsign "$R"`
3. Ellenőrizd a natív aláírást az RPM-kulcstárral, amelyben a hiteles
   kiadói nyilvános kulcs szerepel. A NOKEY hiányzó RPM-kulcsot jelez.
4. Ezután készíts külön GPG-aláírást a már natívan aláírt RPM-hez.
   A natív aláírás megváltoztatja az RPM bájtjait.
5. Ellenőrizd a külön aláírást, majd töltsd fel az RPM-et és az .asc fájlt.
6. A jegyzek-beta39.py szkriptnek add át az aláírt RPM útvonalát, a két
   Drive-azonosítót és egy új kimeneti könyvtárat. A szkript az RPM natív
   aláírásának helyi ellenőrzését és a külön GPG-aláírást is megköveteli.
7. A jegyzéket csak ellenőrzött teszt után tedd élessé.

A kiadó privát kulcsa helyben marad. A kliens nem importál automatikusan
kulcsot a rendszer RPM-kulcstárába.
