# PantherPrint Beta 37

A csomag a Beta 36 kiadásra épül. Kötelező RPM-függőségként szerepel a printing-system.
Az RPM kiadása 0.beta.37, a program frissítési verziója 0.5.0-beta.37.
Ez a verzió a Beta 18 régi frissítőjének formátumához is illeszkedik.

Futtasd a forrástesztekhez a `PYTHONDONTWRITEBYTECODE=1 /usr/bin/python3 -m unittest discover -s tests -q` parancsot.
Az RPM építéséhez futtasd a `bash rpm-epites.sh` parancsot.
Az épített RPM-et a kiadói kulccsal kell aláírni.

A kiadási jegyzék elkészítését a KIADAS.md ismerteti.
Az éles Drive-jegyzék nem módosul a forrás építésekor.

Ha nincs rpmbuild, az építőszkript az RPM 4.18 build könyvtárát és a python3-rpm modult használja, amennyiben elérhetők.
