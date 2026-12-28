# PantherPrint – troubleshooting (Hibaelhárítás)
# Separate module: pantherprint.py only adds a button that calls open_troubleshooter().
# Reads printer, queue, network and firewall state, explains what is wrong in plain words,
# and offers fixes. Every fix is a separate action that the user approves; actions that need
# administrator rights go through pkexec (the system's own password prompt). Nothing is changed
# without approval, and firewall rules are never changed, only suggested.
# License: GPL-3.0-only
import os, re, shutil, socket, subprocess, time, json
from urllib.parse import urlsplit, unquote, parse_qs

QUEUE_RE = re.compile(r'(?!-)[^\s/#\\\'\"\x00-\x1f\x7f]{1,127}')   # what CUPS allows, never starting with '-'
HOST_RE = re.compile(r'[A-Za-z0-9][A-Za-z0-9.-]{0,252}')

# Hungarian text -> (en, de, fr)
T = {
    "Szimulált javítás. A rendszerbeállítások nem változnak.": ("Simulated fix. System settings will not change.", "Simulierte Korrektur. Systemeinstellungen bleiben unverändert.", "Correction simulée. Les paramètres système restent inchangés."),
    "A szimulált javítás sikerült.": ("Simulated fix succeeded.", "Simulierte Korrektur erfolgreich.", "Correction simulée réussie."),
    'Hibaelhárítás': ('Troubleshooting', 'Fehlerbehebung', 'Dépannage'),
    'Ellenőrzés folyamatban…': ('Checking…', 'Prüfung läuft…', 'Vérification en cours…'),
    'Újraellenőrzés': ('Check again', 'Erneut prüfen', 'Vérifier à nouveau'),
    'Javítás': ('Fix', 'Beheben', 'Corriger'),
    'Bezárás': ('Close', 'Schließen', 'Fermer'),
    'Jelentés másolása': ('Copy report', 'Bericht kopieren', 'Copier le rapport'),
    'Nem találtam hibát. A nyomtató és a nyomtatási sor rendben van.': ('No problem found. The printer and the print queue are fine.', 'Kein Problem gefunden. Drucker und Druckwarteschlange sind in Ordnung.', 'Aucun problème trouvé. L’imprimante et la file d’impression sont en ordre.'),
    'Hiba': ('Error', 'Fehler', 'Erreur'), 'Figyelmeztetés': ('Warning', 'Warnung', 'Avertissement'), 'Tájékoztatás': ('Information', 'Information', 'Information'),
    'Biztosan elvégzed ezt a javítást?': ('Apply this fix?', 'Diese Korrektur ausführen?', 'Appliquer cette correction ?'),
    'A művelethez rendszergazdai jogosultság kell; a rendszer jelszót kérhet.': ('This needs administrator rights; the system may ask for a password.', 'Dafür sind Administratorrechte nötig; das System fragt eventuell nach einem Passwort.', 'Cette action nécessite des droits d’administrateur ; le système peut demander un mot de passe.'),
    'A javítás elkészült.': ('The fix was applied.', 'Die Korrektur wurde ausgeführt.', 'La correction a été appliquée.'),
    'A javítás nem sikerült: ': ('The fix failed: ', 'Die Korrektur ist fehlgeschlagen: ', 'La correction a échoué : '),
    'A jogosultság megszerzése megszakadt.': ('Authorization was cancelled.', 'Die Autorisierung wurde abgebrochen.', 'L’autorisation a été annulée.'),
    'Megoldás: ': ('Solution: ', 'Lösung: ', 'Solution : '),
    # findings
    'A nyomtatási szolgáltatás (CUPS) nem fut': ('The print service (CUPS) is not running', 'Der Druckdienst (CUPS) läuft nicht', 'Le service d’impression (CUPS) ne fonctionne pas'),
    'Amíg a CUPS nem fut, semmilyen nyomtatás nem működik.': ('While CUPS is not running, no printing works.', 'Solange CUPS nicht läuft, funktioniert kein Druck.', 'Tant que CUPS ne fonctionne pas, aucune impression n’est possible.'),
    'A CUPS újraindítása': ('Restart CUPS', 'CUPS neu starten', 'Redémarrer CUPS'),
    'A nyomtatási sor le van állítva': ('The print queue is stopped', 'Die Druckwarteschlange ist angehalten', 'La file d’impression est arrêtée'),
    'A sor nem küld feladatot a nyomtatónak. Ez gyakran egy korábbi hiba után történik.': ('The queue does not send jobs to the printer. This often happens after an earlier error.', 'Die Warteschlange sendet keine Aufträge an den Drucker. Das passiert oft nach einem früheren Fehler.', 'La file n’envoie aucune tâche à l’imprimante. Cela arrive souvent après une erreur précédente.'),
    'A nyomtatási sor újraindítása': ('Restart the print queue', 'Druckwarteschlange neu starten', 'Redémarrer la file d’impression'),
    'A nyomtatási sor nem fogad új feladatot': ('The print queue does not accept new jobs', 'Die Druckwarteschlange nimmt keine Aufträge an', 'La file d’impression n’accepte pas de nouvelles tâches'),
    'Az új nyomtatási kéréseket a rendszer elutasítja.': ('New print requests are rejected.', 'Neue Druckanfragen werden abgelehnt.', 'Les nouvelles demandes d’impression sont refusées.'),
    'Feladatok fogadásának engedélyezése': ('Allow new jobs', 'Neue Aufträge zulassen', 'Autoriser les nouvelles tâches'),
    'Elakadt nyomtatási feladat': ('Stuck print job', 'Hängender Druckauftrag', 'Tâche d’impression bloquée'),
    'Egy feladat régóta vár vagy dolgozik a sorban, és feltartja a többit:': ('A job has been waiting or processing for a long time and blocks the others:', 'Ein Auftrag wartet oder läuft seit langem und blockiert die anderen:', 'Une tâche attend ou est en cours depuis longtemps et bloque les autres :'),
    'A sor kiürítése (minden feladat törlése)': ('Clear the queue (cancel all jobs)', 'Warteschlange leeren (alle Aufträge löschen)', 'Vider la file (annuler toutes les tâches)'),
    'Szüneteltetett feladat': ('Held job', 'Angehaltener Auftrag', 'Tâche suspendue'),
    'Egy feladat szüneteltetve van, ezért nem nyomtatódik ki.': ('A job is on hold, so it is not printed.', 'Ein Auftrag ist angehalten und wird daher nicht gedruckt.', 'Une tâche est suspendue, elle n’est donc pas imprimée.'),
    'Szüneteltetett feladatok folytatása': ('Release held jobs', 'Angehaltene Aufträge freigeben', 'Libérer les tâches suspendues'),
    'A nyomtató nem érhető el a hálózaton': ('The printer cannot be reached on the network', 'Der Drucker ist im Netzwerk nicht erreichbar', 'L’imprimante est injoignable sur le réseau'),
    'A gép nem kap választ a nyomtatótól. Ilyenkor a program csak a CUPS korábban tárolt adatait tudja mutatni.': ('The computer gets no answer from the printer. In this case only data stored earlier by CUPS can be shown.', 'Der Computer erhält keine Antwort vom Drucker. Dann können nur früher von CUPS gespeicherte Daten angezeigt werden.', 'L’ordinateur ne reçoit aucune réponse de l’imprimante. Seules les données enregistrées auparavant par CUPS peuvent être affichées.'),
    'Ellenőrizd, hogy a nyomtató be van-e kapcsolva, és a kijelzőjén vagy a Wi-Fi-jelzőjén látszik-e a hálózati kapcsolat. Ha nem, kapcsold ki és be a nyomtatót, majd nyomd meg a Nyomtatók újrakeresése gombot.': ('Check that the printer is switched on and its display or Wi-Fi light shows a network connection. If not, switch the printer off and on, then click Search printers again.', 'Prüfen Sie, ob der Drucker eingeschaltet ist und Display oder WLAN-Anzeige eine Netzwerkverbindung zeigen. Falls nicht, Drucker aus- und einschalten und dann „Drucker erneut suchen“ klicken.', 'Vérifiez que l’imprimante est allumée et que son écran ou son voyant Wi-Fi indique une connexion réseau. Sinon, éteignez-la et rallumez-la, puis cliquez sur Rechercher à nouveau les imprimantes.'),
    'A nyomtató új hálózati címet kapott': ('The printer has a new network address', 'Der Drucker hat eine neue Netzwerkadresse', 'L’imprimante a une nouvelle adresse réseau'),
    'A nyomtatási sor a régi címre küldi a feladatokat:': ('The print queue still sends jobs to the old address:', 'Die Druckwarteschlange sendet Aufträge noch an die alte Adresse:', 'La file d’impression envoie encore les tâches à l’ancienne adresse :'),
    'A nyomtatási sor átállítása az új címre': ('Point the print queue to the new address', 'Druckwarteschlange auf die neue Adresse umstellen', 'Diriger la file d’impression vers la nouvelle adresse'),
    'A nyomtató USB-kábele nincs csatlakoztatva': ('The printer’s USB cable is not connected', 'Das USB-Kabel des Druckers ist nicht angeschlossen', 'Le câble USB de l’imprimante n’est pas branché'),
    'A gép nem látja a nyomtatót az USB-n. Ellenőrizd a kábelt, és hogy a nyomtató be van-e kapcsolva.': ('The computer does not see the printer on USB. Check the cable and that the printer is switched on.', 'Der Computer sieht den Drucker nicht über USB. Prüfen Sie das Kabel und ob der Drucker eingeschaltet ist.', 'L’ordinateur ne voit pas l’imprimante en USB. Vérifiez le câble et que l’imprimante est allumée.'),
    'A tűzfal blokkolhatja a nyomtatók keresését': ('The firewall may block printer discovery', 'Die Firewall kann die Druckersuche blockieren', 'Le pare-feu peut bloquer la recherche d’imprimantes'),
    'A tűzfal be van kapcsolva, és nem engedélyezi ezeket a szolgáltatásokat:': ('The firewall is on and does not allow these services:', 'Die Firewall ist aktiv und erlaubt diese Dienste nicht:', 'Le pare-feu est actif et n’autorise pas ces services :'),
    'Engedélyezd őket a tűzfal beállításaiban (a program ezt nem módosítja magától). Parancssorból:': ('Allow them in the firewall settings (the program never changes this by itself). From a terminal:', 'Erlauben Sie sie in den Firewall-Einstellungen (das Programm ändert das nie selbst). Im Terminal:', 'Autorisez-les dans les paramètres du pare-feu (le programme ne le modifie jamais lui-même). En terminal :'),
    'A nyomtatási sor nem létezik': ('The print queue does not exist', 'Die Druckwarteschlange existiert nicht', 'La file d’impression n’existe pas'),
    'Ehhez a nyomtatóhoz nincs beállított CUPS-sor, ezért nyomtatni sem lehet rá. Add hozzá a nyomtatót a Nyomtatóinformációk ablakban.': ('This printer has no CUPS queue, so it cannot print. Add the printer in the Printer information window.', 'Für diesen Drucker gibt es keine CUPS-Warteschlange, daher kann nicht gedruckt werden. Fügen Sie den Drucker im Fenster Druckerinformationen hinzu.', 'Cette imprimante n’a pas de file CUPS et ne peut donc pas imprimer. Ajoutez-la dans la fenêtre Informations imprimante.'),
    'A nyomtató jelzése': ('Message from the printer', 'Meldung des Druckers', 'Message de l’imprimante'),
    # printer-state-reasons
    'Kifogyott a papír': ('Out of paper', 'Kein Papier', 'Plus de papier'),
    'Tegyél papírt a tálcába, majd nyomd meg a nyomtatón a folytatás gombot, ha van.': ('Load paper into the tray, then press the resume button on the printer if it has one.', 'Legen Sie Papier ein und drücken Sie ggf. die Fortsetzen-Taste am Drucker.', 'Chargez du papier, puis appuyez sur le bouton de reprise de l’imprimante s’il existe.'),
    'Papírelakadás': ('Paper jam', 'Papierstau', 'Bourrage papier'),
    'Kapcsold ki a nyomtatót, óvatosan húzd ki az elakadt lapot (a nyomtató kézikönyve szerint), majd kapcsold be újra.': ('Switch off the printer, carefully pull out the jammed sheet (as the printer manual describes), then switch it on again.', 'Drucker ausschalten, das gestaute Blatt vorsichtig entfernen (laut Handbuch) und wieder einschalten.', 'Éteignez l’imprimante, retirez délicatement la feuille coincée (selon le manuel), puis rallumez-la.'),
    'Nyitva van egy fedél vagy ajtó': ('A cover or door is open', 'Eine Abdeckung oder Klappe ist offen', 'Un capot ou une porte est ouvert'),
    'Csukd be a nyomtató fedeleit és ajtajait.': ('Close the printer’s covers and doors.', 'Schließen Sie alle Abdeckungen und Klappen.', 'Fermez les capots et portes de l’imprimante.'),
    'Kevés a tinta vagy a toner': ('Ink or toner is low', 'Tinte oder Toner fast leer', 'Encre ou toner bas'),
    'Hamarosan cserélni vagy tölteni kell. Addig a nyomtatás folytatható.': ('It will need replacing or refilling soon. Printing can continue until then.', 'Bald austauschen oder nachfüllen. Bis dahin kann weiter gedruckt werden.', 'Il faudra bientôt remplacer ou remplir. L’impression peut continuer d’ici là.'),
    'Kifogyott a tinta vagy a toner': ('Ink or toner is empty', 'Tinte oder Toner leer', 'Encre ou toner vide'),
    'Cseréld vagy töltsd fel a kifogyott patront, tartályt vagy tonert.': ('Replace or refill the empty cartridge, tank or toner.', 'Leere Patrone, Tank oder Toner ersetzen oder nachfüllen.', 'Remplacez ou remplissez la cartouche, le réservoir ou le toner vide.'),
    'Megtelt a hulladékgyűjtő': ('The waste container is full', 'Der Resttonerbehälter ist voll', 'Le réservoir de déchets est plein'),
    'Cseréld vagy ürítsd a hulladéktartályt a nyomtató kézikönyve szerint.': ('Replace or empty the waste container as the printer manual describes.', 'Resttonerbehälter laut Handbuch ersetzen oder leeren.', 'Remplacez ou videz le réservoir de déchets selon le manuel.'),
    'Hiányzik egy papírtálca': ('A paper tray is missing', 'Ein Papierfach fehlt', 'Un bac papier est absent'),
    'Tedd vissza a papírtálcát a helyére.': ('Put the paper tray back in place.', 'Setzen Sie das Papierfach wieder ein.', 'Remettez le bac papier en place.'),
    'A nyomtató offline': ('The printer is offline', 'Der Drucker ist offline', 'L’imprimante est hors ligne'),
    'Kapcsold be a nyomtatót, vagy ellenőrizd a kapcsolatot (kábel vagy Wi-Fi).': ('Switch the printer on or check the connection (cable or Wi-Fi).', 'Schalten Sie den Drucker ein oder prüfen Sie die Verbindung (Kabel oder WLAN).', 'Allumez l’imprimante ou vérifiez la connexion (câble ou Wi-Fi).'),
    'A CUPS nem tud kapcsolódni a nyomtatóhoz': ('CUPS cannot connect to the printer', 'CUPS kann keine Verbindung zum Drucker herstellen', 'CUPS ne peut pas se connecter à l’imprimante'),
    'Ellenőrizd, hogy a nyomtató be van-e kapcsolva és elérhető-e.': ('Check that the printer is switched on and reachable.', 'Prüfen Sie, ob der Drucker eingeschaltet und erreichbar ist.', 'Vérifiez que l’imprimante est allumée et accessible.'),
    'Karbantartás vagy szerviz szükséges': ('Maintenance or service needed', 'Wartung oder Service erforderlich', 'Entretien ou maintenance nécessaire'),
    'Nézd meg a nyomtató kijelzőjét vagy a kézikönyvét.': ('Check the printer’s display or manual.', 'Sehen Sie auf dem Druckerdisplay oder im Handbuch nach.', 'Consultez l’écran ou le manuel de l’imprimante.'),
    'Megtelt a nyomtatási tárhely a gépen': ('The print spool on the computer is full', 'Der Druckspeicher auf dem Computer ist voll', 'L’espace d’impression de l’ordinateur est plein'),
    'Szabadíts fel lemezterületet, vagy töröld a régi nyomtatási feladatokat.': ('Free some disk space or cancel old print jobs.', 'Geben Sie Speicherplatz frei oder löschen Sie alte Druckaufträge.', 'Libérez de l’espace disque ou annulez d’anciennes tâches.'),
    'A nyomtató szüneteltetve van': ('The printer is paused', 'Der Drucker ist angehalten', 'L’imprimante est en pause'),
    'A nyomtatón a folytatás gombbal indítható újra.': ('It can be resumed with the resume button on the printer.', 'Mit der Fortsetzen-Taste am Drucker wieder starten.', 'Reprenez avec le bouton de reprise de l’imprimante.'),
    'Nyomd meg a Nyomtatók újrakeresése gombot.': ('Click Search printers again.', 'Klicken Sie auf „Drucker erneut suchen“.', 'Cliquez sur Rechercher à nouveau les imprimantes.'),
    'Ajánlott illesztő: ': ('Recommended driver: ', 'Empfohlener Treiber: ', 'Pilote recommandé : '),
    'Hiányzó csomag: ': ('Missing package: ', 'Fehlendes Paket: ', 'Paquet manquant : '),
    'A hiányzó csomagok telepítése': ('Install the missing packages', 'Fehlende Pakete installieren', 'Installer les paquets manquants'),
    'Tudásbázis': ('Knowledge base', 'Wissensdatenbank', 'Base de connaissances'),
    'tesztelt': ('tested', 'getestet', 'testé'),
    'felhasználói jelzés': ('user report', 'Benutzermeldung', 'signalement utilisateur'),
    'várhatóan működik': ('expected to work', 'sollte funktionieren', 'devrait fonctionner'),
    '{n} perce': ('for {n} minutes', 'seit {n} Minuten', 'depuis {n} minutes'),
}

T.update({'Szimuláció': ('Simulation','Simulation','Simulation'), 'Nincs kiválasztott nyomtató': ('No printer selected','Kein Drucker ausgewählt','Aucune imprimante sélectionnée'), 'A CUPS elérhető. A hálózati IPP-hirdetések száma: ': ('CUPS is available. Network IPP announcements: ','CUPS ist verfügbar. IPP-Netzwerkankündigungen: ','CUPS est disponible. Annonces IPP réseau : ')})

def _legacy_make_tr(lang):
    idx = {'en': 0, 'de': 1, 'fr': 2}.get(lang)
    def tr(text):
        if idx is None: return text
        row = T.get(text)
        return row[idx] if row else text
    return tr

def _qt_catalog(text, lang, fallback):
    if lang not in ('en', 'de', 'fr'):
        return fallback
    if lang not in _qt_catalog_cache:
        try:
            from PySide6.QtCore import QTranslator
            from pathlib import Path
            translator = QTranslator()
            path = Path(__file__).resolve().parent / 'i18n' / ('pp_troubleshoot' + '_' + lang + '.qm')
            _qt_catalog_cache[lang] = translator if translator.load(str(path)) else None
        except (ImportError, OSError, RuntimeError):
            _qt_catalog_cache[lang] = None
    translator = _qt_catalog_cache[lang]
    return (translator.translate('pp_troubleshoot', text) or fallback) if translator is not None else fallback

_qt_catalog_cache = {}

def make_tr(lang):
    legacy = _legacy_make_tr(lang)
    return lambda text: _qt_catalog(text, lang, legacy(text))

# printer-state-reasons keyword (without -error/-warning/-report) -> (title, solution)
REASONS = {
    'media-empty': ('Kifogyott a papír', 'Tegyél papírt a tálcába, majd nyomd meg a nyomtatón a folytatás gombot, ha van.'),
    'media-needed': ('Kifogyott a papír', 'Tegyél papírt a tálcába, majd nyomd meg a nyomtatón a folytatás gombot, ha van.'),
    'media-jam': ('Papírelakadás', 'Kapcsold ki a nyomtatót, óvatosan húzd ki az elakadt lapot (a nyomtató kézikönyve szerint), majd kapcsold be újra.'),
    'door-open': ('Nyitva van egy fedél vagy ajtó', 'Csukd be a nyomtató fedeleit és ajtajait.'),
    'cover-open': ('Nyitva van egy fedél vagy ajtó', 'Csukd be a nyomtató fedeleit és ajtajait.'),
    'interlock-open': ('Nyitva van egy fedél vagy ajtó', 'Csukd be a nyomtató fedeleit és ajtajait.'),
    'toner-low': ('Kevés a tinta vagy a toner', 'Hamarosan cserélni vagy tölteni kell. Addig a nyomtatás folytatható.'),
    'marker-supply-low': ('Kevés a tinta vagy a toner', 'Hamarosan cserélni vagy tölteni kell. Addig a nyomtatás folytatható.'),
    'toner-empty': ('Kifogyott a tinta vagy a toner', 'Cseréld vagy töltsd fel a kifogyott patront, tartályt vagy tonert.'),
    'marker-supply-empty': ('Kifogyott a tinta vagy a toner', 'Cseréld vagy töltsd fel a kifogyott patront, tartályt vagy tonert.'),
    'marker-waste-full': ('Megtelt a hulladékgyűjtő', 'Cseréld vagy ürítsd a hulladéktartályt a nyomtató kézikönyve szerint.'),
    'marker-waste-almost-full': ('Megtelt a hulladékgyűjtő', 'Cseréld vagy ürítsd a hulladéktartályt a nyomtató kézikönyve szerint.'),
    'input-tray-missing': ('Hiányzik egy papírtálca', 'Tedd vissza a papírtálcát a helyére.'),
    'offline': ('A nyomtató offline', 'Kapcsold be a nyomtatót, vagy ellenőrizd a kapcsolatot (kábel vagy Wi-Fi).'),
    'shutdown': ('A nyomtató offline', 'Kapcsold be a nyomtatót, vagy ellenőrizd a kapcsolatot (kábel vagy Wi-Fi).'),
    'connecting-to-device': ('A CUPS nem tud kapcsolódni a nyomtatóhoz', 'Ellenőrizd, hogy a nyomtató be van-e kapcsolva és elérhető-e.'),
    'timed-out': ('A CUPS nem tud kapcsolódni a nyomtatóhoz', 'Ellenőrizd, hogy a nyomtató be van-e kapcsolva és elérhető-e.'),
    'service-needed': ('Karbantartás vagy szerviz szükséges', 'Nézd meg a nyomtató kijelzőjét vagy a kézikönyvét.'),
    'spool-area-full': ('Megtelt a nyomtatási tárhely a gépen', 'Szabadíts fel lemezterületet, vagy töröld a régi nyomtatási feladatokat.'),
    'paused': ('A nyomtató szüneteltetve van', 'A nyomtatón a folytatás gombbal indítható újra.'),
}

# ---------------------------------------------------------------- facts

def _run(args, timeout=8):
    try:
        r = subprocess.run(args, capture_output=True, text=True, errors='replace', timeout=timeout, env=dict(os.environ, LC_ALL='C'))
        return r.returncode, r.stdout, r.stderr
    except subprocess.TimeoutExpired as e:
        out = e.stdout or ''
        return -2, out.decode('utf-8', 'replace') if isinstance(out, bytes) else out, ''
    except OSError:
        return -1, '', ''

def printer_host(meta):
    """Host the printer itself should answer on, or None (USB, virtual, unresolved)."""
    if meta.get('ip'): return meta['ip']
    hp = meta.get('hp') or ''
    if hp.startswith('hp:/net/'):
        q = parse_qs(urlsplit(hp).query)
        if q.get('ip'): return q['ip'][0]
    uri = meta.get('cups') or ''
    try: u = urlsplit(uri)
    except ValueError: return None
    if u.scheme in ('ipp', 'ipps', 'socket', 'lpd', 'http', 'https') and u.hostname and not u.path.startswith(('/printers/', '/classes/')):
        if u.hostname not in ('localhost', '127.0.0.1', '::1'): return u.hostname
    return None

def is_network(meta):
    uri = (meta.get('cups') or '').lower(); hp = (meta.get('hp') or '').lower()
    return hp.startswith('hp:/net/') or uri.startswith(('ipp:', 'ipps:', 'socket:', 'lpd:', 'dnssd:', 'http:', 'https:', 'implicitclass:')) and 'localhost' not in uri

def is_usb(meta):
    uri = (meta.get('cups') or '').lower(); hp = (meta.get('hp') or '').lower()
    return uri.startswith(('usb:', 'hp:/usb/', 'canon-usb:', 'cnijusb:')) or hp.startswith('hp:/usb/')

def reachable(host, ports=(631, 80, 443), timeout=1.5):
    if not host or not HOST_RE.fullmatch(host): return False
    for port in ports:
        try:
            with socket.create_connection((host, port), timeout=timeout): return True
        except OSError: pass
    return False


def printer_ports(meta):
    """A CUPS-URI alapján a ténylegesen használt protokollt teszteljük először."""
    uri = (meta.get('cups') or '').lower()
    if uri.startswith('socket:') or '._pdl-datastream._tcp' in uri:
        return (9100, 631, 80, 443)
    if uri.startswith('lpd:') or '._printer._tcp' in uri:
        return (515, 631, 80, 443)
    return (631, 80, 443)

def mdns_services(timeout=8):
    """Printers announced over IPP, IPPS, RAW (9100) or LPD: [(name, IPv4)]."""
    if not shutil.which('avahi-browse'): return []
    # Egyetlen Avahi-keresés, több protokoll: a csak RAW-t hirdető nyomtatókat
    # az eredeti _ipp._tcp lekérdezés nem találta meg.
    code, out, _ = _run(['avahi-browse', '-arpt'], timeout)
    if code not in (0, -2): return []
    types = {'_ipp._tcp', '_ipps._tcp', '_pdl-datastream._tcp', '_printer._tcp'}
    found = []
    seen = set()
    for line in out.splitlines():
        f = line.split(';')
        if (len(f) < 9 or f[0] != '=' or f[2] != 'IPv4' or
                f[1] == 'lo' or f[4] not in types):
            continue
        name = re.sub(r'\\(\d{3})', lambda m: chr(int(m.group(1))), f[3])
        key = (name, f[7])
        if key not in seen:
            seen.add(key)
            found.append(key)
    return found

def dnssd_name(uri):
    m = re.match(r'dnssd://([^/?]+)', uri or '')
    if not m: return None
    m2 = re.match(r'(.*?)\._(?:ipps?|pdl-datastream|printer)\._tcp', unquote(m.group(1)))
    return m2.group(1) if m2 else None

def firewall_blocks():
    """Services a running firewalld does not allow, or [] when unknown or fine."""
    if not shutil.which('firewall-cmd'): return []
    code, out, _ = _run(['firewall-cmd', '--state'], 6)
    if out.strip() != 'running': return []
    code, out, _ = _run(['firewall-cmd', '--list-services'], 6)
    if code != 0: return []
    allowed = set(out.split())
    return [s for s in ('mdns', 'ipp-client') if s not in allowed]

def collect(meta, usb_check=None, cups_module=None):
    """Gather everything needed for the analysis. Read-only."""
    facts = {'meta': {k: meta.get(k) for k in ('name', 'queue', 'cups', 'hp', 'ip', 'brand')}, 'time': time.time()}
    code, out, err = _run(['lpstat', '-r'], 6)
    # „lpstat -r” akkor is 0-val lép ki, ha a CUPS nem fut: a kiírt szöveg dönt.
    facts['cups_running'] = 'scheduler is running' in out
    queue = meta.get('queue') or ''
    facts['queue'] = queue if QUEUE_RE.fullmatch(queue) else ''
    facts['jobs'] = []
    if facts['cups_running'] and facts['queue']:
        try:
            cups = cups_module
            if cups is None:
                import cups
            conn = cups.Connection()
            attrs = conn.getPrinterAttributes(facts['queue'], requested_attributes=['printer-state', 'printer-state-reasons', 'printer-is-accepting-jobs', 'printer-state-message', 'device-uri'])
            facts['state'] = attrs.get('printer-state')
            reasons = attrs.get('printer-state-reasons') or []
            facts['reasons'] = [reasons] if isinstance(reasons, str) else list(reasons)
            facts['accepting'] = attrs.get('printer-is-accepting-jobs', True)
            facts['state_message'] = attrs.get('printer-state-message', '') or ''
            facts['device_uri'] = attrs.get('device-uri', meta.get('cups', '')) or ''
            jobs = conn.getJobs(which_jobs='not-completed', my_jobs=False, requested_attributes=['job-id', 'job-name', 'job-state', 'job-printer-uri', 'time-at-creation', 'time-at-processing', 'job-originating-user-name'])
            for jid, j in jobs.items():
                if unquote(urlsplit(j.get('job-printer-uri', '')).path).rsplit('/', 1)[-1] != facts['queue']: continue
                facts['jobs'].append({'id': jid, 'name': j.get('job-name', ''), 'state': j.get('job-state'), 'created': j.get('time-at-creation'), 'processing': j.get('time-at-processing'), 'user': j.get('job-originating-user-name', '')})
            facts['queue_exists'] = True
        except Exception as e:
            facts['queue_error'] = str(e)
            facts['queue_exists'] = not re.search(r'not.found|nem található', str(e), re.I)
    facts['network'] = is_network(meta); facts['usb'] = is_usb(meta)
    if facts['network']:
        host = printer_host(meta)
        services = mdns_services()
        facts['mdns'] = services
        name = dnssd_name(meta.get('cups', ''))
        ips = [ip for n, ip in services if name and n == name]
        facts['mdns_ip'] = ips[0] if ips else None
        # A dnssd:// CUPS-URI-ból nincs közvetlen hostname. Ilyenkor az Avahi
        # feloldása az ELSŐ ismert cím, nem pedig egy téves 'új IP-cím'.
        if not host and facts['mdns_ip']:
            host = facts['mdns_ip']
        facts['host'] = host
        ports = printer_ports(meta)
        facts['reachable'] = reachable(host, ports=ports) if host else False
        # Csak valóban korábban ismert, de már nem elérhető címnél jelzünk
        # címváltozást, akkor is kizárólag sikeres új elérés után.
        if not facts['reachable'] and facts['mdns_ip'] and facts['mdns_ip'] != host:
            facts['reachable_new'] = reachable(facts['mdns_ip'], ports=ports)
    if facts['usb'] and usb_check:
        try: facts['usb_present'] = usb_check(meta)
        except Exception: facts['usb_present'] = None
    facts['general'] = not bool(meta)
    if facts['general']:
        facts['mdns'] = mdns_services()
    facts['firewall_blocks'] = firewall_blocks() if facts['network'] or facts['general'] else []
    return facts

# ---------------------------------------------------------------- analysis

def analyze(facts, tr=lambda s: s, now=None):
    """Turn facts into findings: dicts with severity, title, text and an optional action."""
    now = now or facts.get('time') or time.time()
    out = []
    def add(sev, title, text, action=None):
        out.append({'severity': sev, 'title': tr(title), 'text': text, 'action': action})
    if not facts.get('cups_running'):
        add('error', 'A nyomtatási szolgáltatás (CUPS) nem fut', tr('Amíg a CUPS nem fut, semmilyen nyomtatás nem működik.'),
            {'id': 'restart-cups', 'label': tr('A CUPS újraindítása'), 'admin': True})
        return out   # nothing else can be judged without CUPS
    if facts.get('general'):
        add('info', 'Nincs kiválasztott nyomtató', tr('A CUPS elérhető. A hálózati IPP-hirdetések száma: ') + str(len(facts.get('mdns', []))))
        if facts.get('firewall_blocks'):
            add('warning', 'A tűzfal blokkolhatja a nyomtatók keresését', ', '.join(facts['firewall_blocks']))
        return out
    queue = facts.get('queue')
    if not queue or facts.get('queue_exists') is False:
        add('warning', 'A nyomtatási sor nem létezik', tr('Ehhez a nyomtatóhoz nincs beállított CUPS-sor, ezért nyomtatni sem lehet rá. Add hozzá a nyomtatót a Nyomtatóinformációk ablakban.'))
    # Connection
    if facts.get('network'):
        if facts.get('reachable_new'):
            uri = facts.get('device_uri') or ''
            if facts.get('host') and facts['host'] in uri:
                add('error', 'A nyomtató új hálózati címet kapott', tr('A nyomtatási sor a régi címre küldi a feladatokat:') + ' ' + str(facts.get('host')) + ' → ' + str(facts.get('mdns_ip')),
                    {'id': 'update-uri', 'label': tr('A nyomtatási sor átállítása az új címre'), 'admin': True, 'queue': queue, 'old': facts.get('host'), 'new': facts.get('mdns_ip'), 'uri': uri})
            else:
                add('warning', 'A nyomtató új hálózati címet kapott', (str(facts['host']) + ' → ' if facts.get('host') else '') + str(facts.get('mdns_ip')) + '\n' + tr('Megoldás: ') + tr('Nyomd meg a Nyomtatók újrakeresése gombot.'))
        elif not facts.get('reachable'):
            add('error', 'A nyomtató nem érhető el a hálózaton', tr('A gép nem kap választ a nyomtatótól. Ilyenkor a program csak a CUPS korábban tárolt adatait tudja mutatni.') + '\n' + tr('Megoldás: ') + tr('Ellenőrizd, hogy a nyomtató be van-e kapcsolva, és a kijelzőjén vagy a Wi-Fi-jelzőjén látszik-e a hálózati kapcsolat. Ha nem, kapcsold ki és be a nyomtatót, majd nyomd meg a Nyomtatók újrakeresése gombot.'))
    if facts.get('usb') and facts.get('usb_present') is False:
        add('error', 'A nyomtató USB-kábele nincs csatlakoztatva', tr('A gép nem látja a nyomtatót az USB-n. Ellenőrizd a kábelt, és hogy a nyomtató be van-e kapcsolva.'))
    # Queue state
    if queue and facts.get('queue_exists'):
        if facts.get('state') == 5:
            msg = tr('A sor nem küld feladatot a nyomtatónak. Ez gyakran egy korábbi hiba után történik.')
            if facts.get('state_message'): msg += '\n„' + facts['state_message'][:200] + '”'
            add('error', 'A nyomtatási sor le van állítva', msg, {'id': 'enable-queue', 'label': tr('A nyomtatási sor újraindítása'), 'admin': True, 'queue': queue})
        if facts.get('accepting') is False:
            add('error', 'A nyomtatási sor nem fogad új feladatot', tr('Az új nyomtatási kéréseket a rendszer elutasítja.'), {'id': 'accept-queue', 'label': tr('Feladatok fogadásának engedélyezése'), 'admin': True, 'queue': queue})
        jobs = facts.get('jobs') or []
        held = [j for j in jobs if j.get('state') == 4]
        if held:
            add('warning', 'Szüneteltetett feladat', tr('Egy feladat szüneteltetve van, ezért nem nyomtatódik ki.') + '\n' + ', '.join(str(j.get('name') or j['id']) for j in held[:5]),
                {'id': 'release-held', 'label': tr('Szüneteltetett feladatok folytatása'), 'admin': False, 'queue': queue, 'jobs': [j['id'] for j in held]})
        stuck = []
        for j in jobs:
            since = j.get('processing') if j.get('state') == 5 else j.get('created') if j.get('state') == 3 else None
            if since and now - since > (15 * 60 if j.get('state') == 5 else 30 * 60): stuck.append((j, int((now - since) // 60)))
        if stuck and facts.get('state') != 5:
            j, minutes = stuck[0]
            add('warning', 'Elakadt nyomtatási feladat', tr('Egy feladat régóta vár vagy dolgozik a sorban, és feltartja a többit:') + '\n' + str(j.get('name') or j['id']) + ' – ' + tr('{n} perce').replace('{n}', str(minutes)),
                {'id': 'cancel-all', 'label': tr('A sor kiürítése (minden feladat törlése)'), 'admin': True, 'queue': queue})
    # Messages from the printer
    seen = set()
    for reason in facts.get('reasons') or []:
        base = re.sub(r'-(error|warning|report)$', '', str(reason))
        if base in ('none', '') or base in seen: continue
        seen.add(base)
        sev = 'error' if str(reason).endswith('-error') else 'info' if str(reason).endswith('-report') else 'warning'
        if base in REASONS:
            title, solution = REASONS[base]
            if base in ('offline', 'connecting-to-device', 'timed-out') and any(f['title'] in (tr('A nyomtató nem érhető el a hálózaton'), tr('A nyomtató új hálózati címet kapott'), tr('A nyomtató USB-kábele nincs csatlakoztatva')) for f in out):
                continue   # already explained more precisely
            add(sev, title, tr('Megoldás: ') + tr(solution))
        elif not base.startswith(('cups-', 'com.apple.', 'hold-new-jobs')):   # CUPS-internal notes, not printer problems
            add('info', 'A nyomtató jelzése', str(reason))
    # Firewall
    blocked = facts.get('firewall_blocks') or []
    if blocked and facts.get('network') and not facts.get('reachable'):
        add('warning', 'A tűzfal blokkolhatja a nyomtatók keresését', tr('A tűzfal be van kapcsolva, és nem engedélyezi ezeket a szolgáltatásokat:') + ' ' + ', '.join(blocked) + '\n' + tr('Engedélyezd őket a tűzfal beállításaiban (a program ezt nem módosítja magától). Parancssorból:') + '\n' +
            '\n'.join('sudo firewall-cmd --permanent --add-service=' + s for s in blocked) + '\nsudo firewall-cmd --reload')
    order = {'error': 0, 'warning': 1, 'info': 2}
    out.sort(key=lambda f: order[f['severity']])
    return out

# ---------------------------------------------------------------- actions

def action_command(action):
    """The exact command a fix runs (shown to the user before approval)."""
    aid = action['id']; queue = action.get('queue', '')
    if aid not in ('restart-cups', 'install-packages') and not QUEUE_RE.fullmatch(queue or ''): raise ValueError('invalid queue')
    if aid == 'restart-cups':
        if shutil.which('systemctl'): return ['pkexec', 'systemctl', 'restart', 'cups']
        return ['pkexec', 'service', 'cups', 'restart']
    if aid == 'enable-queue': return ['pkexec', 'cupsenable', '--release', queue]
    if aid == 'accept-queue': return ['pkexec', 'cupsaccept', queue]
    if aid == 'cancel-all': return ['pkexec', 'cancel', '-a', queue]
    if aid == 'release-held':
        return ['cups:release'] + [str(int(j)) for j in action.get('jobs', [])]   # done in-process through pycups
    if aid == 'update-uri':
        old, new = action.get('old') or '', action.get('new') or ''
        if not re.fullmatch(r'\d{1,3}(\.\d{1,3}){3}', new): raise ValueError('invalid address')
        uri = action.get('uri') or ''
        return ['pkexec', 'lpadmin', '-p', queue, '-v', uri.replace(old, new, 1)] if uri and old and old in uri else None
    if aid == 'install-packages':
        pkgs = [p for p in action.get('packages', []) if re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.+-]{0,127}', str(p))]
        if not pkgs: raise ValueError('no packages')
        from pp_package_client import install_command
        return install_command(pkgs)
    raise ValueError('unknown action')

def knowledge_findings(meta, lang='hu', tr=lambda s: s, installed=None):
    """Advice from the PantherPrint driver database for this printer model."""
    try:
        import pp_drivers
    except ImportError:
        return []
    text = ' '.join(str(meta.get(k) or '') for k in ('name', 'model_hint', 'hp', 'cups'))
    out = []
    for e in pp_drivers.lookup(text.replace('_', ' ').replace('%20', ' '))[:1]:
        body = pp_drivers.note(e, lang)
        if e['print'].get('driver'): body += '\n' + tr('Ajánlott illesztő: ') + e['print']['driver']
        missing = pp_drivers.missing_packages(e, scanning=True, installed=installed)
        action = None
        if missing:
            body += '\n' + tr('Hiányzó csomag: ') + ', '.join(missing)
            action = {'id': 'install-packages', 'label': tr('A hiányzó csomagok telepítése'), 'admin': True, 'packages': missing}
        out.append({'severity': 'warning' if missing else 'info', 'title': tr('Tudásbázis') + ': ' + e['vendor'] + ' (' + tr({'tested': 'tesztelt', 'reported': 'felhasználói jelzés', 'expected': 'várhatóan működik'}[e['status']]) + ')',
                    'text': body, 'action': action})
    return out

def report_text(facts, findings, tr=lambda s: s):
    lines = ['PantherPrint – ' + tr('Hibaelhárítás'), time.strftime('%Y-%m-%d %H:%M:%S'), '']
    for f in findings:
        lines.append('[' + {'error': tr('Hiba'), 'warning': tr('Figyelmeztetés'), 'info': tr('Tájékoztatás')}[f['severity']] + '] ' + f['title'])
        lines.append('  ' + f['text'].replace('\n', '\n  '))
    if not findings: lines.append(tr('Nem találtam hibát. A nyomtató és a nyomtatási sor rendben van.'))
    safe = {k: v for k, v in facts.items() if k not in ('mdns',)}
    lines += ['', json.dumps(safe, ensure_ascii=False, indent=1, default=str)]
    return '\n'.join(lines)

# ---------------------------------------------------------------- dialog

def open_troubleshooter(parent, meta, lang='hu', usb_check=None, demo=False):
    from PySide6 import QtWidgets as W, QtCore as C, QtGui as G
    tr = make_tr(lang)

    simulated = {'cups_running': True, 'queue': 'DemoPrinter', 'queue_exists': True, 'state': 5, 'accepting': False, 'jobs': [], 'reasons': ['media-empty-warning'], 'demo': True}

    class Collector(C.QThread):
        done = C.Signal(object)
        def run(self):
            try: self.done.emit(dict(simulated) if demo else collect(meta, usb_check))
            except Exception as e: self.done.emit({'cups_running': True, 'error': str(e)})

    dlg = W.QDialog(parent); dlg.setWindowTitle('PantherPrint – ' + tr('Hibaelhárítás')); dlg.resize(720, 520)
    layout = W.QVBoxLayout(dlg)
    head = W.QLabel((tr('Szimuláció') + ' – ' if demo else '') + str(meta.get('name') or tr('Nincs kiválasztott nyomtató'))); head.setTextFormat(C.Qt.PlainText); f = head.font(); f.setBold(True); head.setFont(f)
    layout.addWidget(head)
    status = W.QLabel(tr('Ellenőrzés folyamatban…')); status.setTextFormat(C.Qt.PlainText); layout.addWidget(status)
    area = W.QScrollArea(); area.setWidgetResizable(True); inner = W.QWidget(); box = W.QVBoxLayout(inner); box.addStretch(1); area.setWidget(inner)
    layout.addWidget(area, 1)
    row = W.QHBoxLayout(); layout.addLayout(row)
    again = W.QPushButton(tr('Újraellenőrzés')); copy = W.QPushButton(tr('Jelentés másolása')); close = W.QPushButton(tr('Bezárás'))
    row.addWidget(again); row.addWidget(copy); row.addStretch(1); row.addWidget(close)
    state = {'facts': None, 'findings': [], 'worker': None, 'proc': None}
    colors = {'error': '#ff8a80', 'warning': '#ffd180', 'info': '#80d8ff'}
    icons = {'error': '✖', 'warning': '⚠', 'info': 'ℹ'}

    def clear():
        while box.count() > 1:
            item = box.takeAt(0)
            if item.widget(): item.widget().deleteLater()

    def render():
        clear()
        findings = state['findings']
        if not findings:
            ok = W.QLabel('✔ ' + tr('Nem találtam hibát. A nyomtató és a nyomtatási sor rendben van.')); ok.setWordWrap(True); ok.setTextFormat(C.Qt.PlainText)
            ok.setStyleSheet('color:#9cf29c; font-weight:bold; padding:8px;'); box.insertWidget(0, ok); return
        for i, fnd in enumerate(findings):
            frame = W.QFrame(); frame.setStyleSheet('QFrame { border:1px solid %s; border-radius:7px; }' % colors[fnd['severity']])
            fl = W.QVBoxLayout(frame)
            title = W.QLabel(icons[fnd['severity']] + '  ' + fnd['title']); title.setTextFormat(C.Qt.PlainText)
            title.setStyleSheet('border:none; color:%s; font-weight:bold;' % colors[fnd['severity']]); fl.addWidget(title)
            text = W.QLabel(fnd['text']); text.setTextFormat(C.Qt.PlainText); text.setWordWrap(True); text.setStyleSheet('border:none;')
            text.setTextInteractionFlags(C.Qt.TextSelectableByMouse); fl.addWidget(text)
            if fnd.get('action'):
                try: cmd = ['demo'] if demo else action_command(fnd['action'])
                except ValueError: cmd = None
                if cmd:
                    b = W.QPushButton(tr('Javítás') + ': ' + fnd['action']['label']); fl.addWidget(b)
                    b.clicked.connect(lambda checked=False, a=fnd['action'], c=cmd: apply(a, c))
            box.insertWidget(i, frame)

    def check():
        if state['worker'] is not None and state['worker'].isRunning(): return
        status.setText(tr('Ellenőrzés folyamatban…')); again.setEnabled(False); clear()
        w = Collector(dlg); state['worker'] = w
        w.done.connect(collected, C.Qt.QueuedConnection); w.start()

    def collected(facts):
        state['facts'] = facts; state['findings'] = analyze(facts, tr)
        if facts.get('cups_running') and meta and not demo: state['findings'] += knowledge_findings(meta, lang, tr)
        if facts.get('error'): state['findings'].insert(0, {'severity': 'info', 'title': tr('A nyomtató jelzése'), 'text': facts['error'], 'action': None})
        status.setText(''); again.setEnabled(True); render()

    def apply(action, cmd):
        if demo:
            if action['id'] not in ('enable-queue', 'accept-queue'): return
            if W.QMessageBox.question(dlg, tr('Hibaelhárítás'), tr('Szimulált javítás. A rendszerbeállítások nem változnak.') + '\n\n' + action['label'], W.QMessageBox.Yes | W.QMessageBox.No, W.QMessageBox.No) != W.QMessageBox.Yes: return
            if action['id'] == 'enable-queue': simulated['state'] = 3
            else: simulated['accepting'] = True
            W.QMessageBox.information(dlg, tr('Hibaelhárítás'), tr('A szimulált javítás sikerült.'))
            check(); return
        text = action['label']
        if action.get('admin'): text += '\n\n' + tr('A művelethez rendszergazdai jogosultság kell; a rendszer jelszót kérhet.')
        if W.QMessageBox.question(dlg, tr('Hibaelhárítás'), tr('Biztosan elvégzed ezt a javítást?') + '\n\n' + text, W.QMessageBox.Yes | W.QMessageBox.No, W.QMessageBox.No) != W.QMessageBox.Yes:
            return
        if cmd[0] == 'cups:release':
            try:
                import cups
                conn = cups.Connection()
                for jid in cmd[1:]: conn.setJobHoldUntil(int(jid), 'no-hold')
                W.QMessageBox.information(dlg, tr('Hibaelhárítás'), tr('A javítás elkészült.'))
            except Exception as e:
                W.QMessageBox.warning(dlg, tr('Hibaelhárítás'), tr('A javítás nem sikerült: ') + str(e)[:300])
            check(); return
        proc = C.QProcess(dlg); state['proc'] = proc
        def finished(code, status_):
            out = bytes(proc.readAllStandardError()).decode('utf-8', 'replace').strip()
            if code == 0: W.QMessageBox.information(dlg, tr('Hibaelhárítás'), tr('A javítás elkészült.'))
            elif code in (126, 127) and privileged: W.QMessageBox.warning(dlg, tr('Hibaelhárítás'), tr('A jogosultság megszerzése megszakadt.'))
            else: W.QMessageBox.warning(dlg, tr('Hibaelhárítás'), tr('A javítás nem sikerült: ') + (out[-300:] or str(code)))
            check()
        proc.finished.connect(finished)
        from pp_package_client import isolated_command
        privileged = cmd[0] == 'pkexec'
        cmd = isolated_command(cmd)
        proc.start(cmd[0], cmd[1:])

    again.clicked.connect(check); close.clicked.connect(dlg.accept)
    copy.clicked.connect(lambda: W.QApplication.clipboard().setText(report_text(state['facts'] or {}, state['findings'], tr)))
    check(); dlg.exec()
    w = state['worker']
    if w is not None and w.isRunning(): w.wait(15000)
