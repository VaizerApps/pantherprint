#!/usr/bin/python3
# PantherScan – document scanning for blackPanther OS
# Network scanners: eSCL (AirScan) spoken directly over HTTP, no extra driver needed.
# USB and other scanners: SANE (scanimage).
# License: GPL-3.0-only
import os, sys, re, json, time, shutil, subprocess, datetime
import xml.etree.ElementTree as ET
from pathlib import Path

APP_VERSION = '0.2.0'
APP_TITLE = 'PantherScan 0.2'

LANGS = ('hu', 'en', 'de', 'fr')

# ---------------------------------------------------------------- language

def detect_language(setting=None, *, use_override=True):
    override = os.environ.get('PANTHERSCAN_LANG')
    if use_override and override in LANGS: return override
    if setting in LANGS: return setting
    for var in ('LC_ALL','LC_MESSAGES','LANGUAGE','LANG'):
        for part in os.environ.get(var,'').split(':'):
            if not part: continue
            if part in ('C','POSIX') or part.startswith(('C.','POSIX.')): return 'en'
            code=part[:2].lower()
            return code if code in LANGS else 'en'
    return 'hu'

LANG = detect_language()

def _legacy_tr(text, lang=None):
    lang = lang or LANG
    if lang == 'hu': return text
    row = TRANSLATIONS.get(text)
    return row[LANGS.index(lang) - 1] if row else text

def _qt_catalog(text, lang, fallback):
    if lang not in ('en', 'de', 'fr'):
        return fallback
    if lang not in _qt_catalog_cache:
        try:
            from PySide6.QtCore import QTranslator
            from pathlib import Path
            translator = QTranslator()
            path = Path(__file__).resolve().parent / 'i18n' / ('pantherscan' + '_' + lang + '.qm')
            _qt_catalog_cache[lang] = translator if translator.load(str(path)) else None
        except (ImportError, OSError, RuntimeError):
            _qt_catalog_cache[lang] = None
    translator = _qt_catalog_cache[lang]
    return (translator.translate('pantherscan', text) or fallback) if translator is not None else fallback

_qt_catalog_cache = {}

def tr(text, lang=None):
    lang = lang or LANG
    return _qt_catalog(text, lang, _legacy_tr(text, lang))

# Hungarian source text -> (English, German, French)
TRANSLATIONS = {
    'Síkágyas': ('Flatbed','Flachbett','Vitre'),
    'SZIMULÁCIÓ': ('SIMULATION','SIMULATION','SIMULATION'),
    'Mappa megnyitása': ('Open folder','Ordner öffnen','Ouvrir le dossier'),
    'PDF megnyitása': ('Open PDF','PDF öffnen','Ouvrir le PDF'),
    'Fájl megnyitása': ('Open file','Datei öffnen','Ouvrir le fichier'),
    'A dokumentum sikeresen elmentve.': ('Document saved successfully.','Dokument erfolgreich gespeichert.','Document enregistré avec succès.'),
    'Nem sikerült megnyitni.': ('Could not open.','Öffnen fehlgeschlagen.','Impossible d’ouvrir.'),
    'Szimuláció': ('Simulation','Simulation','Simulation'),
    'Többoldalas PDF készítése': ('Create multi-page PDF','Mehrseitige PDF erstellen','Créer un PDF multipage'),
    'Kész – PDF mentése': ('Done – save PDF','Fertig – PDF speichern','Terminé – enregistrer le PDF'),
    'Sorozat befejezése mentés nélkül': ('End session without saving','Serie ohne Speichern beenden','Terminer sans enregistrer'),
    'Következő oldal': ('Next page','Nächste Seite','Page suivante'),
    'Helyezd be a következő oldalt!': ('Insert the next page!','Nächste Seite einlegen!','Insérez la page suivante !'),
    'A kézi többoldalas módhoz válaszd az üveglapot.': ('Select the flatbed for manual multi-page scanning.','Für manuelles Scannen das Flachbett wählen.','Sélectionnez la vitre pour la numérisation manuelle.'),
    'Szkenner': ('Scanner', 'Scanner', 'Scanner'),
    'Szkennerek keresése': ('Search for scanners', 'Scanner suchen', 'Rechercher des scanners'),
    'Szkennerek keresése…': ('Searching for scanners…', 'Scanner werden gesucht…', 'Recherche des scanners…'),
    'Cím megadása…': ('Enter address…', 'Adresse eingeben…', 'Saisir une adresse…'),
    'Hálózati szkenner címe': ('Network scanner address', 'Adresse des Netzwerkscanners', 'Adresse du scanner réseau'),
    'Add meg a szkenner vagy a nyomtató IP-címét vagy hálózati nevét:': ('Enter the IP address or network name of the scanner or printer:', 'Geben Sie die IP-Adresse oder den Netzwerknamen des Scanners oder Druckers ein:', 'Saisissez l’adresse IP ou le nom réseau du scanner ou de l’imprimante :'),
    'Érvénytelen cím.': ('Invalid address.', 'Ungültige Adresse.', 'Adresse invalide.'),
    'Ezen a címen nem található eSCL-szkenner.': ('No eSCL scanner was found at this address.', 'Unter dieser Adresse wurde kein eSCL-Scanner gefunden.', 'Aucun scanner eSCL trouvé à cette adresse.'),
    'Nem található szkenner': ('No scanner found', 'Kein Scanner gefunden', 'Aucun scanner trouvé'),
    'Nem található szkenner. Ellenőrizd, hogy a készülék be van-e kapcsolva, és ugyanazon a hálózaton van-e. Hálózati szkennernél a címet kézzel is megadhatod.': ('No scanner found. Check that the device is switched on and on the same network. For a network scanner you can also enter its address manually.', 'Kein Scanner gefunden. Prüfen Sie, ob das Gerät eingeschaltet und im selben Netzwerk ist. Bei einem Netzwerkscanner können Sie die Adresse auch manuell eingeben.', 'Aucun scanner trouvé. Vérifiez que l’appareil est allumé et sur le même réseau. Pour un scanner réseau, vous pouvez aussi saisir son adresse.'),
    'Beállítások': ('Settings', 'Einstellungen', 'Paramètres'),
    'Forrás': ('Source', 'Quelle', 'Source'),
    'Üveglap': ('Flatbed', 'Flachbett', 'Vitre'),
    'Lapadagoló (ADF)': ('Document feeder (ADF)', 'Vorlageneinzug (ADF)', 'Chargeur de documents (ADF)'),
    'Színmód': ('Colour mode', 'Farbmodus', 'Mode couleur'),
    'Színes': ('Colour', 'Farbe', 'Couleur'),
    'Szürkeárnyalatos': ('Greyscale', 'Graustufen', 'Niveaux de gris'),
    'Fekete-fehér': ('Black and white', 'Schwarzweiß', 'Noir et blanc'),
    'Felbontás': ('Resolution', 'Auflösung', 'Résolution'),
    'Papírméret': ('Paper size', 'Papierformat', 'Format du papier'),
    'Teljes terület': ('Full area', 'Gesamte Fläche', 'Zone entière'),
    'Előnézet': ('Preview', 'Vorschau', 'Aperçu'),
    'Szkennelés': ('Scan', 'Scannen', 'Numériser'),
    'Megszakítás': ('Cancel', 'Abbrechen', 'Annuler'),
    'Oldalak': ('Pages', 'Seiten', 'Pages'),
    'Forgatás balra': ('Rotate left', 'Nach links drehen', 'Pivoter à gauche'),
    'Forgatás jobbra': ('Rotate right', 'Nach rechts drehen', 'Pivoter à droite'),
    'Fel': ('Up', 'Nach oben', 'Monter'),
    'Le': ('Down', 'Nach unten', 'Descendre'),
    'Törlés': ('Delete', 'Löschen', 'Supprimer'),
    'Mentés': ('Save', 'Speichern', 'Enregistrer'),
    'Formátum': ('Format', 'Format', 'Format'),
    'Mentés…': ('Save…', 'Speichern…', 'Enregistrer…'),
    'Új dokumentum': ('New document', 'Neues Dokument', 'Nouveau document'),
    'Mentés helye': ('Save location', 'Speicherort', 'Emplacement'),
    'PDF-dokumentum (minden oldal egy fájlban)': ('PDF document (all pages in one file)', 'PDF-Dokument (alle Seiten in einer Datei)', 'Document PDF (toutes les pages dans un fichier)'),
    'JPG-képek (oldalanként egy fájl)': ('JPG images (one file per page)', 'JPG-Bilder (eine Datei pro Seite)', 'Images JPG (un fichier par page)'),
    'PNG-képek (oldalanként egy fájl)': ('PNG images (one file per page)', 'PNG-Bilder (eine Datei pro Seite)', 'Images PNG (un fichier par page)'),
    'Szkennelés_': ('Scan_', 'Scan_', 'Numérisation_'),
    'Mentve: ': ('Saved: ', 'Gespeichert: ', 'Enregistré : '),
    'A mentés sikertelen: ': ('Saving failed: ', 'Speichern fehlgeschlagen: ', 'Échec de l’enregistrement : '),
    'Már létezik fájl ezen a néven: ': ('A file with this name already exists: ', 'Eine Datei mit diesem Namen existiert bereits: ', 'Un fichier portant ce nom existe déjà : '),
    'Előnézet készül…': ('Creating preview…', 'Vorschau wird erstellt…', 'Création de l’aperçu…'),
    'Szkennelés folyamatban…': ('Scanning…', 'Scannvorgang läuft…', 'Numérisation en cours…'),
    'Kész. Oldalak száma: ': ('Done. Number of pages: ', 'Fertig. Anzahl der Seiten: ', 'Terminé. Nombre de pages : '),
    '{n}. oldal fogadása…': ('Receiving page {n}…', 'Seite {n} wird empfangen…', 'Réception de la page {n}…'),
    'A szkenner dolgozik…': ('The scanner is working…', 'Der Scanner arbeitet…', 'Le scanner travaille…'),
    'Szkennelési hiba': ('Scan error', 'Scanfehler', 'Erreur de numérisation'),
    'A szkennelés megszakítva.': ('Scanning cancelled.', 'Scannvorgang abgebrochen.', 'Numérisation annulée.'),
    'A szkenner foglalt. Próbáld újra kicsit később.': ('The scanner is busy. Try again a little later.', 'Der Scanner ist belegt. Versuchen Sie es etwas später erneut.', 'Le scanner est occupé. Réessayez un peu plus tard.'),
    'A lapadagoló üres. Tegyél bele lapokat.': ('The document feeder is empty. Load some pages.', 'Der Vorlageneinzug ist leer. Legen Sie Seiten ein.', 'Le chargeur de documents est vide. Chargez des pages.'),
    'A lapadagolóban papírelakadás van.': ('Paper jam in the document feeder.', 'Papierstau im Vorlageneinzug.', 'Bourrage papier dans le chargeur de documents.'),
    'A szkenner fedele nyitva van.': ('The scanner lid is open.', 'Der Scannerdeckel ist offen.', 'Le capot du scanner est ouvert.'),
    'A szkenner nem küldött képet.': ('The scanner did not send an image.', 'Der Scanner hat kein Bild gesendet.', 'Le scanner n’a envoyé aucune image.'),
    'A szkenner nem válaszol. Ellenőrizd, hogy be van-e kapcsolva és elérhető-e a hálózaton.': ('The scanner is not responding. Check that it is switched on and reachable on the network.', 'Der Scanner antwortet nicht. Prüfen Sie, ob er eingeschaltet und im Netzwerk erreichbar ist.', 'Le scanner ne répond pas. Vérifiez qu’il est allumé et accessible sur le réseau.'),
    'A szkenner nem támogatott képformátumot küldött.': ('The scanner sent an unsupported image format.', 'Der Scanner hat ein nicht unterstütztes Bildformat gesendet.', 'Le scanner a envoyé un format d’image non pris en charge.'),
    'A kép túl nagy.': ('The image is too large.', 'Das Bild ist zu groß.', 'L’image est trop grande.'),
    'A szkenner hibát jelzett: ': ('The scanner reported an error: ', 'Der Scanner meldete einen Fehler: ', 'Le scanner a signalé une erreur : '),
    'A szkenner tulajdonságai nem olvashatók.': ('The scanner capabilities cannot be read.', 'Die Scannerfunktionen können nicht gelesen werden.', 'Les capacités du scanner sont illisibles.'),
    'A scanimage program hiányzik (sane-backends csomag).': ('The scanimage program is missing (sane-backends package).', 'Das Programm scanimage fehlt (Paket sane-backends).', 'Le programme scanimage est absent (paquet sane-backends).'),
    'A szkenner beállításainak lekérdezése…': ('Reading scanner settings…', 'Scannereinstellungen werden gelesen…', 'Lecture des paramètres du scanner…'),
    'Kész a szkennelésre.': ('Ready to scan.', 'Bereit zum Scannen.', 'Prêt à numériser.'),
    'Nincs kiválasztott szkenner.': ('No scanner selected.', 'Kein Scanner ausgewählt.', 'Aucun scanner sélectionné.'),
    'Nincs mentendő oldal.': ('There are no pages to save.', 'Keine Seiten zum Speichern.', 'Aucune page à enregistrer.'),
    'Új dokumentumot kezdesz? A nem mentett oldalak elvesznek.': ('Start a new document? Unsaved pages will be lost.', 'Neues Dokument beginnen? Nicht gespeicherte Seiten gehen verloren.', 'Commencer un nouveau document ? Les pages non enregistrées seront perdues.'),
    'Kilépsz? A nem mentett oldalak elvesznek.': ('Quit? Unsaved pages will be lost.', 'Beenden? Nicht gespeicherte Seiten gehen verloren.', 'Quitter ? Les pages non enregistrées seront perdues.'),
    'Várd meg a szkennelés végét, vagy szakítsd meg.': ('Wait for scanning to finish, or cancel it.', 'Warten Sie, bis der Scan abgeschlossen ist, oder brechen Sie ihn ab.', 'Attendez la fin de la numérisation ou annulez-la.'),
    'Nyelv': ('Language', 'Sprache', 'Langue'),
    'Automatikus (rendszer nyelve)': ('Automatic (system language)', 'Automatisch (Systemsprache)', 'Automatique (langue du système)'),
    'A nyelv a program következő indításakor változik meg.': ('The language will change the next time the program starts.', 'Die Sprache ändert sich beim nächsten Programmstart.', 'La langue changera au prochain démarrage du programme.'),
    'Súgó': ('Help', 'Hilfe', 'Aide'),
    'Névjegy': ('About', 'Über', 'À propos'),
    'Fájl': ('File', 'Datei', 'Fichier'),
    'Kilépés': ('Quit', 'Beenden', 'Quitter'),
    'Dokumentumok szkennelése hálózati és USB-s szkennerekkel.': ('Document scanning with network and USB scanners.', 'Dokumente scannen mit Netzwerk- und USB-Scannern.', 'Numérisation de documents avec des scanners réseau et USB.'),
    'Fejlesztők': ('Developers', 'Entwickler', 'Développeurs'),
    'Hálózati szkenner (eSCL)': ('Network scanner (eSCL)', 'Netzwerkscanner (eSCL)', 'Scanner réseau (eSCL)'),
    'USB / SANE': ('USB / SANE', 'USB / SANE', 'USB / SANE'),
    'Nincs oldal. Kattints az Előnézet vagy a Szkennelés gombra.': ('No pages yet. Click Preview or Scan.', 'Noch keine Seiten. Klicken Sie auf Vorschau oder Scannen.', 'Aucune page. Cliquez sur Aperçu ou Numériser.'),
    'Előnézet – nem kerül a dokumentumba': ('Preview – not added to the document', 'Vorschau – wird nicht zum Dokument hinzugefügt', 'Aperçu – non ajouté au document'),
    '{n}. oldal': ('Page {n}', 'Seite {n}', 'Page {n}'),
    '{n} oldal': ('{n} pages', '{n} Seiten', '{n} pages'),
    'OK': ('OK', 'OK', 'OK'), 'Mégse': ('Cancel', 'Abbrechen', 'Annuler'), 'Bezárás': ('Close', 'Schließen', 'Fermer'),
    'Igen': ('Yes', 'Ja', 'Oui'), 'Nem': ('No', 'Nein', 'Non'),
}

TRANSLATIONS.update({'Lapadagoló, kétoldalas': ('Document feeder, two-sided', 'Vorlageneinzug, beidseitig', 'Chargeur, recto verso'), 'Küldés e-mailben…': ('Send by email…', 'Per E-Mail senden…', 'Envoyer par e-mail…'), 'Eszközök': ('Tools', 'Werkzeuge', 'Outils'), 'PDF-eszköztár…': ('PDF tools…', 'PDF-Werkzeuge…', 'Outils PDF…'), 'PDF-eszköztár': ('PDF tools', 'PDF-Werkzeuge', 'Outils PDF'), 'Diagnosztika…': ('Diagnostics…', 'Diagnose…', 'Diagnostic…'), 'Diagnosztika': ('Diagnostics', 'Diagnose', 'Diagnostic'), 'Diagnosztika folyamatban…': ('Running diagnostics…', 'Diagnose läuft…', 'Diagnostic en cours…'), 'Kereshető PDF (szövegfelismeréssel)': ('Searchable PDF (text recognition)', 'Durchsuchbares PDF (Texterkennung)', 'PDF interrogeable (reconnaissance de texte)'), 'Szöveg (szövegfelismeréssel)': ('Text (text recognition)', 'Text (Texterkennung)', 'Texte (reconnaissance de texte)'), 'Szöveg': ('Text', 'Text', 'Texte'), 'Szövegfelismerés: {i}/{n}. oldal…': ('Text recognition: page {i}/{n}…', 'Texterkennung: Seite {i}/{n}…', 'Reconnaissance de texte : page {i}/{n}…'), 'Szövegfelismerés…': ('Text recognition…', 'Texterkennung…', 'Reconnaissance de texte…'), 'A szövegfelismerés nem sikerült: ': ('Text recognition failed: ', 'Texterkennung fehlgeschlagen: ', 'Échec de la reconnaissance de texte : '), 'A levelezőprogram nem indítható. A PDF itt található, csatold kézzel:': ('The email program could not be started. The PDF is here, attach it manually:', 'Das E-Mail-Programm konnte nicht gestartet werden. Das PDF liegt hier, hängen Sie es manuell an:', 'Le logiciel de messagerie n’a pas pu démarrer. Le PDF se trouve ici, joignez-le manuellement :'), 'A PDF csatolva a levélhez: ': ('PDF attached to the email: ', 'PDF an die E-Mail angehängt: ', 'PDF joint au message : '), 'Jelentés másolása': ('Copy report', 'Bericht kopieren', 'Copier le rapport'), 'A kép nem olvasható: ': ('The image cannot be read: ', 'Das Bild kann nicht gelesen werden: ', 'Image illisible : '), 'PDF-fájlok összefűzése': ('Merge PDF files', 'PDF-Dateien zusammenfügen', 'Fusionner des PDF'), 'Szétválasztás oldalanként': ('Split into pages', 'In Seiten aufteilen', 'Séparer par page'), 'Oldalak törlése': ('Delete pages', 'Seiten löschen', 'Supprimer des pages'), 'Oldalak sorrendje': ('Reorder pages', 'Seitenreihenfolge', 'Réordonner les pages'), 'Oldalak forgatása': ('Rotate pages', 'Seiten drehen', 'Pivoter des pages'), 'Tömörítés': ('Compress', 'Komprimieren', 'Compresser'), 'Képekből PDF': ('PDF from images', 'PDF aus Bildern', 'PDF à partir d’images'), 'PDF-oldalak mentése képként': ('Save PDF pages as images', 'PDF-Seiten als Bilder speichern', 'Enregistrer les pages en images'), 'Vízjel hozzáadása': ('Add watermark', 'Wasserzeichen hinzufügen', 'Ajouter un filigrane'), 'Jelszavas védelem': ('Password protection', 'Passwortschutz', 'Protection par mot de passe'), 'Művelet': ('Operation', 'Vorgang', 'Opération'), 'Fájlok hozzáadása…': ('Add files…', 'Dateien hinzufügen…', 'Ajouter des fichiers…'), 'Eltávolítás': ('Remove', 'Entfernen', 'Retirer'), 'pl. 1-3,5,8-z  (z = utolsó oldal)': ('e.g. 1-3,5,8-z  (z = last page)', 'z. B. 1-3,5,8-z  (z = letzte Seite)', 'ex. 1-3,5,8-z  (z = dernière page)'), 'Közepes (képernyőre és nyomtatásra)': ('Medium (screen and printing)', 'Mittel (Bildschirm und Druck)', 'Moyenne (écran et impression)'), 'Erős (kisebb fájl, gyengébb képek)': ('Strong (smaller file, lower image quality)', 'Stark (kleinere Datei, schwächere Bilder)', 'Forte (fichier plus petit, images moins nettes)'), 'Enyhe (jó minőség)': ('Light (good quality)', 'Leicht (gute Qualität)', 'Légère (bonne qualité)'), 'pl. MÁSOLAT': ('e.g. COPY', 'z. B. KOPIE', 'ex. COPIE'), 'Oldalak': ('Pages', 'Seiten', 'Pages'), 'Forgatás': ('Rotation', 'Drehung', 'Rotation'), 'Vízjel szövege': ('Watermark text', 'Wasserzeichentext', 'Texte du filigrane'), 'Jelszó': ('Password', 'Passwort', 'Mot de passe'), 'Jelszó újra': ('Repeat password', 'Passwort wiederholen', 'Répéter le mot de passe'), 'Végrehajtás…': ('Run…', 'Ausführen…', 'Exécuter…'), 'Ehhez a művelethez hiányzik egy program: ': ('A program needed for this operation is missing: ', 'Für diesen Vorgang fehlt ein Programm: ', 'Un programme nécessaire à cette opération manque : '), 'Képek': ('Images', 'Bilder', 'Images'), 'Válassz ki egy fájlt (összefűzésnél és képekből PDF-nél többet is).': ('Select one file (several for merging and for PDF from images).', 'Wählen Sie eine Datei (beim Zusammenfügen und PDF aus Bildern mehrere).', 'Sélectionnez un fichier (plusieurs pour la fusion et le PDF à partir d’images).'), 'Érvénytelen oldalmegadás.': ('Invalid page selection.', 'Ungültige Seitenangabe.', 'Sélection de pages invalide.'), 'Add meg a vízjel szövegét.': ('Enter the watermark text.', 'Geben Sie den Wasserzeichentext ein.', 'Saisissez le texte du filigrane.'), 'A két jelszó nem egyezik, vagy üres.': ('The two passwords differ or are empty.', 'Die Passwörter stimmen nicht überein oder sind leer.', 'Les deux mots de passe diffèrent ou sont vides.'), 'Célmappa': ('Target folder', 'Zielordner', 'Dossier cible'), 'összefűzve': ('merged', 'zusammengefügt', 'fusionné'), 'módosítva': ('edited', 'bearbeitet', 'modifié'), 'forgatva': ('rotated', 'gedreht', 'pivoté'), 'tömörítve': ('compressed', 'komprimiert', 'compressé'), 'vízjeles': ('watermarked', 'Wasserzeichen', 'filigrane'), 'védett': ('protected', 'geschützt', 'protégé'), 'Az eredményt más néven mentsd, mint a forrásfájlt.': ('Save the result under a different name than the source file.', 'Speichern Sie das Ergebnis unter einem anderen Namen als die Quelldatei.', 'Enregistrez le résultat sous un autre nom que le fichier source.'), 'A művelet nem sikerült: ': ('The operation failed: ', 'Der Vorgang ist fehlgeschlagen: ', 'L’opération a échoué : '), 'Folyamatban…': ('Working…', 'In Arbeit…', 'En cours…'), 'Kész: ': ('Done: ', 'Fertig: ', 'Terminé : '), 'A SANE (sane-backends csomag) nincs telepítve, ezért USB-s szkennereket nem lehet használni.': ('SANE (sane-backends package) is not installed, so USB scanners cannot be used.', 'SANE (Paket sane-backends) ist nicht installiert, daher können USB-Scanner nicht verwendet werden.', 'SANE (paquet sane-backends) n’est pas installé ; les scanners USB ne peuvent pas être utilisés.'), 'Csatlakoztatott {v}-készülék, de nincs hozzá engedélyezett szkennerillesztő.': ('A {v} device is connected, but no scanner driver for it is enabled.', 'Ein {v}-Gerät ist angeschlossen, aber kein Scannertreiber dafür ist aktiviert.', 'Un appareil {v} est connecté, mais aucun pilote de scanner n’est activé pour lui.'), 'Csatlakoztatott {v}-készülék, de a SANE nem látja szkennerként.': ('A {v} device is connected, but SANE does not see it as a scanner.', 'Ein {v}-Gerät ist angeschlossen, aber SANE erkennt es nicht als Scanner.', 'Un appareil {v} est connecté, mais SANE ne le voit pas comme scanner.'), 'Ha az illesztő fent van, jogosultsági gond is lehet: húzd ki és dugd vissza a kábelt, vagy jelentkezz ki és be.': ('If the driver is installed, it may be a permission problem: unplug and replug the cable, or log out and back in.', 'Wenn der Treiber installiert ist, kann es ein Berechtigungsproblem sein: Kabel aus- und wieder einstecken oder ab- und wieder anmelden.', 'Si le pilote est installé, il peut s’agir d’un problème de droits : débranchez et rebranchez le câble, ou déconnectez-vous puis reconnectez-vous.'), 'Csatlakoztatott {v}-készülék.': ('A {v} device is connected.', 'Ein {v}-Gerät ist angeschlossen.', 'Un appareil {v} est connecté.'), 'Nem található szkenner. Hálózati készüléknél ellenőrizd, hogy be van-e kapcsolva és ugyanazon a hálózaton van-e; a címet kézzel is megadhatod.': ('No scanner found. For a network device, check that it is on and on the same network; you can also enter its address.', 'Kein Scanner gefunden. Prüfen Sie bei Netzwerkgeräten, ob sie eingeschaltet und im selben Netzwerk sind; die Adresse kann auch manuell eingegeben werden.', 'Aucun scanner trouvé. Pour un appareil réseau, vérifiez qu’il est allumé et sur le même réseau ; vous pouvez aussi saisir son adresse.'), 'Elérhető szkennerek: ': ('Available scanners: ', 'Verfügbare Scanner: ', 'Scanners disponibles : '), 'A HP-szkennereket a HPLIP „hpaio” illesztője kezeli (hplip és lib64sane-hpaio1 csomag).': ('HP scanners are handled by the HPLIP “hpaio” driver (hplip and lib64sane-hpaio1 packages).', 'HP-Scanner werden vom HPLIP-Treiber „hpaio“ unterstützt (Pakete hplip und lib64sane-hpaio1).', 'Les scanners HP sont gérés par le pilote HPLIP « hpaio » (paquets hplip et lib64sane-hpaio1).'), 'A legtöbb Canon-szkennert a SANE „pixma” illesztője kezeli (sane-backends csomag).': ('Most Canon scanners are handled by the SANE “pixma” driver (sane-backends package).', 'Die meisten Canon-Scanner unterstützt der SANE-Treiber „pixma“ (Paket sane-backends).', 'La plupart des scanners Canon sont gérés par le pilote SANE « pixma » (paquet sane-backends).'), 'Epson-szkennerekhez az Epson Scan 2 (epsonscan2) vagy a régebbi Image Scan (iscan) kell; sok típust a SANE „epson2”/„epsonds” illesztője is kezel.': ('Epson scanners need Epson Scan 2 (epsonscan2) or the older Image Scan (iscan); many models also work with the SANE “epson2”/“epsonds” drivers.', 'Epson-Scanner benötigen Epson Scan 2 (epsonscan2) oder das ältere Image Scan (iscan); viele Modelle funktionieren auch mit den SANE-Treibern „epson2“/„epsonds“.', 'Les scanners Epson nécessitent Epson Scan 2 (epsonscan2) ou l’ancien Image Scan (iscan) ; de nombreux modèles fonctionnent aussi avec les pilotes SANE « epson2 »/« epsonds ».'), 'Brother-szkennerekhez a Brother saját illesztője kell (típustól függően brscan4 vagy brscan5) a Brother támogatási oldaláról. Az újabb hálózati típusok illesztő nélkül, eSCL-en is működnek.': ('Brother scanners need Brother’s own driver (brscan4 or brscan5, depending on the model) from the Brother support site. Newer network models also work without a driver over eSCL.', 'Brother-Scanner benötigen den Brother-Treiber (je nach Modell brscan4 oder brscan5) von der Brother-Supportseite. Neuere Netzwerkmodelle funktionieren auch ohne Treiber über eSCL.', 'Les scanners Brother nécessitent le pilote Brother (brscan4 ou brscan5 selon le modèle) depuis le site d’assistance Brother. Les modèles réseau récents fonctionnent aussi sans pilote via eSCL.'), 'Samsung és Xerox multifunkciós készülékeket a SANE „xerox_mfp” illesztője kezeli.': ('Samsung and Xerox multifunction devices are handled by the SANE “xerox_mfp” driver.', 'Samsung- und Xerox-Multifunktionsgeräte unterstützt der SANE-Treiber „xerox_mfp“.', 'Les multifonctions Samsung et Xerox sont gérés par le pilote SANE « xerox_mfp ».'), 'Kyocera-szkennerekhez a Kyocera saját Linux-illesztője kell, vagy hálózaton az eSCL (ha a készülék támogatja).': ('Kyocera scanners need Kyocera’s own Linux driver, or eSCL over the network (if the device supports it).', 'Kyocera-Scanner benötigen den Linux-Treiber von Kyocera oder eSCL im Netzwerk (falls unterstützt).', 'Les scanners Kyocera nécessitent le pilote Linux de Kyocera, ou eSCL en réseau (si l’appareil le prend en charge).')})

# ---------------------------------------------------------------- shared helpers

TRANSLATIONS.update({
    'A szkennelési méretkorlát elérve. Mentsd a dokumentumot, majd folytasd kisebb adagokban.': ('Scan size limit reached. Save the document and continue in smaller batches.', 'Scan-Größenlimit erreicht. Dokument speichern und in kleineren Stapeln fortfahren.', 'Limite de numérisation atteinte. Enregistrez le document et continuez par lots plus petits.')
})
# Beta 18: ADF hibakezeléshez tartozó feliratok.
TRANSLATIONS.update({
    'Átváltás üveglapra': ('Switch to flatbed', 'Zum Flachbett wechseln', 'Passer à la vitre'),
    'Szeretnél átváltani az üveglapos szkennelésre?': (
        'Would you like to switch to flatbed scanning?',
        'Möchten Sie auf das Flachbett wechseln?',
        'Voulez-vous passer à la numérisation sur vitre?'),
})

MAX_DOCUMENT = 300 * 1024 * 1024        # largest image accepted from a scanner
MAX_XML = 2 * 1024 * 1024
MAX_BATCH_BYTES = 256 * 1024 * 1024
MAX_PAGE_PIXELS = 40_000_000
MAX_SESSION_BYTES = 512 * 1024 * 1024
MAX_SCAN_PAGES = 200

def scan_budget(count, size, limit=MAX_BATCH_BYTES):
    if count > MAX_SCAN_PAGES or size > limit:
        raise ScanError(tr('A szkennelési méretkorlát elérve. Mentsd a dokumentumot, majd folytasd kisebb adagokban.'))

HOST_RE = re.compile(r'[A-Za-z0-9][A-Za-z0-9.:-]{0,252}')
PAPER = {  # mm
    'A4': (210.0, 297.0), 'A5': (148.0, 210.0), 'Letter': (215.9, 279.4), 'Legal': (215.9, 355.6),
}
STANDARD_DPI = (75, 100, 150, 200, 300, 400, 600, 1200)

class ScanError(Exception):
    pass

class Cancelled(Exception):
    pass

def mm_to_300(v):
    return int(round(v / 25.4 * 300))

def local(tag):
    return tag.rsplit('}', 1)[-1]

def children(el, name):
    return [c for c in el.iter() if local(c.tag) == name]

def first_text(el, name, default=''):
    for c in el.iter():
        if local(c.tag) == name and c.text: return c.text.strip()
    return default

def avahi_unescape(s):
    return re.sub(r'\\(\d{3})', lambda m: chr(int(m.group(1))), s).replace('\\.', '.').replace('\\\\', '\\')

def url_host(host):
    return '[' + host + ']' if ':' in host and not host.startswith('[') else host

# ---------------------------------------------------------------- eSCL

class ScannerCertificateError(ScanError):
    def __init__(self, origin, fingerprint, changed=False):
        self.origin, self.fingerprint, self.changed = origin, fingerprint, changed
        super().__init__(tr('A szkenner biztonsági azonosítója megváltozott. A kapcsolat nem biztonságos.'))


def certificate_path(origin):
    import hashlib
    root = Path(os.environ.get('XDG_CONFIG_HOME') or Path.home() / '.config') / 'pantherscan' / 'certificates'
    return root / hashlib.sha256(repr(origin).encode()).hexdigest()


def trusted_fingerprint(origin):
    try:
        return certificate_path(origin).read_text().strip()
    except FileNotFoundError:
        return None


def remember_certificate(origin, fingerprint):
    import tempfile, hmac, logging
    path = certificate_path(origin)
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(dir=path.parent)
    try:
        with os.fdopen(fd, 'w') as f:
            f.write(fingerprint + '\n')
        try:
            os.link(name, path)
            logging.getLogger('pantherscan').info('First-use TLS pin: %r %s', origin, fingerprint)
        except FileExistsError:
            if not hmac.compare_digest(trusted_fingerprint(origin) or '', fingerprint):
                raise ScannerCertificateError(origin, fingerprint, True)
    finally:
        os.unlink(name)


class Escl:
    """Minimal eSCL (AirScan) client. Every response is size-limited; nothing is written to the device
    except the scan job itself."""

    def __init__(self, base):
        import urllib.request, ssl
        self.base = base.rstrip('/')
        self.origin = self.url_origin(self.base)
        import http.client, hashlib, hmac
        origin = self.origin
        class CheckedConnection(http.client.HTTPSConnection):
            def connect(self):
                pin = trusted_fingerprint(origin)
                if pin is None:
                    try:
                        super().connect()
                        return
                    except ssl.SSLCertVerificationError:
                        # TLS handshake failed before any HTTP bytes were sent.
                        # Do not reset the HTTP request state via HTTPConnection.close().
                        if self.sock is not None:
                            self.sock.close()
                            self.sock = None
                # This connection is not used for HTTP until its exact certificate is checked.
                self._context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
                self._context.check_hostname = False
                self._context.verify_mode = ssl.CERT_NONE
                try:
                    super().connect()
                    fingerprint = hashlib.sha256(self.sock.getpeercert(binary_form=True)).hexdigest()
                    if pin is None:
                        remember_certificate(origin, fingerprint)
                    elif not hmac.compare_digest(pin, fingerprint):
                        import logging
                        logging.getLogger('pantherscan').warning('TLS pin mismatch: %r %s', origin, fingerprint)
                        raise ScannerCertificateError(origin, fingerprint, True)
                except BaseException:
                    self.close()
                    raise
        class CheckedHandler(urllib.request.HTTPSHandler):
            def https_open(self, req):
                return self.do_open(CheckedConnection, req, context=ssl.create_default_context())
        class NoRedirect(urllib.request.HTTPRedirectHandler):
            def redirect_request(self, *args, **kwargs): return None
        self.opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), CheckedHandler(), NoRedirect())
        self.u = urllib.request

    def request(self, method, path, body=None, timeout=15, limit=MAX_XML, headers=None):
        """Return (status, headers, data). HTTP errors are returned, not raised."""
        import urllib.error, socket
        url = path if path.startswith(('http://', 'https://')) else self.base + path
        if self.url_origin(url) != self.origin:
            raise ScanError('Unsafe scanner request URL')
        req = self.u.Request(url, data=body, method=method, headers=dict(headers or {}, **{'User-Agent': 'PantherScan/' + APP_VERSION}))
        try:
            with self.opener.open(req, timeout=timeout) as r:
                data = r.read(limit + 1)
                if len(data) > limit: raise ScanError(tr('A kép túl nagy.'))
                return r.status, r.headers, data
        except urllib.error.HTTPError as e:
            with e:
                try: data = e.read(65536)
                except Exception: data = b''
                return e.code, e.headers, data
        except (urllib.error.URLError, socket.timeout, ConnectionError, OSError) as e:
            raise ScanError(tr('A szkenner nem válaszol. Ellenőrizd, hogy be van-e kapcsolva és elérhető-e a hálózaton.')) from e

    def capabilities(self):
        status, _, data = self.request('GET', '/ScannerCapabilities', timeout=8)
        if status != 200: raise ScanError(tr('A szkenner tulajdonságai nem olvashatók.'))
        try: return parse_capabilities(data)
        except ET.ParseError as e: raise ScanError(tr('A szkenner tulajdonságai nem olvashatók.')) from e

    def status(self):
        try:
            status, _, data = self.request('GET', '/ScannerStatus', timeout=8)
            if status != 200: return {}
            root = ET.fromstring(data)
            return {'state': first_text(root, 'State'), 'adf': first_text(root, 'AdfState')}
        except ScannerCertificateError:
            raise
        except (ScanError, ET.ParseError):
            return {}

    def scan(self, caps, source, mode, dpi, paper, task, page_cb=None):
        """Scan one page from the flatbed, or every page from the feeder. Returns [(bytes, mime)]."""
        src = caps['sources'].get(source)
        if not src: raise ScanError(tr('A szkenner tulajdonságai nem olvashatók.'))
        st = self.status()
        if source.startswith('Adf') and st.get('adf') in ('ScannerAdfEmpty', 'ScannerAdfInputTrayFailed'):
            raise ScanError(tr('A lapadagoló üres. Tegyél bele lapokat.'))
        if source.startswith('Adf') and st.get('adf') in ('ScannerAdfJam', 'ScannerAdfMispick'):
            raise ScanError(tr('A lapadagolóban papírelakadás van.'))
        if source.startswith('Adf') and st.get('adf') == 'ScannerAdfHatchOpen':
            raise ScanError(tr('A szkenner fedele nyitva van.'))
        fmt = pick_format(src['formats'])
        body = settings_xml(caps.get('version') or '2.0', source, src, mode, dpi, paper, fmt).encode('utf-8')
        location = None
        for attempt in range(20):
            task.check()
            status, headers, data = self.request('POST', '/ScanJobs', body, timeout=20, headers={'Content-Type': 'text/xml'})
            if status in (200, 201) and headers.get('Location'):
                location = headers['Location']; break
            if status == 503:
                task.wait(1.5); continue
            if status == 409 and source.startswith('Adf'): raise ScanError(tr('A lapadagoló üres. Tegyél bele lapokat.'))
            if status == 409: raise ScanError(tr('A szkenner foglalt. Próbáld újra kicsit később.'))
            raise ScanError(tr('A szkenner hibát jelzett: ') + 'HTTP ' + str(status))
        if not location: raise ScanError(tr('A szkenner foglalt. Próbáld újra kicsit később.'))
        location = self.job_url(location)
        task.job = (self, location)
        pages = []
        waited = 0.0
        total_bytes = 0
        try:
            while True:
                task.check()
                if page_cb: page_cb(len(pages) + 1)
                status, headers, data = self.request('GET', location.rstrip('/') + '/NextDocument', timeout=180, limit=MAX_DOCUMENT)
                if status == 200:
                    if not data: raise ScanError(tr('A szkenner nem küldött képet.'))
                    total_bytes += len(data)
                    scan_budget(len(pages)+1, total_bytes)
                    pages.append((data, (headers.get_content_type() if headers else '') or fmt))
                    waited = 0.0
                    if not source.startswith('Adf'): break
                    continue
                if status == 503:
                    if waited > 240: raise ScanError(tr('A szkenner nem válaszol. Ellenőrizd, hogy be van-e kapcsolva és elérhető-e a hálózaton.'))
                    task.wait(1.0); waited += 1.0; continue
                if status in (404, 410):
                    break
                raise ScanError(tr('A szkenner hibát jelzett: ') + 'HTTP ' + str(status))
        finally:
            try:
                self.cancel(location)
            finally:
                task.job = None
        task.check()
        if not pages:
            if source.startswith('Adf'): raise ScanError(tr('A lapadagoló üres. Tegyél bele lapokat.'))
            raise ScanError(tr('A szkenner nem küldött képet.'))
        return pages

    @staticmethod
    def url_origin(url):
        from urllib.parse import urlsplit
        try:
            u = urlsplit(url)
            if u.scheme not in ('http', 'https') or not u.hostname or u.username is not None or u.password is not None:
                raise ValueError('invalid origin')
            return (u.scheme, u.hostname, u.port or (443 if u.scheme == 'https' else 80))
        except ValueError as e:
            raise ScanError('Invalid scanner URL') from e

    def job_url(self, location):
        """Accept only job URLs on the original scheme, host and port."""
        from urllib.parse import urljoin, urlsplit
        url = urljoin(self.base + '/', location.strip())
        if self.url_origin(url) != self.origin or urlsplit(url).fragment:
            raise ScanError('Unsafe scanner job URL')
        return url

    def cancel(self, location):
        try: self.request('DELETE', location, timeout=5)
        except ScanError: pass

def parse_capabilities(data):
    root = ET.fromstring(data)
    caps = {'version': first_text(root, 'Version', '2.0'), 'model': first_text(root, 'MakeAndModel'), 'uuid': first_text(root, 'UUID').lower(), 'sources': {}}
    for source, capname in (('Platen', 'PlatenInputCaps'), ('Adf', 'AdfSimplexInputCaps'), ('AdfDuplex', 'AdfDuplexInputCaps')):
        nodes = children(root, capname)
        if not nodes: continue
        n = nodes[0]
        modes = []; formats = []; dpis = set()
        for c in children(n, 'ColorMode'):
            if c.text and c.text.strip() not in modes: modes.append(c.text.strip())
        for name in ('DocumentFormatExt', 'DocumentFormat'):
            for c in children(n, name):
                if c.text and c.text.strip() not in formats: formats.append(c.text.strip())
        for d in children(n, 'DiscreteResolution'):
            try:
                x = int(first_text(d, 'XResolution')); y = int(first_text(d, 'YResolution'))
                if x == y: dpis.add(x)
            except ValueError: pass
        for r in children(n, 'XResolutionRange'):
            try:
                lo = int(first_text(r, 'Min')); hi = int(first_text(r, 'Max'))
                dpis.update(v for v in STANDARD_DPI if lo <= v <= hi)
            except ValueError: pass
        def num(name, default):
            try: return int(first_text(n, name, str(default)))
            except ValueError: return default
        caps['sources'][source] = {
            'modes': modes or ['RGB24'], 'formats': formats or ['image/jpeg'],
            'dpis': sorted(dpis) or [300],
            'max_w': num('MaxWidth', 2550), 'max_h': num('MaxHeight', 3508),
        }
    if not caps['sources']: raise ET.ParseError('no input sources')
    return caps

ESCL_MODES = {'color': ('RGB24', 'RGB48'), 'gray': ('Grayscale8', 'Grayscale16'), 'bw': ('BlackAndWhite1',)}

def escl_mode(modes, want):
    for m in ESCL_MODES[want]:
        if m in modes: return m
    return modes[0]

def available_modes_escl(modes):
    return [k for k in ('color', 'gray', 'bw') if any(m in modes for m in ESCL_MODES[k])] or ['color']

def pick_format(formats):
    for f in ('image/jpeg', 'image/png'):
        if f in formats: return f
    return formats[0] if formats else 'image/jpeg'

def settings_xml(version, source, src, mode, dpi, paper, fmt):
    if paper in PAPER:
        w, h = (mm_to_300(v) for v in PAPER[paper])
    else:
        w, h = src['max_w'], src['max_h']
    w = max(1, min(w, src['max_w'])); h = max(1, min(h, src['max_h']))
    try: new = tuple(int(x) for x in version.split('.')[:2]) >= (2, 1)
    except ValueError: new = True
    ext = '\n  <scan:DocumentFormatExt>%s</scan:DocumentFormatExt>' % fmt if new else ''
    return ('<?xml version="1.0" encoding="UTF-8"?>\n'
            '<scan:ScanSettings xmlns:scan="http://schemas.hp.com/imaging/escl/2011/05/03" xmlns:pwg="http://www.pwg.org/schemas/2010/12/sm">\n'
            '  <pwg:Version>%s</pwg:Version>\n'
            '  <scan:Intent>Document</scan:Intent>\n'
            '  <pwg:ScanRegions>\n    <pwg:ScanRegion>\n'
            '      <pwg:ContentRegionUnits>escl:ThreeHundredthsOfInches</pwg:ContentRegionUnits>\n'
            '      <pwg:Height>%d</pwg:Height>\n      <pwg:Width>%d</pwg:Width>\n'
            '      <pwg:XOffset>0</pwg:XOffset>\n      <pwg:YOffset>0</pwg:YOffset>\n'
            '    </pwg:ScanRegion>\n  </pwg:ScanRegions>\n'
            '  <pwg:DocumentFormat>%s</pwg:DocumentFormat>%s\n'
            '  <pwg:InputSource>%s</pwg:InputSource>%s\n'
            '  <scan:ColorMode>%s</scan:ColorMode>\n'
            '  <scan:XResolution>%d</scan:XResolution>\n  <scan:YResolution>%d</scan:YResolution>\n'
            '</scan:ScanSettings>\n') % (xml_text(version), h, w, xml_text(fmt), ext, 'Feeder' if source.startswith('Adf') else 'Platen', '\n  <scan:Duplex>true</scan:Duplex>' if source == 'AdfDuplex' else '',
                                         xml_text(escl_mode(src['modes'], mode)), dpi, dpi)

def xml_text(s):
    return str(s).replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;')

# ---------------------------------------------------------------- discovery

def run(args, timeout):
    try:
        r = subprocess.run(args, capture_output=True, timeout=timeout, env=dict(os.environ, LC_ALL='C'))
        return r.returncode, r.stdout.decode('utf-8', 'replace'), r.stderr.decode('utf-8', 'replace')
    except (OSError, subprocess.SubprocessError):
        return -1, '', ''

def discover_escl_avahi():
    found = []
    if not shutil.which('avahi-browse'): return found
    for stype, scheme in (('_uscan._tcp', 'http'), ('_uscans._tcp', 'https')):
        code, out, _ = run(['avahi-browse', '-rpt', stype], 10)
        for line in out.splitlines():
            f = line.split(';')
            if len(f) < 10 or f[0] != '=': continue
            proto, name, addr, port = f[2], avahi_unescape(f[3]), f[7], f[8]
            if proto != 'IPv4' and addr.lower().startswith('fe80'): continue
            txt = dict(t.split('=', 1) for t in re.findall(r'"([^"]*)"', f[9]) if '=' in t)
            rs = txt.get('rs', 'eSCL').strip('/')
            if not port.isdigit() or not HOST_RE.fullmatch(addr): continue
            base = '%s://%s:%s%s' % (scheme, url_host(addr), port, '/' + rs if rs else '')
            model = txt.get('ty') or name
            uuid = (txt.get('UUID') or txt.get('uuid') or '').lower()
            found.append({'kind': 'escl', 'name': model, 'url': base, 'host': addr, 'proto': proto, 'uuid': uuid})
    # Prefer encrypted discovery endpoints.
    found.sort(key=lambda d: (not d['url'].startswith('https://'), d['proto'] != 'IPv4'))
    out, seen = [], set()
    for d in found:
        key = d['uuid'] or d['name'].lower()
        if key in seen: continue
        seen.add(key); out.append(d)
    return out

def cups_hosts():
    from urllib.parse import urlsplit, parse_qs
    hosts = []
    code, out, _ = run(['lpstat', '-v'], 8)
    for line in out.splitlines():
        m = re.match(r'device for [^:]+:\s*(\S+)', line)
        if not m: continue
        uri = m.group(1); host = None
        try:
            u = urlsplit(uri)
            if uri.startswith('hp:/net/') or uri.startswith('hpfax:/net/'):
                q = parse_qs(u.query); host = (q.get('ip') or q.get('hostname') or [None])[0]
            elif u.scheme in ('ipp', 'ipps', 'http', 'https', 'socket', 'lpd'):
                host = u.hostname
        except ValueError:
            continue
        if host and HOST_RE.fullmatch(host) and host not in ('localhost', '127.0.0.1', '::1') and host not in hosts:
            hosts.append(host)
    return hosts

def probe_escl(host, timeout=4):
    """Return a device dict if HOST answers eSCL, else None."""
    if not HOST_RE.fullmatch(host or ''): return None
    for base in ('https://%s/eSCL' % url_host(host), 'http://%s/eSCL' % url_host(host)):
        try:
            client = Escl(base)
            status, _, data = client.request('GET', '/ScannerCapabilities', timeout=timeout)
            if status == 200:
                caps = parse_capabilities(data)
                return {'kind': 'escl', 'name': caps['model'] or host, 'url': base, 'host': host, 'proto': 'IPv4', 'uuid': caps['uuid']}
        except ScannerCertificateError:
            return {'kind': 'escl', 'name': host, 'url': base, 'host': host, 'proto': 'IPv4', 'uuid': ''}
        except (ScanError, ET.ParseError):
            continue
    return None

def discover_sane():
    if not shutil.which('scanimage'): return []
    code, out, _ = run(['scanimage', '-L'], 25)
    devs = []
    for line in out.splitlines():
        m = re.match(r"device [`'](.+?)' is an? (.*)$", line.strip())
        if not m: continue
        dev, desc = m.group(1), m.group(2)
        if dev.startswith('v4l:') or 'webcam' in desc.lower() or 'camera' in desc.lower(): continue
        name = re.sub(r'\s+ip=\S+$', '', desc)
        name = re.sub(r'\s+(flatbed|virtual device|scanner|multi-function peripheral|all-in-one|ADF scanner|eSCL network scanner)$', '', name, flags=re.I)
        name = re.sub(r'^(eSCL|WSD)\s+', '', name).replace('_', ' ').strip() or dev
        devs.append({'kind': 'sane', 'name': name, 'dev': dev, 'desc': desc})
    return devs

def discover(manual_hosts=()):
    escl = discover_escl_avahi()
    hosts = {d['host'] for d in escl}
    for host in list(manual_hosts) + cups_hosts():
        if host in hosts: continue
        d = probe_escl(host, 3)
        if d:
            hosts.add(host)
            # Same device already found by mDNS under another address?
            if not d['uuid'] or all(d['uuid'] != e.get('uuid') for e in escl): escl.append(d)
    names = [d['name'].lower() for d in escl]
    sane = []
    for d in discover_sane():
        dev = d['dev']
        # The same network device is already handled directly over eSCL.
        ip = re.search(r'(?:[?&]|\bip=)ip=([^&\s]+)|\bip=([^&\s]+)', dev + ' ' + d.get('desc', ''))
        ip = ip and (ip.group(1) or ip.group(2))
        if ip in hosts and dev.startswith(('airscan:', 'escl:', 'hpaio:/net')): continue
        plain = re.sub(r'^(hp|hewlett-packard)\s+', '', d['name'].lower())
        if dev.startswith(('airscan:', 'escl:')) and any(plain in n or n.endswith(plain) for n in names): continue
        sane.append(d)
    return escl + sane

TRANSLATIONS.update({
    'Hálózati szkenner (WSD)': (
        'Network scanner (WSD)',
        'Netzwerkscanner (WSD)',
        'Scanner réseau (WSD)'),
    'Hálózati szkenner (SANE)': (
        'Network scanner (SANE)',
        'Netzwerkscanner (SANE)',
        'Scanner réseau (SANE)'),
    'SANE szkenner': (
        'SANE scanner', 'SANE-Scanner', 'Scanner SANE'),
    'A WSD szkennert a rendszer felismerte, de a SANE nem tudta megnyitni. Ellenőrizd a hálózati kapcsolatot, majd indíts új keresést.': (
        'The WSD scanner was detected, but SANE could not open it. Check the network connection and search again.',
        'Der WSD-Scanner wurde erkannt, konnte aber von SANE nicht geöffnet werden. Prüfen Sie die Netzwerkverbindung und suchen Sie erneut.',
        'Le scanner WSD a été détecté, mais SANE ne peut pas l’ouvrir. Vérifiez le réseau et relancez la recherche.')
})

def scanner_kind_label(d):
    kind = d.get('kind', '')
    dev = d.get('dev', '').lower()
    desc = d.get('desc', '').lower()

    if kind == 'demo':
        return tr('Szimuláció')
    if kind == 'escl':
        return tr('Hálózati szkenner (eSCL)')
    if dev.startswith('airscan:w') or 'wsd' in desc:
        return tr('Hálózati szkenner (WSD)')
    if dev.startswith(('airscan:e', 'escl:')):
        return tr('Hálózati szkenner (eSCL)')
    if dev.startswith(('net:', 'hpaio:/net', 'airscan:')) or 'ip=' in desc:
        return tr('Hálózati szkenner (SANE)')
    if 'usb' in dev or 'usb' in desc:
        return tr('USB / SANE')
    return tr('SANE szkenner')

# ---------------------------------------------------------------- SANE

def sane_options_cli(dev):
    if not shutil.which('scanimage'): raise ScanError(tr('A scanimage program hiányzik (sane-backends csomag).'))
    code, out, err = run(['scanimage', '-d', dev, '-A'], 40)
    if code != 0:
        message = tr('A szkenner tulajdonságai nem olvashatók.')
        if dev.lower().startswith('airscan:w'):
            message = tr('A WSD szkennert a rendszer felismerte, de a SANE nem tudta megnyitni. Ellenőrizd a hálózati kapcsolatot, majd indíts új keresést.')
        if err.strip():
            message += '\n\n' + err.strip()[-500:]
        raise ScanError(message)
    return parse_sane_options(out)

def parse_sane_options(out):
    opts = {'modes': [], 'dpis': [], 'sources': [], 'x': None, 'y': None}
    for line in out.splitlines():
        s = line.strip()
        m = re.match(r'--mode\s+(\S+)', s)
        if m: opts['modes'] = [v for v in m.group(1).split('|') if v]
        m = re.match(r'--resolution\s+(\S+?)dpi', s)
        if m:
            spec = m.group(1)
            if '..' in spec:
                try:
                    lo, hi = (float(v) for v in spec.split('..')[:2])
                    opts['dpis'] = [v for v in STANDARD_DPI if lo <= v <= hi]
                except ValueError: pass
            else:
                vals = []
                for v in spec.split('|'):
                    try: vals.append(int(float(v)))
                    except ValueError: pass
                opts['dpis'] = sorted(set(vals))
        m = re.match(r'--source\s+(.+?)\s+\[', s)
        if m: opts['sources'] = [v.strip() for v in m.group(1).split('|') if v.strip()]
        m = re.match(r'-([xy])\s+[\d.]+\.\.([\d.]+)mm', s)
        if m:
            try: opts[m.group(1)] = float(m.group(2))
            except ValueError: pass
    if not opts['dpis']: opts['dpis'] = [150, 300]
    return opts

def sane_mode(modes, want):
    keys = {'color': ('color',), 'gray': ('gray', 'grey'), 'bw': ('lineart', 'binary', 'halftone', 'black')}[want]
    for m in modes:
        if any(k in m.lower() for k in keys): return m
    return None

def available_modes_sane(modes):
    return [k for k in ('color', 'gray', 'bw') if sane_mode(modes, k)] or ['color']

def adf_no_documents_error(message):
    """SANE NO_DOCS=7: angol natív/CLI üzenet vagy a fordított változat."""
    msg = str(message or '')
    if msg == tr('A lapadagoló üres. Tegyél bele lapokat.'):
        return True
    if re.search(r'out of documents|no documents|document feeder is empty|feeder empty|scanneradfempty', msg, re.I):
        return True
    return bool(re.search(r'sane_(?:start|read):[^\n]*\(\s*7\s*\)', msg, re.I))


def sane_is_adf(name):
    n = name.lower()
    return 'adf' in n or 'feeder' in n or 'duplex' in n

def opts_flatbed(opts):
    sources = (opts or {}).get('sources', [])
    for source in sources:
        if any(word in source.lower() for word in ('flatbed', 'platen', 'síkágy')):
            return source
    for source in sources:
        if not sane_is_adf(source) and 'auto' not in source.lower():
            return source
    return None

def sane_scan_cli(dev, opts, source, mode, dpi, paper, task):
    import tempfile
    args = ['scanimage', '-d', dev, '--format=png', '--resolution', str(dpi)]
    m = sane_mode(opts['modes'], mode)
    if m: args += ['--mode', m]
    if source: args += ['--source', source]
    if paper in PAPER:
        w, h = PAPER[paper]
        if opts.get('x'): args += ['-x', '%.1f' % min(w, opts['x'])]
        if opts.get('y'): args += ['-y', '%.1f' % min(h, opts['y'])]
    adf = bool(source) and sane_is_adf(source)
    with tempfile.TemporaryDirectory(prefix='pantherscan-') as tmp:
        if adf: args += ['--batch=' + os.path.join(tmp, 'page%04d.png')]
        else: args += ['--output-file', os.path.join(tmp, 'page0001.png')]
        with tempfile.TemporaryFile() as errors:
            proc = subprocess.Popen(args, stdout=subprocess.DEVNULL, stderr=errors, env=dict(os.environ, LC_ALL='C'))
            task.proc = proc
            try:
                start = time.monotonic()
                while proc.poll() is None:
                    task.check()
                    if time.monotonic() - start > 900:
                        raise ScanError(tr('A szkenner nem válaszol. Ellenőrizd, hogy be van-e kapcsolva és elérhető-e a hálózaton.'))
                    files_now = list(Path(tmp).glob('page*.png'))
                    scan_budget(len(files_now), sum(f.stat().st_size for f in files_now if f.exists()))
                    time.sleep(0.2)
                task.check()
            finally:
                try:
                    if proc.poll() is None:
                        proc.terminate()
                        try: proc.wait(timeout=5)
                        except subprocess.TimeoutExpired:
                            proc.kill(); proc.wait()
                finally:
                    task.proc = None
            errors.seek(max(0, errors.seek(0, os.SEEK_END) - 4096))
            err = errors.read().decode('utf-8', 'replace')[-600:]
        files = sorted(Path(tmp).glob('page*.png'))
        scan_budget(len(files), sum(f.stat().st_size for f in files))
        # SANE_STATUS_NO_DOCS (7) is a normal end of an ADF batch.
        if proc.returncode != 0 and not (adf and files and proc.returncode == 7):
            if adf and proc.returncode == 7:
                raise ScanError(tr('A lapadagoló üres. Tegyél bele lapokat.'))
            raise ScanError(tr('A szkenner hibát jelzett: ') + (err.strip() or 'scanimage ' + str(proc.returncode)))
        from PIL import Image
        pages = []
        for f in files:
            task.check()
            if f.stat().st_size > MAX_DOCUMENT:
                raise ScanError(tr('A kép túl nagy.'))
            try:
                with Image.open(f) as image:
                    if image.format != 'PNG': raise ValueError('PNG')
                    if image.width * image.height > MAX_PAGE_PIXELS: raise ScanError(tr('A kép túl nagy.'))
                    image.verify()
                with Image.open(f) as image:
                    image.load()
            except (OSError, ValueError, SyntaxError, Image.DecompressionBombError) as e:
                raise ScanError(tr('A szkenner hibát jelzett: ') + str(e)) from e
            pages.append((f.read_bytes(), 'image/png'))
        if not pages:
            if adf and re.search(r'out of documents|no documents|feeder', err, re.I):
                raise ScanError(tr('A lapadagoló üres. Tegyél bele lapokat.'))
            raise ScanError(tr('A szkenner hibát jelzett: ') + (err.strip() or 'scanimage ' + str(proc.returncode)))
        return pages

def native_sane_worker(request, folder, task, timeout):
    import tempfile
    worker = Path(__file__).resolve().with_name('ps_sane.py')
    if not worker.is_file(): return None
    with tempfile.TemporaryFile() as output, tempfile.TemporaryFile() as errors:
        proc = subprocess.Popen([sys.executable, str(worker), json.dumps(request), str(folder)], stdout=output, stderr=errors)
        task.proc = proc
        try:
            start = time.monotonic()
            while proc.poll() is None:
                task.check()
                if time.monotonic()-start > timeout: raise ScanError('SANE: timeout')
                time.sleep(.1)
            task.check()
        finally:
            try:
                if proc.poll() is None:
                    proc.terminate()
                    try: proc.wait(timeout=5)
                    except subprocess.TimeoutExpired: proc.kill(); proc.wait()
            finally: task.proc = None
        if proc.returncode == 42: return None
        if proc.returncode:
            errors.seek(max(0, errors.seek(0, os.SEEK_END)-4096))
            detail = errors.read().decode('utf-8', 'replace')[-600:]
            if request.get('action') == 'scan' and request.get('adf') and adf_no_documents_error(detail):
                raise ScanError(tr('A lapadagoló üres. Tegyél bele lapokat.'))
            raise ScanError(tr('A szkenner hibát jelzett: ') + detail)
        output.seek(0)
        return output.read(65536)

def sane_options(dev, task=None):
    import tempfile
    if os.environ.get('PANTHERSCAN_SANE_ENGINE') == 'cli': return sane_options_cli(dev)
    with tempfile.TemporaryDirectory(prefix='ps-sane-') as tmp:
        result = native_sane_worker({'action':'options','dev':dev},tmp,task or Task(),40)
        if result is None: return sane_options_cli(dev)
        return json.loads(result)

def sane_scan(dev, opts, source, mode, dpi, paper, task):
    import tempfile
    if os.environ.get('PANTHERSCAN_SANE_ENGINE') == 'cli': return sane_scan_cli(dev,opts,source,mode,dpi,paper,task)
    with tempfile.TemporaryDirectory(prefix='ps-sane-') as tmp:
        request = dict(action='scan',dev=dev,source=source,mode=sane_mode(opts['modes'],mode),dpi=dpi,size=PAPER.get(paper),adf=bool(source) and sane_is_adf(source))
        result = native_sane_worker(request,tmp,task,900)
        if result is None: return sane_scan_cli(dev,opts,source,mode,dpi,paper,task)
        files=sorted(Path(tmp).glob('page*.png'))
        scan_budget(len(files),sum(f.stat().st_size for f in files))
        if not files: raise ScanError('SANE: no image')
        return [(f.read_bytes(),'image/png') for f in files]

# ---------------------------------------------------------------- task control (used by worker threads)

class Task:
    def __init__(self):
        self.cancelled = False; self.job = None; self.proc = None
    def check(self):
        if self.cancelled: raise Cancelled()
    def wait(self, seconds):
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            self.check(); time.sleep(0.1)

def safe_name(text):
    return re.sub(r'[^\w.-]+', '_', text, flags=re.U).strip('._') or 'scan'


# ================================================================ GUI

if __name__ == '__main__' or os.environ.get('PANTHERSCAN_IMPORT_GUI'):
    from PySide6 import QtWidgets as W, QtCore as C, QtGui as G
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import pantherscan_tools as PT

    def apply_theme(app):
        if isinstance(app, W.QApplication):
            app.setStyle('Fusion')
        palette = G.QPalette()
        for role, color in [('Window', '#101e30'), ('WindowText', '#e5f1fc'), ('Base', '#0b1726'), ('AlternateBase', '#14263b'),
                            ('Text', '#e5f1fc'), ('Button', '#1b334b'), ('ButtonText', '#e5f1fc'), ('Highlight', '#087ba8'),
                            ('HighlightedText', '#ffffff'), ('ToolTipBase', '#172c42'), ('ToolTipText', '#e5f1fc'), ('Link', '#45d5ff')]:
            palette.setColor(getattr(G.QPalette, role), G.QColor(color))
        for role in (G.QPalette.Text, G.QPalette.WindowText, G.QPalette.ButtonText):
            palette.setColor(G.QPalette.Disabled, role, G.QColor('#8193a6'))
        app.setPalette(palette)
        app.setStyleSheet("""
            QWidget { color: #e5f1fc; }
            QMainWindow, QWidget#central { background: #101e30; }
            QDialog, QMessageBox, QMenu { background: #142438; }
            QFrame#scanHeader { background:#172b3d; border:1px solid #34516a; border-radius:8px; }
            QToolButton { background:#1b334b; border:1px solid #41627b; border-radius:5px; padding:5px 8px; }
            QToolButton:hover { border-color:#65d9ff; }
            QGroupBox { background: #192a3a; border: 1px solid #34516a; border-radius: 9px; margin-top: 11px; padding-top: 5px; font-weight: bold; }
            QGroupBox::title { subcontrol-origin: margin; left: 12px; padding: 0 6px; color: #65d9ff; }
            QPushButton { background: qlineargradient(x1:0,y1:0,x2:0,y2:1,stop:0 #294760,stop:1 #152b40); border: 1px solid #41627b; border-radius: 6px; padding: 5px 9px; }
            QPushButton:hover { background: #244b66; border-color: #49cfff; }
            QPushButton:pressed { background: #0c6389; }
            QPushButton:disabled { background: #182638; color: #a0b2c4; border-color: #34495c; }
            QPushButton#primary { background: #12577a; border-color: #39b9df; font-weight: bold; }
            QComboBox, QLineEdit, QAbstractItemView { background: #0b1726; border: 1px solid #34516a; border-radius: 5px; selection-background-color: #087ba8; selection-color: white; }
            QComboBox, QLineEdit { padding: 4px; }
            QComboBox:focus, QPushButton:focus, QLineEdit:focus { border-color: #53d7ff; }
            QScrollArea#view { background: #0b1726; border: 1px solid #34516a; border-radius: 6px; }
            QLabel#hint { color: #80dfff; }
            QProgressBar { background: #0b1726; border: 1px solid #34516a; border-radius: 5px; text-align: center; min-height: 14px; }
            QProgressBar::chunk { background: qlineargradient(x1:0,y1:0,x2:1,y2:0,stop:0 #087db8,stop:1 #31c9e8); border-radius: 4px; }
            QMenuBar { background: #101e30; } QMenuBar::item:selected, QMenu::item:selected { background: #245674; }
            QMenu::item { padding: 5px 22px; }
            QScrollBar:vertical, QScrollBar:horizontal { background: #101e30; width: 9px; height: 9px; margin: 0; }
            QScrollBar::handle { background: #416b86; border-radius: 4px; min-height: 24px; min-width: 24px; }
            QScrollBar::add-line, QScrollBar::sub-line { height: 0; width: 0; }
            QToolTip { background: #172c42; color: #e5f1fc; border: 1px solid #46718d; }
        """)

    # Standard dialog buttons get their text from the desktop in the system language;
    # set them in the language chosen in PantherScan.
    STANDARD_BUTTON_TEXTS = (('Ok', 'OK'), ('Cancel', 'Mégse'), ('Close', 'Bezárás'), ('Yes', 'Igen'), ('No', 'Nem'))
    class StandardButtonTexts(C.QObject):
        def eventFilter(self, obj, event):
            if event.type() == C.QEvent.Show and isinstance(obj, W.QDialogButtonBox):
                for name, text in STANDARD_BUTTON_TEXTS:
                    b = obj.button(getattr(W.QDialogButtonBox, name))
                    if b is not None: b.setText(tr(text))
            return False

    class Worker(C.QThread):
        done = C.Signal(object)
        failed = C.Signal(str)
        progress = C.Signal(str)
        def __init__(self, fn, parent=None):
            super().__init__(parent); self.fn = fn; self.task = Task()
        def run(self):
            try:
                self.done.emit(self.fn(self))
            except Cancelled:
                self.failed.emit('__cancelled__')
            except ScanError as e:
                self.failed.emit(str(e))
            except Exception as e:  # never let a worker crash the program silently
                self.failed.emit(tr('A szkenner hibát jelzett: ') + type(e).__name__ + ': ' + str(e))

    class Page:
        def __init__(self, image, data, mime, dpi):
            self.image = image; self.data = data; self.mime = mime; self.dpi = dpi; self.rotation = 0

    def images_to_pdf(images, path):
        """PDF from image files, one page per image at the image's own resolution."""
        writer = G.QPdfWriter(str(path)); writer.setCreator(APP_TITLE); writer.setResolution(300); painter = None
        try:
            for i, f in enumerate(images):
                image = G.QImage(str(f))
                if image.isNull(): raise OSError(tr('A kép nem olvasható: ') + Path(f).name)
                dpi = image.dotsPerMeterX() * 0.0254 or 150
                if dpi < 30: dpi = 150
                # Photos often say 72 dpi: never make a page larger than A4, scale it to fit instead.
                long_in, short_in = max(image.width(), image.height()) / dpi, min(image.width(), image.height()) / dpi
                if long_in > 11.69 or short_in > 8.27: dpi = max(max(image.width(), image.height()) / 11.69, min(image.width(), image.height()) / 8.27)
                w_mm = image.width() / dpi * 25.4; h_mm = image.height() / dpi * 25.4
                size = G.QPageSize(C.QSizeF(min(w_mm, h_mm), max(w_mm, h_mm)), G.QPageSize.Millimeter, '', G.QPageSize.ExactMatch)
                writer.setPageLayout(G.QPageLayout(size, G.QPageLayout.Landscape if w_mm > h_mm else G.QPageLayout.Portrait, C.QMarginsF(0, 0, 0, 0)))
                if painter is None:
                    painter = G.QPainter()
                    if not painter.begin(writer): raise OSError(str(path))
                else: writer.newPage()
                painter.drawImage(C.QRectF(0, 0, writer.width(), writer.height()), image)
            if painter is None or not painter.end(): raise OSError(str(path))
        finally:
            if painter is not None and painter.isActive(): painter.end()
        return [path]

    def watermark_pdf(path, text):
        """One A4 page with a light diagonal text, used as an overlay."""
        writer = G.QPdfWriter(str(path)); writer.setResolution(72)
        writer.setPageLayout(G.QPageLayout(G.QPageSize(G.QPageSize.A4), G.QPageLayout.Portrait, C.QMarginsF(0, 0, 0, 0)))
        painter = G.QPainter(writer)
        try:
            w, h = writer.width(), writer.height()
            font = G.QFont('Sans Serif'); font.setPixelSize(max(24, int(min(w, h) / max(6, len(text) * 0.55)))); font.setBold(True)
            painter.setFont(font); painter.setPen(G.QColor(120, 120, 120, 90)); painter.setOpacity(0.35)
            painter.translate(w / 2, h / 2); painter.rotate(-45)
            painter.drawText(C.QRectF(-w, -h / 4, 2 * w, h / 2), C.Qt.AlignCenter, text)
        finally:
            painter.end()
        return path

    class PdfToolbox(W.QDialog):
        OPS = [('merge', 'PDF-fájlok összefűzése'), ('split', 'Szétválasztás oldalanként'), ('delete', 'Oldalak törlése'), ('reorder', 'Oldalak sorrendje'),
               ('rotate', 'Oldalak forgatása'), ('compress', 'Tömörítés'), ('img2pdf', 'Képekből PDF'), ('pdf2img', 'PDF-oldalak mentése képként'),
               ('watermark', 'Vízjel hozzáadása'), ('encrypt', 'Jelszavas védelem')]
        def __init__(self, parent):
            super().__init__(parent); self.setWindowTitle(APP_TITLE + ' – ' + tr('PDF-eszköztár')); self.resize(640, 460)
            self.worker = None
            lay = W.QVBoxLayout(self)
            form = W.QFormLayout(); lay.addLayout(form)
            self.op = W.QComboBox()
            for code, label in self.OPS: self.op.addItem(tr(label), code)
            form.addRow(tr('Művelet'), self.op)
            self.files = W.QListWidget(); lay.addWidget(self.files, 1)
            row = W.QHBoxLayout(); lay.addLayout(row)
            for label, fn in ((tr('Fájlok hozzáadása…'), self.add_files), (tr('Eltávolítás'), self.remove), (tr('Fel'), lambda: self.move(-1)), (tr('Le'), lambda: self.move(1))):
                b = W.QPushButton(label); b.clicked.connect(fn); row.addWidget(b)
            self.params = W.QFormLayout(); lay.addLayout(self.params)
            self.pages = W.QLineEdit(); self.pages.setPlaceholderText(tr('pl. 1-3,5,8-z  (z = utolsó oldal)'))
            self.angle = W.QComboBox()
            for a in (90, 180, 270): self.angle.addItem('%d°' % a, a)
            self.level = W.QComboBox()
            for code, label in (('ebook', tr('Közepes (képernyőre és nyomtatásra)')), ('screen', tr('Erős (kisebb fájl, gyengébb képek)')), ('printer', tr('Enyhe (jó minőség)'))): self.level.addItem(label, code)
            self.imgfmt = W.QComboBox(); self.imgfmt.addItem('PNG', 'png'); self.imgfmt.addItem('JPG', 'jpeg')
            self.dpi = W.QComboBox()
            for d in (100, 150, 200, 300): self.dpi.addItem('%d dpi' % d, d)
            self.dpi.setCurrentIndex(1)
            self.text = W.QLineEdit(); self.text.setPlaceholderText(tr('pl. MÁSOLAT'))
            self.pw1 = W.QLineEdit(); self.pw1.setEchoMode(W.QLineEdit.Password); self.pw2 = W.QLineEdit(); self.pw2.setEchoMode(W.QLineEdit.Password)
            self.rows = {}
            for key, label, widget in (('pages', tr('Oldalak'), self.pages), ('angle', tr('Forgatás'), self.angle), ('level', tr('Tömörítés'), self.level),
                                       ('imgfmt', tr('Formátum'), self.imgfmt), ('dpi', tr('Felbontás'), self.dpi), ('text', tr('Vízjel szövege'), self.text),
                                       ('pw1', tr('Jelszó'), self.pw1), ('pw2', tr('Jelszó újra'), self.pw2)):
                lab = W.QLabel(label); self.params.addRow(lab, widget); self.rows[key] = (lab, widget)
            self.status = W.QLabel(); self.status.setWordWrap(True); self.status.setTextFormat(C.Qt.PlainText); lay.addWidget(self.status)
            row = W.QHBoxLayout(); lay.addLayout(row)
            self.go = W.QPushButton(tr('Végrehajtás…')); self.go.setObjectName('primary'); self.go.clicked.connect(self.execute)
            close = W.QPushButton(tr('Bezárás')); close.clicked.connect(self.reject)
            row.addStretch(1); row.addWidget(self.go); row.addWidget(close)
            self.op.currentIndexChanged.connect(self.op_changed); self.op_changed()

        NEEDS = {'merge': (), 'split': (), 'delete': ('pages',), 'reorder': ('pages',), 'rotate': ('pages', 'angle'), 'compress': ('level',),
                 'img2pdf': (), 'pdf2img': ('imgfmt', 'dpi'), 'watermark': ('text',), 'encrypt': ('pw1', 'pw2')}
        TOOLS = {'merge': 'qpdf', 'split': 'qpdf', 'delete': 'qpdf', 'reorder': 'qpdf', 'rotate': 'qpdf', 'compress': 'qpdf', 'img2pdf': None,
                 'pdf2img': 'pdftoppm', 'watermark': 'qpdf', 'encrypt': 'qpdf'}

        def op_changed(self, *a):
            op = self.op.currentData()
            for key, (lab, widget) in self.rows.items():
                lab.setVisible(key in self.NEEDS[op]); widget.setVisible(key in self.NEEDS[op])
            tool = self.TOOLS[op]
            package = {'qpdf': 'qpdf', 'pdftoppm': 'poppler-utils'}.get(tool, tool)
            self.status.setText(tr('Ehhez a művelethez hiányzik egy program: ') + str(tool) + ' (' + str(package) + ')' if tool and not PT.have(tool) else '')
            self.go.setEnabled(not tool or PT.have(tool))

        def add_files(self):
            images = self.op.currentData() == 'img2pdf'
            filt = tr('Képek') + ' (*.png *.jpg *.jpeg *.tif *.tiff *.bmp)' if images else 'PDF (*.pdf)'
            files, _ = W.QFileDialog.getOpenFileNames(self, tr('Fájlok hozzáadása…'), str(Path.home()), filt)
            for f in files: self.files.addItem(f)

        def remove(self):
            for item in self.files.selectedItems(): self.files.takeItem(self.files.row(item))

        def move(self, step):
            r = self.files.currentRow(); n = r + step
            if 0 <= r < self.files.count() and 0 <= n < self.files.count():
                item = self.files.takeItem(r); self.files.insertItem(n, item); self.files.setCurrentRow(n)

        def execute(self):
            if self.worker is not None and self.worker.isRunning(): return
            op = self.op.currentData(); files = [self.files.item(i).text() for i in range(self.files.count())]
            if not files or (op not in ('merge', 'img2pdf') and len(files) != 1):
                self.status.setText(tr('Válassz ki egy fájlt (összefűzésnél és képekből PDF-nél többet is).')); return
            if op in ('delete', 'reorder') or (op == 'rotate' and self.pages.text().strip()):
                try: PT.check_pages(self.pages.text())
                except PT.ToolError: self.status.setText(tr('Érvénytelen oldalmegadás.')); return
            if op == 'watermark' and not self.text.text().strip(): self.status.setText(tr('Add meg a vízjel szövegét.')); return
            if op == 'encrypt' and (not self.pw1.text() or self.pw1.text() != self.pw2.text()):
                self.status.setText(tr('A két jelszó nem egyezik, vagy üres.')); return
            src = Path(files[0])
            if op in ('split', 'pdf2img'):
                out = W.QFileDialog.getExistingDirectory(self, tr('Célmappa'), str(src.parent))
                if not out: return
            else:
                suffix = {'merge': tr('összefűzve'), 'delete': tr('módosítva'), 'reorder': tr('módosítva'), 'rotate': tr('forgatva'), 'compress': tr('tömörítve'),
                          'img2pdf': '', 'watermark': tr('vízjeles'), 'encrypt': tr('védett')}[op]
                default = src.with_name(src.stem + ('-' + suffix if suffix else '') + '.pdf')
                out, _ = W.QFileDialog.getSaveFileName(self, tr('Mentés helye'), str(default), 'PDF (*.pdf)')
                if not out: return
                if not out.lower().endswith('.pdf'): out += '.pdf'
                if any(Path(out).resolve() == Path(f).resolve() for f in files):
                    self.status.setText(tr('Az eredményt más néven mentsd, mint a forrásfájlt.')); return
            pages = self.pages.text(); angle = self.angle.currentData(); level = self.level.currentData()
            imgfmt = self.imgfmt.currentData(); dpi = self.dpi.currentData(); text = self.text.text().strip(); pw = self.pw1.text()
            stamp = None
            if op == 'watermark':
                import tempfile
                self.tmpdir = tempfile.TemporaryDirectory(prefix='pantherscan-wm-'); stamp = watermark_pdf(Path(self.tmpdir.name) / 'wm.pdf', text)
            single = op not in ('split', 'pdf2img')
            target = out + '.part' if single else out   # a failed run never leaves a half-written file
            def job(worker):
                try:
                    result = run_op(target)
                    if single:
                        os.replace(target, out); return [out]
                    return result
                except PT.ToolError as e:
                    raise ScanError(tr('A művelet nem sikerült: ') + str(e))
                except OSError as e:
                    raise ScanError(tr('A művelet nem sikerült: ') + str(e))
                finally:
                    if single and os.path.exists(target): os.unlink(target)
            def run_op(out):
                if True:
                    if op == 'merge': return PT.merge(files, out)
                    if op == 'split': return PT.split(src, out)
                    if op == 'delete': return PT.delete_pages(src, pages, out)
                    if op == 'reorder': return PT.reorder_pages(src, pages, out)
                    if op == 'rotate': return PT.rotate(src, angle, pages.strip() or '1-z', out)
                    if op == 'compress': return PT.compress(src, out, level)
                    if op == 'img2pdf': return images_to_pdf(files, out)
                    if op == 'pdf2img': return PT.pdf_to_images(src, out, imgfmt, dpi)
                    if op == 'watermark': return PT.overlay(src, stamp, out)
                    if op == 'encrypt': return PT.encrypt(src, out, pw)
            self.worker = Worker(job, self); self.worker.done.connect(self.pdf_finished); self.worker.failed.connect(self.pdf_failed)
            self.status.setText(tr('Folyamatban…')); self.go.setEnabled(False); self.worker.start()
            if op == 'encrypt': self.pw1.clear(); self.pw2.clear()

        def pdf_failed(self, message):
            self.worker.wait(2000)
            self.go.setEnabled(True)
            self.status.setText(message)

        def pdf_finished(self, written):
            self.worker.wait(2000); self.go.setEnabled(True)
            self.status.setText(tr('Kész: ') + ', '.join(Path(str(w)).name for w in written[:4]) + (' …' if len(written) > 4 else ''))

    class PantherScan(W.QMainWindow):
        def __init__(self, host=None, embedded=False, parent=None):
            super().__init__(parent)
            self.embedded = embedded
            if embedded:
                self.setWindowFlags(C.Qt.Widget)
            self.start_host = host
            self.demo = '--demo' in sys.argv
            self.multi = False
            self.demo_number = 0
            self.settings = C.QSettings('PantherScan', 'PantherScan-demo' if self.demo else 'PantherScan')
            self.setWindowTitle(APP_TITLE + (' – ' + tr('Szimuláció') if self.demo else '')); self.setMinimumSize(0, 0) if self.embedded else self.setMinimumSize(760, 480)
            icon = G.QIcon(str(Path(__file__).resolve().with_name('pantherscan.png')))
            self.brand_image = G.QImage(str(Path(__file__).resolve().with_name('pantherscan.png')))
            if not self.embedded: W.QApplication.instance().setWindowIcon(icon)
            if not icon.isNull(): self.setWindowIcon(icon)
            self.devices = []; self.caps = None; self.sane_opts = None
            self.pages = []; self.preview_image = None; self.dirty = False
            self.worker = None; self.current_image = None
            self.build_menu(); self.build_ui()
            size = self.settings.value('size', C.QSize(1060, 700))
            screen = W.QApplication.primaryScreen()
            if screen is not None:
                area = screen.availableGeometry()
                size = C.QSize(min(size.width(), area.width() - 20), min(size.height(), area.height() - 40))
            if not self.embedded: self.resize(size)
            C.QTimer.singleShot(100, self.start)

        def start(self):
            # Opened from PantherPrint with a printer's address: use that device straight away.
            if self.demo: self.search(); return
            host = self.start_host
            if not host: self.search(); return
            def found(dev):
                if not dev: self.search(); return
                self.settings.setValue('device', dev['url']); self.search_done([dev])
            self.run_worker(lambda w: probe_escl(host, 6), found, tr('Szkennerek keresése…'))

        # ---------- UI
        def build_menu(self):
            mb = self.menuBar()
            m = mb.addMenu(tr('Fájl'))
            a = m.addAction(tr('Új dokumentum')); a.triggered.connect(self.new_document)
            a = m.addAction(tr('Mentés…')); a.triggered.connect(self.save); a.setShortcut(G.QKeySequence.Save)
            a = m.addAction(tr('Küldés e-mailben…')); a.triggered.connect(self.send_email)
            m.addSeparator()
            if not self.embedded:
                a = m.addAction(tr('Kilépés')); a.triggered.connect(self.close); a.setShortcut(G.QKeySequence.Quit)
            m = mb.addMenu(tr('Beállítások'))
            lm = m.addMenu(tr('Nyelv')); group = G.QActionGroup(self)
            current = self.settings.value('language', '') or ''
            for code, label in (('', tr('Automatikus (rendszer nyelve)')), ('hu', 'Magyar'), ('en', 'English'), ('de', 'Deutsch'), ('fr', 'Français')):
                a = lm.addAction(label); a.setCheckable(True); a.setChecked(code == current); group.addAction(a)
                a.triggered.connect(lambda checked=False, c=code: self.set_language(c))
            m = mb.addMenu(tr('Eszközök'))
            a = m.addAction(tr('PDF-eszköztár…')); a.triggered.connect(lambda: PdfToolbox(self).exec())
            a = m.addAction(tr('Diagnosztika…')); a.triggered.connect(self.diagnostics)
            m = mb.addMenu(tr('Súgó'))
            a = m.addAction(tr('Névjegy')); a.triggered.connect(self.about)

        def build_ui(self):
            TRANSLATIONS.update({'Keresés': ('Search','Suchen','Rechercher'), 'Többoldalas PDF': ('Multi-page PDF','Mehrseitiges PDF','PDF multipage'), 'Nagyítás': ('Zoom in','Vergrößern','Agrandir'), 'Kicsinyítés': ('Zoom out','Verkleinern','Réduire'), 'Oldalhoz igazítás': ('Fit page','Seite einpassen','Ajuster à la page'), 'OCR nem elérhető': ('OCR unavailable','OCR nicht verfügbar','OCR indisponible')})
            self.zoom_factor = 1.0
            central = W.QWidget(); central.setObjectName('central'); self.setCentralWidget(central)
            root = W.QVBoxLayout(central); root.setContentsMargins(12, 8, 12, 8); root.setSpacing(8)
            header = W.QFrame(); header.setObjectName("scanHeader"); hl = W.QHBoxLayout(header); hl.setContentsMargins(10, 4, 10, 4)
            logo = W.QLabel(); logo.setPixmap(G.QPixmap.fromImage(self.brand_image.scaled(44, 44, C.Qt.KeepAspectRatio, C.Qt.SmoothTransformation))); hl.addWidget(logo)
            banner = G.QPixmap(str(Path(__file__).resolve().parent.parent / "pantherprint" / "workspace-header.png"))
            if not banner.isNull():
                picture = W.QLabel(); picture.setPixmap(banner.scaled(110, 44, C.Qt.KeepAspectRatio, C.Qt.SmoothTransformation)); hl.addWidget(picture)
            brand = W.QLabel("<b>Panther<span style='color:#65d9ff'>Scan</span></b>"); brand.setStyleSheet("font-size:24px"); hl.addWidget(brand); hl.addStretch()
            for action in self.menuBar().actions():
                btn = W.QToolButton(); btn.setText(action.text()); btn.setMenu(action.menu()); btn.setPopupMode(W.QToolButton.InstantPopup); hl.addWidget(btn)
            self.menuBar().hide(); root.addWidget(header)
            outer = W.QHBoxLayout(); outer.setSpacing(12); root.addLayout(outer, 1)
            # left: controls, scrollable on small screens
            panel = W.QWidget(); pl = W.QVBoxLayout(panel); pl.setContentsMargins(8, 8, 12, 8)
            scroll = W.QScrollArea(); scroll.setWidgetResizable(True); scroll.setWidget(panel)
            scroll.setHorizontalScrollBarPolicy(C.Qt.ScrollBarAlwaysOff); scroll.setFrameShape(W.QFrame.NoFrame)
            left = W.QWidget(); left.setMinimumWidth(340)
            left_layout = W.QVBoxLayout(left); left_layout.setContentsMargins(0, 0, 0, 0); left_layout.setSpacing(6)
            left_layout.addWidget(scroll, 1)
            outer.addWidget(left, 4)

            g = W.QGroupBox(tr('Szkenner')); gl = W.QVBoxLayout(g)
            self.device_combo = W.QComboBox(); self.device_combo.currentIndexChanged.connect(self.device_changed)
            gl.addWidget(self.device_combo)
            row = W.QHBoxLayout()
            self.search_btn = W.QPushButton(tr('Keresés')); self.search_btn.clicked.connect(self.search)
            self.manual_btn = W.QPushButton(tr('Cím megadása…')); self.manual_btn.clicked.connect(self.add_manual)
            row.addWidget(self.search_btn); row.addWidget(self.manual_btn); gl.addLayout(row)
            pl.addWidget(g)

            g = W.QGroupBox(tr('Beállítások')); form = W.QFormLayout(g)
            self.source_combo = W.QComboBox(); self.mode_combo = W.QComboBox(); self.dpi_combo = W.QComboBox(); self.paper_combo = W.QComboBox()
            self.source_combo.currentIndexChanged.connect(self.source_changed)
            for code, label in (('A4', 'A4'), ('A5', 'A5'), ('Letter', 'Letter'), ('Legal', 'Legal'), ('full', tr('Teljes terület'))):
                self.paper_combo.addItem(label, code)
            self.paper_combo.setCurrentIndex(max(0, self.paper_combo.findData(self.settings.value('paper', 'A4'))))
            form.addRow(tr('Forrás'), self.source_combo); form.addRow(tr('Színmód'), self.mode_combo)
            form.addRow(tr('Felbontás'), self.dpi_combo); form.addRow(tr('Papírméret'), self.paper_combo)
            pl.addWidget(g)

            row = W.QHBoxLayout()
            self.preview_btn = W.QPushButton(tr('Előnézet')); self.preview_btn.clicked.connect(lambda: self.start_scan(True))
            self.scan_btn = W.QPushButton(tr('Szkennelés')); self.scan_btn.setObjectName('primary'); self.scan_btn.clicked.connect(lambda: self.start_scan(False))
            row.addWidget(self.preview_btn); row.addWidget(self.scan_btn); pl.addLayout(row)
            self.cancel_btn = W.QPushButton(tr('Megszakítás')); self.cancel_btn.clicked.connect(self.cancel); self.cancel_btn.hide()
            pl.addWidget(self.cancel_btn)
            self.multi_btn = W.QPushButton(tr('Többoldalas PDF')); self.multi_btn.clicked.connect(self.begin_multi); pl.addWidget(self.multi_btn)
            self.finish_btn = W.QPushButton(tr('Kész – PDF mentése')); self.finish_btn.clicked.connect(self.finish_multi); pl.addWidget(self.finish_btn)
            self.stop_multi_btn = W.QPushButton(tr('Sorozat befejezése mentés nélkül')); self.stop_multi_btn.clicked.connect(self.stop_multi); pl.addWidget(self.stop_multi_btn)

            g = W.QGroupBox(tr('Oldalak')); gl = W.QVBoxLayout(g)
            self.page_list = W.QListWidget(); self.page_list.setViewMode(W.QListView.IconMode); self.page_list.setIconSize(C.QSize(28, 36))
            self.page_list.setMovement(W.QListView.Static); self.page_list.setResizeMode(W.QListView.Adjust); self.page_list.setFixedHeight(58); self.page_list.setFlow(W.QListView.LeftToRight); self.page_list.setWrapping(False); self.page_list.setHorizontalScrollBarPolicy(C.Qt.ScrollBarAsNeeded); self.page_list.setVerticalScrollBarPolicy(C.Qt.ScrollBarAlwaysOff)
            self.page_list.setSpacing(4); self.page_list.currentRowChanged.connect(self.show_page)
            gl.addWidget(self.page_list)
            grid = W.QHBoxLayout(); grid.setSpacing(5)
            self.rot_l = W.QPushButton(tr('Forgatás balra')); self.rot_r = W.QPushButton(tr('Forgatás jobbra'))
            self.up_btn = W.QPushButton(tr('Fel')); self.down_btn = W.QPushButton(tr('Le')); self.del_btn = W.QPushButton(tr('Törlés'))
            self.rot_l.clicked.connect(lambda: self.rotate(-90)); self.rot_r.clicked.connect(lambda: self.rotate(90))
            self.up_btn.clicked.connect(lambda: self.move(-1)); self.down_btn.clicked.connect(lambda: self.move(1)); self.del_btn.clicked.connect(self.delete_page)
            for btn in (self.rot_l, self.rot_r, self.up_btn, self.down_btn, self.del_btn):
                btn.setFixedSize(34, 28); grid.addWidget(btn)
            grid.addStretch(1)
            gl.setContentsMargins(6, 3, 6, 4); gl.setSpacing(3); gl.addLayout(grid); pages_group = g

            g = W.QGroupBox(tr('Mentés')); gl = W.QVBoxLayout(g)
            self.format_combo = W.QComboBox()
            for code, label in (('pdf', tr('PDF-dokumentum (minden oldal egy fájlban)')), ('jpg', tr('JPG-képek (oldalanként egy fájl)')), ('png', tr('PNG-képek (oldalanként egy fájl)'))):
                self.format_combo.addItem(label, code)
            self.ocr_langs = PT.pick_languages(PT.ocr_languages(), LANG)
            if self.ocr_langs:
                self.format_combo.addItem(tr('Kereshető PDF (szövegfelismeréssel)'), 'pdfocr')
                self.format_combo.addItem(tr('Szöveg (szövegfelismeréssel)'), 'txt')
            self.format_combo.setCurrentIndex(max(0, self.format_combo.findData(self.settings.value('format', 'pdf'))))
            gl.addWidget(self.format_combo)
            row = W.QHBoxLayout()
            self.save_btn = W.QPushButton(tr('Mentés…')); self.save_btn.setObjectName('primary'); self.save_btn.clicked.connect(self.save)
            self.new_btn = W.QPushButton(tr('Új dokumentum')); self.new_btn.clicked.connect(self.new_document)
            row.addWidget(self.save_btn); row.addWidget(self.new_btn); gl.addLayout(row)
            ocr_group = W.QGroupBox('OCR'); ocr_layout = W.QVBoxLayout(ocr_group)
            self.ocr_buttons = []
            for fmt, label, icon in [('pdfocr', 'Kereshető PDF (szövegfelismeréssel)', 'multi_btn'), ('txt', 'Szöveg (szövegfelismeréssel)', 'ocr_text')]:
                btn = W.QPushButton(tr(label)); btn.setIcon(G.QIcon(str(Path(__file__).resolve().parent / 'scan-icons' / (icon + '.svg')))); btn.clicked.connect(lambda checked=False, f=fmt: self.choose_ocr(f)); ocr_layout.addWidget(btn); self.ocr_buttons.append(btn)
            if not self.ocr_langs: ocr_layout.addWidget(W.QLabel(tr('OCR nem elérhető')))
            pl.addWidget(ocr_group)
            pl.addStretch(1)
            # Keep saving controls visible independently of the scrolling panel.
            footer = W.QWidget(); footer_layout = W.QVBoxLayout(footer)
            footer_layout.setContentsMargins(8, 0, 12, 4)
            footer_layout.addWidget(g)
            left_layout.addWidget(footer, 0)

            # right: image view + status
            right = W.QVBoxLayout(); outer.addLayout(right, 6)
            self.view_title = W.QLabel(); self.view_title.setObjectName('hint'); self.view_title.setTextFormat(C.Qt.PlainText)
            toolbar = W.QHBoxLayout(); toolbar.setSpacing(4); toolbar.addWidget(self.view_title, 1)
            for label, icon, factor in [('Kicsinyítés','zoom_out',0.8), ('Nagyítás','zoom_in',1.25), ('Oldalhoz igazítás','fit',0)]:
                btn = W.QToolButton(); btn.setIcon(G.QIcon(str(Path(__file__).resolve().parent / 'scan-icons' / (icon + '.svg')))); btn.setToolTip(tr(label)); btn.setAccessibleName(tr(label)); btn.clicked.connect(lambda checked=False, f=factor: self.change_zoom(f)); toolbar.addWidget(btn)
            right.addLayout(toolbar)
            self.view = W.QScrollArea(); self.view.setObjectName('view'); self.view.setAlignment(C.Qt.AlignCenter)
            self.image_label = W.QLabel(); self.image_label.setAlignment(C.Qt.AlignCenter); self.image_label.setTextFormat(C.Qt.PlainText)
            self.image_label.setSizePolicy(W.QSizePolicy.Ignored, W.QSizePolicy.Ignored)
            self.empty_panel = W.QWidget(); empty_layout = W.QVBoxLayout(self.empty_panel)
            empty_layout.setContentsMargins(12, 12, 12, 12)
            empty_layout.addStretch(1)
            self.brand_label = W.QLabel(); self.brand_label.setAlignment(C.Qt.AlignCenter)
            self.brand_label.setSizePolicy(W.QSizePolicy.Ignored, W.QSizePolicy.Preferred)
            empty_layout.addWidget(self.brand_label)
            hint = W.QLabel(tr('Nincs oldal. Kattints az Előnézet vagy a Szkennelés gombra.')); hint.setWordWrap(True); hint.setAlignment(C.Qt.AlignCenter)
            empty_layout.addWidget(hint); empty_layout.addStretch(1)
            self.view_stack = W.QStackedWidget(); self.view_stack.setContentsMargins(0,0,0,0); self.view_stack.addWidget(self.empty_panel); self.view_stack.addWidget(self.image_label)
            self.view.setWidget(self.view_stack); self.view.setWidgetResizable(True); self.view_stack.layout().setContentsMargins(0,0,0,0)
            self.brand_label.setSizePolicy(W.QSizePolicy.Fixed, W.QSizePolicy.Fixed)
            self.view.viewport().installEventFilter(self)
            right.addWidget(self.view, 1)
            right.addWidget(pages_group, 0)
            self.progress = W.QProgressBar(); self.progress.setRange(0, 0); self.progress.hide(); right.addWidget(self.progress)
            self.status = W.QLabel(); self.status.setTextFormat(C.Qt.PlainText); self.status.setWordWrap(True); right.addWidget(self.status)
            for name in ['rot_l', 'rot_r', 'up_btn', 'down_btn', 'del_btn', 'search_btn', 'manual_btn', 'preview_btn', 'scan_btn', 'save_btn', 'new_btn', 'multi_btn']:
                btn = getattr(self, name); btn.setIcon(G.QIcon(str(Path(__file__).resolve().parent / 'scan-icons' / (name + '.svg')))); btn.setIconSize(C.QSize(18, 18))
                if name in ('rot_l','rot_r','up_btn','down_btn','del_btn'):
                    btn.setToolTip(btn.text()); btn.setAccessibleName(btn.text()); btn.setText('')
            self.refresh_buttons(); self.show_page(-1)

        # ---------- state helpers
        def busy(self):
            return self.worker is not None and self.worker.isRunning()

        def refresh_buttons(self):
            b = self.busy(); has_dev = self.current_device() is not None and (self.caps is not None or self.sane_opts is not None)
            for w in (self.device_combo, self.search_btn, self.manual_btn, self.source_combo, self.mode_combo, self.dpi_combo, self.paper_combo):
                w.setEnabled(not b)
            self.preview_btn.setEnabled(not b and has_dev); self.scan_btn.setEnabled(not b and has_dev)
            row = self.page_list.currentRow(); n = len(self.pages)
            for w in (self.rot_l, self.rot_r, self.del_btn): w.setEnabled(not b and 0 <= row < n)
            self.up_btn.setEnabled(not b and 0 < row < n); self.down_btn.setEnabled(not b and 0 <= row < n - 1)
            self.save_btn.setEnabled(not b and n > 0); self.new_btn.setEnabled(not b and (n > 0 or self.preview_image is not None))
            for btn in self.ocr_buttons: btn.setEnabled(not b and not self.multi and n > 0 and bool(self.ocr_langs))
            self.cancel_btn.setVisible(b); self.progress.setVisible(b)
            self.multi_btn.setEnabled(not b and has_dev and not self.multi)
            self.finish_btn.setVisible(self.multi); self.finish_btn.setEnabled(not b and n > 0)
            self.stop_multi_btn.setVisible(self.multi); self.stop_multi_btn.setEnabled(not b)
            self.scan_btn.setText(tr('Következő oldal') if self.multi else tr('Szkennelés'))
            self.preview_btn.setEnabled(not b and has_dev and not self.multi)
            self.new_btn.setEnabled(not b and not self.multi and (n > 0 or self.preview_image is not None))
            if self.demo: self.manual_btn.setEnabled(False)

        def manual_hosts(self):
            value = self.settings.value('manual_hosts', [])
            if isinstance(value, str): value = [value]   # a one-element list comes back as a plain string
            return [h for h in (value or []) if isinstance(h, str) and HOST_RE.fullmatch(h)]

        def current_device(self):
            i = self.device_combo.currentIndex()
            return self.devices[i] if 0 <= i < len(self.devices) else None

        def run_worker(self, fn, on_done, status):
            if self.worker is not None: self.worker.deleteLater()
            self.worker = Worker(fn, self); self.on_done = on_done
            # Bound methods of this window: Qt delivers them in the GUI thread.
            self.worker.done.connect(self.worker_finished)
            self.worker.failed.connect(self.worker_failed)
            self.worker.progress.connect(self.status.setText)
            self.status.setText(status); self.worker.start(); self.refresh_buttons()

        def worker_finished(self, result):
            self.worker.wait(2000); self.on_done(result); self.refresh_buttons()

        def worker_failed(self, message):
            self.worker.wait(2000); self.refresh_buttons()
            if message == '__cancelled__':
                self.status.setText(tr('A szkennelés megszakítva.')); return
            source = self.source_combo.currentData() or ''
            is_adf = source.startswith('Adf') or sane_is_adf(source)
            if is_adf and not getattr(self, '_last_scan_preview', False) and adf_no_documents_error(message):
                flatbed = 'Platen' if self.caps and 'Platen' in self.caps.get('sources', {}) else opts_flatbed(self.sane_opts)
                idx = self.source_combo.findData(flatbed) if flatbed else -1
                message = tr('A lapadagoló üres. Tegyél bele lapokat.')
                self.status.setText(message)
                if idx >= 0:
                    box = W.QMessageBox(self)
                    box.setIcon(W.QMessageBox.Warning)
                    box.setWindowTitle(tr('Szkennelési hiba'))
                    box.setText(message)
                    box.setInformativeText(tr('Szeretnél átváltani az üveglapos szkennelésre?'))
                    switch = box.addButton(tr('Átváltás üveglapra'), W.QMessageBox.AcceptRole)
                    box.addButton(tr('Mégse'), W.QMessageBox.RejectRole)
                    box.setDefaultButton(switch)
                    box.exec()
                    if box.clickedButton() is switch:
                        old_mode, old_dpi = self.mode_combo.currentData(), self.dpi_combo.currentData()
                        self.source_combo.setCurrentIndex(idx)
                        # A színmód/felbontás marad, ha a síkágy is támogatja.
                        m = self.mode_combo.findData(old_mode)
                        d = self.dpi_combo.findData(old_dpi)
                        if m >= 0: self.mode_combo.setCurrentIndex(m)
                        if d >= 0: self.dpi_combo.setCurrentIndex(d)
                        self.start_scan(False)
                    return
                W.QMessageBox.warning(self, tr('Szkennelési hiba'), message)
                return
            self.status.setText(message)
            W.QMessageBox.warning(self, tr('Szkennelési hiba'), message)

        def cancel(self):
            if self.busy():
                self.worker.task.cancelled = True

        # ---------- devices
        def search(self):
            if self.busy(): return
            if self.demo:
                self.search_done([{'kind':'demo','name':'[SZIMULÁCIÓ] PantherScan','dev':'demo'}]); return
            manual = self.manual_hosts()
            self.run_worker(lambda w: discover(manual), self.search_done, tr('Szkennerek keresése…'))

        def search_done(self, devices):
            self.devices = devices
            self.device_combo.blockSignals(True); self.device_combo.clear()
            for d in devices:
                kind = scanner_kind_label(d)
                self.device_combo.addItem(d['name'] + ' — ' + kind)
            last = self.settings.value('device', '')
            idx = next((i for i, d in enumerate(devices) if (d.get('url') or d.get('dev')) == last), 0)
            self.device_combo.setCurrentIndex(idx if devices else -1)
            self.device_combo.blockSignals(False)
            self.caps = None; self.sane_opts = None
            if not devices:
                self.status.setText(tr('Nem található szkenner. Ellenőrizd, hogy a készülék be van-e kapcsolva, és ugyanazon a hálózaton van-e. Hálózati szkennernél a címet kézzel is megadhatod.'))
                return
            C.QTimer.singleShot(0, self.device_changed)

        def add_manual(self):
            if self.demo: return
            if self.busy(): return
            host, ok = W.QInputDialog.getText(self, tr('Hálózati szkenner címe'), tr('Add meg a szkenner vagy a nyomtató IP-címét vagy hálózati nevét:'))
            host = (host or '').strip()
            if not ok or not host: return
            if not HOST_RE.fullmatch(host):
                W.QMessageBox.warning(self, APP_TITLE, tr('Érvénytelen cím.')); return
            def found(dev):
                if not dev:
                    W.QMessageBox.warning(self, APP_TITLE, tr('Ezen a címen nem található eSCL-szkenner.')); self.status.setText(''); return
                hosts = self.manual_hosts()
                if host not in hosts: self.settings.setValue('manual_hosts', (hosts + [host])[-10:])
                self.settings.setValue('device', dev['url'])
                devices = [d for d in self.devices if d.get('url') != dev['url']] + [dev]
                self.search_done(devices)
            self.run_worker(lambda w: probe_escl(host, 6), found, tr('Szkennerek keresése…'))

        def device_changed(self, *args):
            d = self.current_device()
            self.caps = None; self.sane_opts = None; self.fill_options(); self.refresh_buttons()
            if not d or self.busy(): return
            self.settings.setValue('device', d.get('url') or d.get('dev'))
            if d['kind'] == 'demo':
                self.sane_loaded({'sources':['Flatbed'],'modes':['Color','Gray','Lineart'],'dpis':[150,300,600]}); self.refresh_buttons(); return
            if d['kind'] == 'escl':
                self.run_worker(lambda w: Escl(d['url']).capabilities(), self.caps_loaded, tr('A szkenner beállításainak lekérdezése…'))
            else:
                self.run_worker(lambda w: sane_options(d['dev'], w.task), self.sane_loaded, tr('A szkenner beállításainak lekérdezése…'))

        def caps_loaded(self, caps):
            self.caps = caps; self.fill_options(); self.status.setText(tr('Kész a szkennelésre.'))

        def sane_loaded(self, opts):
            self.sane_opts = opts; self.fill_options(); self.status.setText(tr('Kész a szkennelésre.'))

        def fill_options(self):
            for c in (self.source_combo, self.mode_combo, self.dpi_combo): c.blockSignals(True); c.clear()
            sources = []; modes = []; dpis = []
            if self.caps:
                labels = {'Platen': tr('Üveglap'), 'Adf': tr('Lapadagoló (ADF)'), 'AdfDuplex': tr('Lapadagoló, kétoldalas')}
                for s in ('Platen', 'Adf', 'AdfDuplex'):
                    if s in self.caps['sources']: sources.append((s, labels[s]))
                src = self.caps['sources'][sources[0][0]] if sources else None
                if src: modes = available_modes_escl(src['modes']); dpis = src['dpis']
            elif self.sane_opts:
                o = self.sane_opts
                sources = [(s, tr('Síkágyas') if s.lower() == 'flatbed' else s) for s in o['sources']] or [('', tr('Üveglap'))]
                modes = available_modes_sane(o['modes']) if o['modes'] else ['color']
                dpis = o['dpis']
            for code, label in sources: self.source_combo.addItem(label, code)
            names = {'color': tr('Színes'), 'gray': tr('Szürkeárnyalatos'), 'bw': tr('Fekete-fehér')}
            for m in modes: self.mode_combo.addItem(names[m], m)
            for d in dpis:
                if d <= 1200: self.dpi_combo.addItem('%d dpi' % d, d)
            self.mode_combo.setCurrentIndex(max(0, self.mode_combo.findData(self.settings.value('mode', 'color'))))
            want = int(self.settings.value('dpi', 300) or 300)
            idx = self.dpi_combo.findData(want)
            if idx < 0 and dpis:
                best = min((d for d in dpis if d <= 1200), key=lambda d: abs(d - want), default=None)
                idx = self.dpi_combo.findData(best)
            self.dpi_combo.setCurrentIndex(max(0, idx))
            # Első indításkor Flatbed/Platen, de a felhasználó korábbi választását megőrizzük.
            saved_source = self.settings.value('source', '')
            preferred = 'Platen' if self.caps else opts_flatbed(self.sane_opts)
            idx = self.source_combo.findData(saved_source) if saved_source else -1
            if idx < 0: idx = self.source_combo.findData(preferred)
            self.source_combo.setCurrentIndex(max(0, idx))
            for c in (self.source_combo, self.mode_combo, self.dpi_combo): c.blockSignals(False)

        def source_changed(self, *args):
            # Flatbed and feeder can offer different resolutions and colour modes.
            if not self.caps: return
            s = self.source_combo.currentData()
            src = self.caps['sources'].get(s)
            if not src: return
            mode = self.mode_combo.currentData(); dpi = self.dpi_combo.currentData()
            self.mode_combo.clear(); self.dpi_combo.clear()
            names = {'color': tr('Színes'), 'gray': tr('Szürkeárnyalatos'), 'bw': tr('Fekete-fehér')}
            for m in available_modes_escl(src['modes']): self.mode_combo.addItem(names[m], m)
            for d in src['dpis']:
                if d <= 1200: self.dpi_combo.addItem('%d dpi' % d, d)
            self.mode_combo.setCurrentIndex(max(0, self.mode_combo.findData(mode)))
            self.dpi_combo.setCurrentIndex(max(0, self.dpi_combo.findData(dpi)))

        # ---------- scanning
        def begin_multi(self):
            if self.busy(): return
            if self.pages:
                self.new_document()
                if self.pages: return
            self.multi = True; self.refresh_buttons(); self.start_scan(False)

        def stop_multi(self):
            self.multi = False; self.refresh_buttons()
            self.status.setText(tr('Kész. Oldalak száma: ') + str(len(self.pages)))

        def finish_multi(self):
            if self.busy() or not self.pages: return
            self.format_combo.setCurrentIndex(self.format_combo.findData('pdf'))
            self.save()


        def start_scan(self, preview):
            d = self.current_device()
            if not d or self.busy() or (self.caps is None and self.sane_opts is None):
                if not d: self.status.setText(tr('Nincs kiválasztott szkenner.'))
                return
            self._last_scan_preview = bool(preview)
            source = self.source_combo.currentData() or ''
            mode = self.mode_combo.currentData() or 'color'
            dpi = int(self.dpi_combo.currentData() or 300)
            paper = self.paper_combo.currentData() or 'A4'
            for k, v in (('source', source), ('mode', mode), ('paper', paper)): self.settings.setValue(k, v)
            if preview:
                options = [self.dpi_combo.itemData(i) for i in range(self.dpi_combo.count())]
                dpi = min((x for x in options if x >= 75), default=min(options) if options else 75)
                mode = 'color' if self.mode_combo.findData('color') >= 0 else mode
                # A preview must never pull a sheet through the feeder when there is a flatbed.
                if self.caps and source.startswith('Adf') and 'Platen' in self.caps['sources']: source = 'Platen'
                if opts_flatbed(self.sane_opts) and sane_is_adf(source): source = opts_flatbed(self.sane_opts)
            else:
                self.settings.setValue('dpi', dpi)
            if self.multi and (source.startswith('Adf') or sane_is_adf(source)):
                self.status.setText(tr('A kézi többoldalas módhoz válaszd az üveglapot.')); return
            caps = self.caps; opts = self.sane_opts
            existing_bytes = sum(p.image.sizeInBytes() + len(p.data) for p in self.pages)
            existing_count = len(self.pages)
            if not preview:
                self.preview_image = None
            remaining = MAX_SESSION_BYTES - existing_bytes
            if remaining <= 0 or (not preview and existing_count >= MAX_SCAN_PAGES):
                self.status.setText(tr('A szkennelési méretkorlát elérve. Mentsd a dokumentumot, majd folytasd kisebb adagokban.')); return
            if self.demo:
                if not preview: self.demo_number += 1
                number = self.demo_number if not preview else len(self.pages)+1
                def simulated(worker):
                    worker.task.wait(0.7)
                    dims = {'A4':(210,297),'A5':(148,210),'Letter':(216,279),'Legal':(216,356)}.get(paper,(210,297))
                    width, height = round(dims[0]*dpi/25.4), round(dims[1]*dpi/25.4)
                    if width * height > MAX_PAGE_PIXELS: raise ScanError(tr('A kép túl nagy.'))
                    scan_budget(existing_count + (0 if preview else 1), width * height * 4, remaining)
                    image = G.QImage(width,height,G.QImage.Format_RGB32)
                    image.fill(G.QColor('white')); painter=G.QPainter(image)
                    painter.scale(image.width()/800,image.height()/1100)
                    painter.setPen(G.QColor('#183b55' if mode=='color' else '#333333'))
                    painter.setFont(G.QFont('Sans Serif',24)); painter.drawText(50,90,'PantherScan – ' + tr('SZIMULÁCIÓ'))
                    painter.setFont(G.QFont('Sans Serif',20)); painter.drawText(50,160,tr('{n}. oldal').replace('{n}',str(number)))
                    for i in range(8): painter.drawLine(50,240+i*45,740-(i%3)*80,240+i*45)
                    painter.fillRect(50,680,200,100,G.QColor(['#1689b0','#a45136','#52824a'][number%3] if mode=='color' else '#666666'))
                    painter.end(); worker.task.check()
                    return [Page(image,b'', 'image/png',dpi)]
                self.run_worker(simulated,lambda pages:self.scan_done(pages,preview),tr('Szkennelés folyamatban…')); return
            def job(worker):
                task = worker.task
                cb = lambda n: worker.progress.emit(tr('{n}. oldal fogadása…').replace('{n}', str(n)) if n > 1 else tr('A szkenner dolgozik…'))
                if d['kind'] == 'escl':
                    pages = Escl(d['url']).scan(caps, source or 'Platen', mode, dpi, paper, task, cb)
                else:
                    pages = sane_scan(d['dev'], opts, source, mode, dpi, paper, task)
                out = []
                used = 0
                from PIL import Image
                import io
                for data, mime in pages:
                    task.check()
                    with Image.open(io.BytesIO(data)) as header:
                        pixels = header.width * header.height
                    if pixels > MAX_PAGE_PIXELS: raise ScanError(tr('A kép túl nagy.'))
                    scan_budget(existing_count + (0 if preview else len(out)+1), used + pixels * 8 + len(data), remaining)
                    image = G.QImage.fromData(data)
                    if image.isNull(): raise ScanError(tr('A szkenner nem támogatott képformátumot küldött.'))
                    used += image.sizeInBytes() + len(data)
                    scan_budget(existing_count + (0 if preview else len(out)+1), used, remaining)
                    out.append(Page(image, data, mime, dpi))
                return out
            self.run_worker(job, lambda pages: self.scan_done(pages, preview), tr('Előnézet készül…') if preview else tr('Szkennelés folyamatban…'))

        def scan_done(self, pages, preview):
            if preview:
                self.preview_image = pages[0].image
                self.page_list.clearSelection(); self.page_list.setCurrentRow(-1)
                self.show_image(self.preview_image, tr('Előnézet – nem kerül a dokumentumba'))
                self.status.setText(tr('Kész a szkennelésre.')); return
            for p in pages:
                self.pages.append(p); self.add_thumb(p)
            self.dirty = True
            self.page_list.setCurrentRow(len(self.pages) - 1)
            self.status.setText(tr('Kész. Oldalak száma: ') + str(len(self.pages)) + (' – ' + tr('Helyezd be a következő oldalt!') if self.multi else ''))

        # ---------- pages
        def page_image(self, p):
            if not p.rotation: return p.image
            return p.image.transformed(G.QTransform().rotate(p.rotation), C.Qt.SmoothTransformation)

        def add_thumb(self, p):
            item = W.QListWidgetItem(tr('{n}. oldal').replace('{n}', str(self.page_list.count() + 1)))
            item.setIcon(G.QIcon(G.QPixmap.fromImage(self.page_image(p).scaled(144, 192, C.Qt.KeepAspectRatio, C.Qt.SmoothTransformation))))
            self.page_list.addItem(item)

        def rebuild_thumbs(self, row):
            self.page_list.blockSignals(True); self.page_list.clear()
            for p in self.pages: self.add_thumb(p)
            self.page_list.blockSignals(False)
            self.page_list.setCurrentRow(min(row, len(self.pages) - 1)); self.show_page(self.page_list.currentRow())

        def show_page(self, row):
            if 0 <= row < len(self.pages):
                self.show_image(self.page_image(self.pages[row]), tr('{n}. oldal').replace('{n}', str(row + 1)) + ' / ' + tr('{n} oldal').replace('{n}', str(len(self.pages))))
            elif self.preview_image is not None:
                self.show_image(self.preview_image, tr('Előnézet – nem kerül a dokumentumba'))
            else:
                self.current_image = None; self.image_label.clear(); self.view_stack.setCurrentWidget(self.empty_panel); self.fit_image()
                self.view_title.setText('')
            self.refresh_buttons()

        def show_image(self, image, title):
            self.current_image = image; self.view_stack.setCurrentWidget(self.image_label); self.view_title.setText(title); self.fit_image()

        def choose_ocr(self, fmt):
            idx = self.format_combo.findData(fmt)
            if idx >= 0:
                self.format_combo.setCurrentIndex(idx); self.save()

        def change_zoom(self, factor):
            self.zoom_factor = max(0.5, min(4.0, self.zoom_factor * factor)) if factor else 1.0
            self.fit_image()

        def fit_image(self):
            image = self.current_image
            if image is None or image.isNull():
                self.view_stack.setMinimumSize(0, 0)
                area = self.view.maximumViewportSize()
                side = max(1, min(340, area.width()-32, area.height()-100))
                self.brand_label.setFixedSize(side, side)
                self.brand_label.setAlignment(C.Qt.AlignCenter)
                layout = self.brand_label.parentWidget().layout()
                if layout is not None:
                    layout.setAlignment(self.brand_label, C.Qt.AlignHCenter)
                self.brand_label.setPixmap(G.QPixmap.fromImage(self.brand_image.scaled(side, side, C.Qt.KeepAspectRatio, C.Qt.SmoothTransformation)))
                return
            area = self.view.maximumViewportSize() - C.QSize(6, 6)
            if area.width() < 1 or area.height() < 1: return
            target = image.size(); target.scale(area, C.Qt.KeepAspectRatio)
            target = C.QSize(max(1, round(target.width()*self.zoom_factor)), max(1, round(target.height()*self.zoom_factor)))
            self.view_stack.setMinimumSize(target if self.zoom_factor > 1 else C.QSize(0,0))
            self.image_label.setPixmap(G.QPixmap.fromImage(image.scaled(target, C.Qt.KeepAspectRatio, C.Qt.SmoothTransformation)))

        def eventFilter(self, obj, event):
            if hasattr(self, 'view') and obj is self.view.viewport():
                if event.type() == C.QEvent.Resize:
                    C.QTimer.singleShot(0, self.fit_image)
            return super().eventFilter(obj, event)

        def resizeEvent(self, event):
            super().resizeEvent(event)
            if hasattr(self, 'view_stack'):
                C.QTimer.singleShot(0, self.fit_image)

        def rotate(self, angle):
            row = self.page_list.currentRow()
            if not 0 <= row < len(self.pages): return
            self.pages[row].rotation = (self.pages[row].rotation + angle) % 360; self.dirty = True
            self.rebuild_thumbs(row)

        def move(self, step):
            row = self.page_list.currentRow(); new = row + step
            if not (0 <= row < len(self.pages) and 0 <= new < len(self.pages)): return
            self.pages[row], self.pages[new] = self.pages[new], self.pages[row]; self.dirty = True
            self.rebuild_thumbs(new)

        def delete_page(self):
            row = self.page_list.currentRow()
            if not 0 <= row < len(self.pages): return
            del self.pages[row]; self.dirty = bool(self.pages)
            self.rebuild_thumbs(row)
            self.status.setText(tr('Kész. Oldalak száma: ') + str(len(self.pages)))

        def new_document(self):
            if self.busy() or self.multi: return
            if self.dirty and W.QMessageBox.question(self, APP_TITLE, tr('Új dokumentumot kezdesz? A nem mentett oldalak elvesznek.'), W.QMessageBox.Yes | W.QMessageBox.No, W.QMessageBox.No) != W.QMessageBox.Yes:
                return
            self.pages = []; self.preview_image = None; self.dirty = False; self.demo_number = 0; self.rebuild_thumbs(-1)
            self.status.setText(tr('Kész. Oldalak száma: ') + '0')

        # ---------- saving
        def save(self):
            if self.busy(): return
            if not self.pages:
                self.status.setText(tr('Nincs mentendő oldal.')); return
            fmt = self.format_combo.currentData(); self.settings.setValue('format', fmt)
            folder = self.settings.value('folder', '') or C.QStandardPaths.writableLocation(C.QStandardPaths.DocumentsLocation) or str(Path.home())
            ext = {'pdfocr': 'pdf'}.get(fmt, fmt)
            name = tr('Szkennelés_') + datetime.datetime.now().strftime('%Y-%m-%d_%H-%M') + '.' + ext
            filters = {'pdf': 'PDF (*.pdf)', 'pdfocr': 'PDF (*.pdf)', 'jpg': 'JPEG (*.jpg *.jpeg)', 'png': 'PNG (*.png)', 'txt': tr('Szöveg') + ' (*.txt)'}
            path, _ = W.QFileDialog.getSaveFileName(self, tr('Mentés helye'), str(Path(folder) / name), filters[fmt])
            if not path: return
            p = Path(path)
            if p.suffix.lower() not in (('.jpg', '.jpeg') if fmt == 'jpg' else ('.' + ext,)): p = p.with_name(p.name + '.' + ext)
            self.settings.setValue('folder', str(p.parent))
            if fmt in ('pdfocr', 'txt'):
                self.save_ocr(p, fmt); return
            try:
                written = self.write_pdf(p) if fmt == 'pdf' else self.write_images(p, fmt)
            except OSError as e:
                W.QMessageBox.warning(self, APP_TITLE, tr('A mentés sikertelen: ') + str(e)); return
            self.saved_document(written)

        def saved_document(self, written):
            if not written: return
            path = Path(written[0])
            self.multi = False; self.pages = []; self.preview_image = None
            self.dirty = False; self.demo_number = 0
            self.rebuild_thumbs(-1)
            self.status.setText(tr('Kész. Oldalak száma: ') + '0')
            box = W.QMessageBox(self); box.setWindowTitle(APP_TITLE)
            box.setText(tr('A dokumentum sikeresen elmentve.'))
            box.setInformativeText(str(path))
            folder = box.addButton(tr('Mappa megnyitása'), W.QMessageBox.ActionRole)
            file = box.addButton(tr('PDF megnyitása') if path.suffix.lower() == '.pdf' else tr('Fájl megnyitása'), W.QMessageBox.ActionRole)
            box.addButton(W.QMessageBox.Close)
            box.exec()
            self.status.setText(tr('Kész. Oldalak száma: ') + str(len(self.pages)))
            target = path.parent if box.clickedButton() == folder else path if box.clickedButton() == file else None
            if target is not None and not G.QDesktopServices.openUrl(C.QUrl.fromLocalFile(str(target))):
                W.QMessageBox.warning(self, APP_TITLE, tr('Nem sikerült megnyitni.') + '\n' + str(target))

        def page_files(self, folder):
            # Page images as PNG files with their resolution, for tesseract.
            files = []
            for i, page in enumerate(self.pages, 1):
                image = self.page_image(page); dpm = int(round(page.dpi / 0.0254))
                image.setDotsPerMeterX(dpm); image.setDotsPerMeterY(dpm)
                f = Path(folder) / ('page%04d.png' % i)
                if not image.save(str(f), 'PNG'): raise OSError(str(f))
                files.append(f)
            return files

        def save_ocr(self, path, fmt):
            import tempfile
            langs = self.ocr_langs; dpi = None   # each page PNG carries its own resolution
            def job(worker):
                with tempfile.TemporaryDirectory(prefix='pantherscan-ocr-') as tmp:
                    files = self.page_files(tmp)
                    tmp_out = path.with_name('.' + path.name + '.part')
                    try:
                        PT.ocr_images(files, langs, dpi, out_pdf=str(tmp_out) if fmt == 'pdfocr' else None, out_txt=str(tmp_out) if fmt == 'txt' else None,
                                      progress=lambda i, n: worker.progress.emit(tr('Szövegfelismerés: {i}/{n}. oldal…').replace('{i}', str(i)).replace('{n}', str(n))),
                                      cancelled=lambda: worker.task.cancelled)
                        os.replace(str(tmp_out), str(path))
                    except PT.ToolError as e:
                        if str(e) == 'cancelled': raise Cancelled()
                        raise ScanError(tr('A szövegfelismerés nem sikerült: ') + str(e))
                    finally:
                        if tmp_out.exists(): tmp_out.unlink()
                return [path]
            def done(written):
                self.saved_document(written)
            self.run_worker(job, done, tr('Szövegfelismerés…'))

        def send_email(self):
            if self.busy(): return
            if not self.pages:
                self.status.setText(tr('Nincs mentendő oldal.')); return
            folder = Path(C.QStandardPaths.writableLocation(C.QStandardPaths.CacheLocation) or (Path.home() / '.cache' / 'pantherscan'))
            folder.mkdir(parents=True, exist_ok=True)
            path = folder / (tr('Szkennelés_') + datetime.datetime.now().strftime('%Y-%m-%d_%H-%M') + '.pdf')
            try: self.write_pdf(path)
            except OSError as e:
                W.QMessageBox.warning(self, APP_TITLE, tr('A mentés sikertelen: ') + str(e)); return
            started = False
            if shutil.which('xdg-email'):
                try:
                    subprocess.Popen(['xdg-email', '--subject', path.stem, '--attach', str(path)]); started = True
                except OSError: pass
            if not started:
                W.QMessageBox.information(self, APP_TITLE, tr('A levelezőprogram nem indítható. A PDF itt található, csatold kézzel:') + '\n' + str(path))
            self.status.setText(tr('A PDF csatolva a levélhez: ') + path.name if started else str(path))

        def diagnostics(self):
            if self.demo:
                W.QMessageBox.information(self, APP_TITLE, tr('Szimuláció')); return
            if self.busy(): return
            manual = self.manual_hosts()
            def job(worker):
                escl = discover_escl_avahi()
                for h in manual:
                    d = probe_escl(h, 3)
                    if d: escl.append(d)
                sane = discover_sane(); usb = PT.usb_devices(); backends = PT.sane_backends()
                findings = PT.diagnose(sane, escl, usb, backends, tr)
                return findings, PT.diagnostic_report(findings, {'backends': backends, 'devices': escl + sane, 'usb': usb})
            def done(result):
                findings, report = result
                dlg = W.QDialog(self); dlg.setWindowTitle(APP_TITLE + ' – ' + tr('Diagnosztika')); dlg.resize(720, 480)
                lay = W.QVBoxLayout(dlg)
                icons = {'error': '✖', 'warning': '⚠', 'info': 'ℹ', 'ok': '✔'}
                text = W.QPlainTextEdit(); text.setReadOnly(True)
                text.setPlainText('\n\n'.join(icons.get(sv, '') + ' ' + t + ('\n   ' + d.replace('\n', '\n   ') if d else '') for sv, t, d in findings))
                lay.addWidget(text)
                row = W.QHBoxLayout(); lay.addLayout(row)
                copy = W.QPushButton(tr('Jelentés másolása')); close = W.QPushButton(tr('Bezárás'))
                copy.clicked.connect(lambda: W.QApplication.clipboard().setText(report)); close.clicked.connect(dlg.accept)
                row.addWidget(copy); row.addStretch(1); row.addWidget(close)
                self.status.setText(''); dlg.exec()
            self.run_worker(job, done, tr('Diagnosztika folyamatban…'))

        def write_pdf(self, path):
            tmp = path.with_name('.' + path.name + '.part')
            writer = G.QPdfWriter(str(tmp)); writer.setCreator(APP_TITLE); writer.setTitle(path.stem); writer.setResolution(300)
            painter = None
            try:
                for i, page in enumerate(self.pages):
                    image = self.page_image(page)
                    w_mm = image.width() / page.dpi * 25.4; h_mm = image.height() / page.dpi * 25.4
                    landscape = w_mm > h_mm
                    size = G.QPageSize(C.QSizeF(min(w_mm, h_mm), max(w_mm, h_mm)), G.QPageSize.Millimeter, '', G.QPageSize.ExactMatch)
                    layout = G.QPageLayout(size, G.QPageLayout.Landscape if landscape else G.QPageLayout.Portrait, C.QMarginsF(0, 0, 0, 0))
                    writer.setPageLayout(layout)
                    if painter is None:
                        painter = G.QPainter()
                        if not painter.begin(writer): raise OSError(str(path))
                    else:
                        writer.newPage()
                    painter.drawImage(C.QRectF(0, 0, writer.width(), writer.height()), image)
                if painter is None or not painter.end(): raise OSError(str(path))
                painter = None
                if not tmp.exists() or tmp.stat().st_size == 0: raise OSError(str(path))
                os.replace(str(tmp), str(path))
            finally:
                if painter is not None and painter.isActive(): painter.end()
                if tmp.exists(): tmp.unlink()
            return [path]

        def write_images(self, path, fmt):
            if len(self.pages) == 1: targets = [path]
            else: targets = [path.with_name('%s-%02d%s' % (path.stem, i + 1, path.suffix)) for i in range(len(self.pages))]
            if len(targets) > 1:
                existing = [t for t in targets if t.exists()]
                if existing: raise OSError(tr('Már létezik fájl ezen a néven: ') + existing[0].name)
            for page, target in zip(self.pages, targets):
                if fmt == 'jpg' and page.mime == 'image/jpeg' and not page.rotation:
                    tmp = target.with_name('.' + target.name + '.part')
                    tmp.write_bytes(page.data); os.replace(str(tmp), str(target))   # no recompression
                    continue
                image = self.page_image(page)
                dpm = int(round(page.dpi / 0.0254)); image.setDotsPerMeterX(dpm); image.setDotsPerMeterY(dpm)
                if not image.save(str(target), 'JPG' if fmt == 'jpg' else 'PNG', 92 if fmt == 'jpg' else -1):
                    raise OSError(str(target))
            return targets

        # ---------- misc
        def set_language(self, code):
            self.settings.setValue('language', code)
            W.QMessageBox.information(self, APP_TITLE, tr('A nyelv a program következő indításakor változik meg.', detect_language(code, use_override=False)))

        def about(self):
            box = W.QMessageBox(self); box.setWindowTitle(tr('Névjegy'))
            box.setTextFormat(C.Qt.PlainText)
            box.setText(APP_TITLE + '\n\n' + tr('Dokumentumok szkennelése hálózati és USB-s szkennerekkel.') + '\n\n' + tr('Fejlesztők') + ':\nVaizer Ákos\nFerenczi Gábor')
            box.exec()

        def closeEvent(self, event):
            if self.busy():
                W.QMessageBox.information(self, APP_TITLE, tr('Várd meg a szkennelés végét, vagy szakítsd meg.')); event.ignore(); return
            if self.dirty and W.QMessageBox.question(self, APP_TITLE, tr('Kilépsz? A nem mentett oldalak elvesznek.'), W.QMessageBox.Yes | W.QMessageBox.No, W.QMessageBox.No) != W.QMessageBox.Yes:
                event.ignore(); return
            self.settings.setValue('size', self.size()); event.accept()

    def main():
        global LANG
        C.QCoreApplication.setAttribute(C.Qt.AA_EnableHighDpiScaling, True)
        app = W.QApplication(sys.argv); app.setApplicationName('PantherScan'); app.setDesktopFileName('pantherscan')
        LANG = detect_language(C.QSettings('PantherScan', 'PantherScan').value('language', '') or None)
        apply_theme(app)
        app._button_texts = StandardButtonTexts(app); app.installEventFilter(app._button_texts)
        host = None
        if '--host' in sys.argv[1:-1]:
            value = sys.argv[sys.argv.index('--host') + 1]
            host = value if HOST_RE.fullmatch(value) else None
        win = PantherScan(host); win.show()
        sys.exit(app.exec())

    if __name__ == '__main__':
        if '--version' in sys.argv: print(APP_TITLE); sys.exit(0)
        main()
