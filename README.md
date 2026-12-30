# PantherPrint Beta 39

Linuxos nyomtatókezelés, PantherScan és dokumentumkonvertálás.

A Beta 39 blackPantherOS 22.1 és WinShell 27.1 alatt az elérhető natív
urpmi csomagkezelőt használja az RPM-frissítéshez. A csomag SHA-256 és
külön GPG-aláírásának ellenőrzése megmarad.

## Csomagok

A `dist/` mappában található az RPM, a külön GPG-aláírás, a DEB és a
SHA256SUMS. A DEB nincs külön GPG-aláírással ellátva. A Debian rendszeren
végzett tényleges nyomtatási és szkennelési próba még szükséges.

Debian alatt a csomag telepítése a letöltés mappájából

```sh
sudo apt install ./pantherprint_0.5.0~beta.39-1_all.deb
```

## DEB építése

```sh
python3 debian/build-deb.py --output /path/to/empty/output
```

A GitHub Actions a csomagot dpkg-deb segítségével is ellenőrzi.

## RPM kiadása

A natív RPM-aláírás, a külön GPG-aláírás és a jegyzék sorrendje a
`kiadas/Beta39-kiadas.md` fájlban olvasható.

## Fejlesztők

Vaizer Ákos · Ferenczi Gábor
