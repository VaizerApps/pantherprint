# PantherPrint – driver and device knowledge base (Illesztőprogram-adatbázis)
# A built-in list of tested printers (which packages, protocols, ink-level method, scanner path,
# known problems and fixes), optionally replaced by a newer list that is downloaded and accepted
# only with a valid signature from the PantherPrint release key (the same key as program updates).
# Used by the troubleshooter (advice and missing-package installation) and the printer info window.
# License: GPL-3.0-only
import os, re, json, time, base64, shutil, subprocess, tempfile
from pathlib import Path

FORMAT = 'pantherprint-driverdb'
MAX_DB = 2 * 1024 * 1024
PKG_RE = re.compile(r'[A-Za-z0-9][A-Za-z0-9_.+-]{0,127}')

# status: tested = confirmed by a tester; reported = a user report; expected = should work by standard
BUILTIN = {
    'format': FORMAT, 'version': 1, 'date': '2026-12-09',
    'entries': [
        {'id': 'hp-smart-tank-5xx', 'vendor': 'HP', 'match': r'smart.?tank\s*5[0-9]{2}', 'status': 'tested',
         'print': {'packages': ['hplip'], 'driver': 'hpcups / IPP Everywhere', 'protocols': ['ipp', 'escl']},
         'levels': 'cdm', 'scan': {'method': 'escl', 'packages': []},
         'notes': {'hu': 'A tintaszintet csak az új HP-felület (CDM) adja meg, a CUPS és az IPP „nem mérhető”-t jelez. Szkennelés eSCL-en, illesztő nélkül. Ha a nyomtató leesik a Wi-Fi-ről, a CUPS tárolt adatai jelennek meg.',
                   'en': 'Ink levels are only reported by HP’s newer interface (CDM); CUPS and IPP report “not measurable”. Scanning works over eSCL without a driver. If the printer drops off Wi-Fi, CUPS’s stored data is shown.'}},
        {'id': 'hp-laserjet-m402', 'vendor': 'HP', 'match': r'laserjet.*m40[0-9]', 'status': 'reported',
         'print': {'packages': ['hplip'], 'driver': 'hpcups', 'protocols': ['ipp', 'hp']}, 'levels': 'ledm',
         'notes': {'hu': 'A HPLIP a hálózaton SLP-vel keres, ezért magától nem mindig találja meg; a PantherPrint az mDNS-ből rendeli hozzá a HP-címet.',
                   'en': 'HPLIP searches the network with SLP and may not find it by itself; PantherPrint maps the HP address from mDNS.'}},
        {'id': 'hp-deskjet-41xx', 'vendor': 'HP', 'match': r'deskjet\s*41[0-9]{2}', 'status': 'reported',
         'print': {'packages': ['hplip'], 'driver': 'hpcups', 'protocols': ['hp', 'usb']}, 'levels': 'hplip',
         'notes': {'hu': 'Nyomtatás közbeni állapotlekérdezés „Device communication error” hibát okozhat; a PantherPrint a sor kiürüléséig vár a lekérdezéssel.',
                   'en': 'Status queries during printing can cause “Device communication error”; PantherPrint waits until the queue is empty.'}},
        {'id': 'kyocera-ecosys', 'vendor': 'Kyocera', 'match': r'kyocera|ecosys|taskalfa', 'status': 'reported',
         'print': {'packages': ['cups-filters'], 'driver': 'IPP Everywhere / Kyocera PPD', 'protocols': ['ipp', 'snmp']}, 'levels': 'ipp',
         'notes': {'hu': 'Ha a tesztoldal olvashatatlan karakterekkel jön ki, a sor valószínűleg rossz illesztővel (nyers módban) van beállítva: állítsd be IPP Everywhere vagy a Kyocera PPD-jével.',
                   'en': 'If the test page prints as garbage, the queue probably uses the wrong (raw) driver: set it up with IPP Everywhere or Kyocera’s PPD.'}},
        {'id': 'canon-pixma', 'vendor': 'Canon', 'match': r'canon.*(pixma|mg\s?[0-9]|ts\s?[0-9]|g\s?[0-9]{3,4})', 'status': 'reported',
         'print': {'packages': ['gutenprint-cups'], 'driver': 'Gutenprint / IPP Everywhere', 'protocols': ['usb', 'ipp', 'bjnp']}, 'levels': 'canon-usb',
         'scan': {'method': 'sane', 'backend': 'pixma', 'packages': ['sane-backends']},
         'notes': {'hu': 'USB-n a tintaszintet a PantherPrint saját Canon-lekérdezése olvassa (python3-libusb1 kell hozzá). Szkennelés a SANE „pixma” illesztőjével.',
                   'en': 'Over USB, ink levels are read by PantherPrint’s own Canon query (needs python3-libusb1). Scanning with the SANE “pixma” driver.'}},
        {'id': 'brother-laser', 'vendor': 'Brother', 'match': r'brother.*(hl-|dcp-|mfc-)', 'status': 'expected',
         'print': {'packages': ['printer-driver-brlaser', 'brlaser'], 'driver': 'brlaser / IPP Everywhere', 'protocols': ['ipp', 'usb']}, 'levels': 'ipp',
         'scan': {'method': 'vendor', 'backend': 'brother4/brother5', 'packages': []},
         'notes': {'hu': 'Nyomtatáshoz a szabad brlaser illesztő vagy IPP Everywhere elég. Szkenneléshez USB-n a Brother saját brscan4/brscan5 illesztője kell; az újabb hálózati típusok eSCL-en illesztő nélkül is szkennelnek.',
                   'en': 'For printing the free brlaser driver or IPP Everywhere is enough. Scanning over USB needs Brother’s brscan4/brscan5; newer network models scan over eSCL without a driver.'}},
        {'id': 'epson-ecotank', 'vendor': 'Epson', 'match': r'epson.*(et-|l[0-9]{3,4}|xp-|wf-)', 'status': 'expected',
         'print': {'packages': ['epson-inkjet-printer-escpr'], 'driver': 'ESC/P-R / IPP Everywhere', 'protocols': ['ipp', 'usb']}, 'levels': 'ipp',
         'scan': {'method': 'escl', 'packages': []},
         'notes': {'hu': 'Az escpr illesztővel nyomtat. Hálózaton szkennelés eSCL-en; USB-n az Epson Scan 2 (epsonscan2) vagy a SANE epson2/epsonds illesztője kell.',
                   'en': 'Prints with the escpr driver. Network scanning over eSCL; over USB Epson Scan 2 (epsonscan2) or the SANE epson2/epsonds driver is needed.'}},
        {'id': 'samsung-xerox', 'vendor': 'Samsung', 'match': r'samsung|xerox', 'status': 'expected',
         'print': {'packages': ['splix'], 'driver': 'SpliX / IPP Everywhere', 'protocols': ['ipp', 'usb']}, 'levels': 'ipp',
         'scan': {'method': 'sane', 'backend': 'xerox_mfp', 'packages': ['sane-backends']},
         'notes': {'hu': 'Régebbi Samsung lézernyomtatókhoz a SpliX illesztő kell; szkennelés a SANE xerox_mfp illesztőjével.',
                   'en': 'Older Samsung lasers need the SpliX driver; scanning with the SANE xerox_mfp driver.'}},
    ]}

LEVEL_METHODS = {'cdm': 'HP CDM', 'ledm': 'HP LEDM', 'hplip': 'HPLIP', 'ipp': 'IPP', 'snmp': 'SNMP', 'canon-usb': 'Canon USB', 'none': '–'}

def cache_dir():
    return Path(os.environ.get('XDG_DATA_HOME') or Path.home() / '.local' / 'share') / 'pantherprint'

def validate(db):
    """Keep only well-formed entries; raise ValueError if the document itself is wrong."""
    if not isinstance(db, dict) or db.get('format') != FORMAT or int(db.get('version', 0)) != 1: raise ValueError('format')
    entries = []
    for e in db.get('entries', []):
        if not isinstance(e, dict) or not re.fullmatch(r'[a-z0-9-]{1,60}', str(e.get('id', ''))): continue
        try: re.compile(str(e.get('match', '')))
        except re.error: continue
        if len(str(e.get('match', ''))) > 200: continue
        pr = e.get('print') if isinstance(e.get('print'), dict) else {}
        sc = e.get('scan') if isinstance(e.get('scan'), dict) else {}
        clean = lambda v, n=400: re.sub(r'[\x00-\x08\x0b-\x1f]', '', str(v or ''))[:n]
        entries.append({'id': e['id'], 'vendor': clean(e.get('vendor'), 40), 'match': str(e['match']), 'status': e.get('status') if e.get('status') in ('tested', 'reported', 'expected') else 'expected',
                        'print': {'packages': [p for p in pr.get('packages', []) if isinstance(p, str) and PKG_RE.fullmatch(p)][:10], 'driver': clean(pr.get('driver'), 120),
                                  'protocols': [clean(p, 20) for p in pr.get('protocols', [])][:10]},
                        'levels': e.get('levels') if e.get('levels') in LEVEL_METHODS else 'none',
                        'scan': {'method': clean(sc.get('method'), 20), 'backend': clean(sc.get('backend'), 40), 'packages': [p for p in sc.get('packages', []) if isinstance(p, str) and PKG_RE.fullmatch(p)][:10]} if sc else None,
                        'notes': {k: clean(v, 1200) for k, v in (e.get('notes') or {}).items() if k in ('hu', 'en', 'de', 'fr')}})
    return {'format': FORMAT, 'version': 1, 'date': str(db.get('date', ''))[:20], 'entries': entries}

def load():
    """The newest valid database: a verified download if it is newer than the built-in one."""
    best = validate(BUILTIN)
    f = cache_dir() / 'driverdb.json'
    try:
        if f.is_file() and f.stat().st_size <= MAX_DB:
            db = validate(json.loads(f.read_text(encoding='utf-8')))
            if db['date'] > best['date'] and db['entries']: best = db
    except (ValueError, OSError):
        pass
    return best

def lookup(text, db=None):
    db = db or load(); text = str(text or '')
    order = {'tested': 0, 'reported': 1, 'expected': 2}
    hits = [e for e in db['entries'] if re.search(e['match'], text, re.I)]
    return sorted(hits, key=lambda e: order[e['status']])

def note(entry, lang):
    n = entry.get('notes') or {}
    return n.get(lang) or n.get('en') or n.get('hu') or ''

ALTERNATIVES = [{'printer-driver-brlaser', 'brlaser'}, {'tesseract-langpack-hun', 'tesseract-hun'}]

def missing_packages(entry, scanning=False, installed=None):
    """Packages of ENTRY that are not installed; of interchangeable names one is enough."""
    pkgs = list(entry['print']['packages']) + (list(entry['scan']['packages']) if scanning and entry.get('scan') else [])
    if installed is None:
        if not shutil.which('rpm'): return []
        installed = {p for p in pkgs if subprocess.run(['rpm', '-q', '--quiet', p], capture_output=True).returncode == 0}
    out = []
    for p in pkgs:
        group = next((g for g in ALTERNATIVES if p in g), {p})
        if group & set(installed) or group & set(out): continue
        out.append(p)
    return out

def update(url, verify, timeout=20):
    """Download URL (JSON) and URL + '.asc'; accept only with a valid release signature.
    verify(payload, signature) must raise on a bad signature. Returns the new date or None."""
    import urllib.request, urllib.parse
    u = urllib.parse.urlsplit(url or '')
    if u.scheme != 'https' or not u.hostname: raise ValueError('url')
    opener = urllib.request.build_opener()
    def get(target, limit):
        with opener.open(target, timeout=timeout) as r:
            data = r.read(limit + 1)
        if len(data) > limit: raise ValueError('size')
        return data
    payload = get(url, MAX_DB); signature = get(url + '.asc', 16384)
    verify(payload, signature)
    db = validate(json.loads(payload.decode('utf-8')))
    if db['date'] <= load()['date']: return None   # never go back to an older list
    d = cache_dir(); d.mkdir(parents=True, exist_ok=True)
    tmp = d / 'driverdb.json.part'; tmp.write_bytes(payload); os.replace(tmp, d / 'driverdb.json')
    return db['date']
