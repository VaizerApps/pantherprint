# PantherPrint – backup and restore of printer configuration (Mentés és visszaállítás)
# Separate module: pantherprint.py only adds a button that calls open_backup().
# Backup: every CUPS queue (address, driver description file (PPD), name, location, sharing,
# default printer), the user's own print options, and the packages the drivers come from.
# Restore: checks every printer first (does it exist already, is its connection type and driver
# available), installs missing driver packages from the repository, then re-creates the selected
# queues. Everything that changes the system is shown first and needs approval (pkexec).
# License: GPL-3.0-only
import os, re, json, shutil, subprocess, tempfile, time, zipfile, socket
from pathlib import Path
from urllib.parse import urlsplit

FORMAT = 'pantherprint-backup'
VERSION = 1
QUEUE_RE = re.compile(r'(?!-)[^\s/#\\\'\"\x00-\x1f\x7f]{1,127}')   # what CUPS allows, never starting with '-'
PKG_RE = re.compile(r'[A-Za-z0-9][A-Za-z0-9_.+-]{0,127}')
URI_SCHEMES = ('ipp', 'ipps', 'http', 'https', 'socket', 'lpd', 'dnssd', 'usb', 'hp', 'hpfax', 'smb', 'implicitclass', 'cnijbe', 'cnijnet', 'cnijusb', 'canon-usb', 'bjnp', 'epsonds', 'cups-pdf', 'beh', 'parallel', 'serial')
MAX_PPD = 4 * 1024 * 1024
MAX_FILE = 64 * 1024 * 1024
MAX_ENTRIES = 512
MAX_PRINTERS = 200

T = {
    'Mentés és visszaállítás': ('Backup and restore', 'Sichern und Wiederherstellen', 'Sauvegarde et restauration'),
    'Nyomtatóbeállítások mentése…': ('Back up printer settings…', 'Druckereinstellungen sichern…', 'Sauvegarder les paramètres d’impression…'),
    'Visszaállítás mentésből…': ('Restore from backup…', 'Aus Sicherung wiederherstellen…', 'Restaurer depuis une sauvegarde…'),
    'A mentés tartalmazza a nyomtatók címét, illesztőprogram-leírását, beállításait és az alapértelmezett nyomtatót. Visszaállítható újratelepítés után vagy másik gépen.': ('The backup contains the printers’ addresses, driver descriptions, settings and the default printer. It can be restored after reinstalling or on another computer.', 'Die Sicherung enthält Adressen, Treiberbeschreibungen und Einstellungen der Drucker sowie den Standarddrucker. Sie kann nach einer Neuinstallation oder auf einem anderen Computer wiederhergestellt werden.', 'La sauvegarde contient les adresses, descriptions de pilotes et paramètres des imprimantes ainsi que l’imprimante par défaut. Elle peut être restaurée après réinstallation ou sur un autre ordinateur.'),
    'PantherPrint-mentés': ('PantherPrint backup', 'PantherPrint-Sicherung', 'Sauvegarde PantherPrint'),
    'Mentve: ': ('Saved: ', 'Gespeichert: ', 'Enregistré : '),
    'nyomtató': ('printers', 'Drucker', 'imprimantes'),
    'A mentés sikertelen: ': ('Backup failed: ', 'Sicherung fehlgeschlagen: ', 'Échec de la sauvegarde : '),
    'Nincs menthető nyomtató.': ('There are no printers to back up.', 'Keine Drucker zum Sichern.', 'Aucune imprimante à sauvegarder.'),
    'A fájl nem olvasható PantherPrint-mentésként: ': ('The file cannot be read as a PantherPrint backup: ', 'Die Datei ist keine lesbare PantherPrint-Sicherung: ', 'Le fichier n’est pas une sauvegarde PantherPrint lisible : '),
    'Nyomtató': ('Printer', 'Drucker', 'Imprimante'), 'Kapcsolat': ('Connection', 'Verbindung', 'Connexion'), 'Állapot': ('Status', 'Status', 'État'),
    'Már létezik ezen a gépen': ('Already exists on this computer', 'Existiert bereits auf diesem Computer', 'Existe déjà sur cet ordinateur'),
    'Visszaállítható': ('Can be restored', 'Kann wiederhergestellt werden', 'Peut être restaurée'),
    'Hiányzó csomag: ': ('Missing package: ', 'Fehlendes Paket: ', 'Paquet manquant : '),
    'A kapcsolattípus nem támogatott ezen a gépen: ': ('Connection type not supported on this computer: ', 'Verbindungsart auf diesem Computer nicht unterstützt: ', 'Type de connexion non pris en charge sur cet ordinateur : '),
    'A hiányzó csomagok telepítése után visszaállítható.': ('Can be restored after installing the missing packages.', 'Nach Installation der fehlenden Pakete wiederherstellbar.', 'Restaurable après installation des paquets manquants.'),
    'Hiányzó csomagok telepítése': ('Install missing packages', 'Fehlende Pakete installieren', 'Installer les paquets manquants'),
    'Kiválasztottak visszaállítása': ('Restore selected', 'Ausgewählte wiederherstellen', 'Restaurer la sélection'),
    'Alapértelmezett nyomtató': ('Default printer', 'Standarddrucker', 'Imprimante par défaut'),
    'Saját nyomtatási beállítások visszaállítása': ('Restore my print options', 'Meine Druckoptionen wiederherstellen', 'Restaurer mes options d’impression'),
    'Az alábbi parancsok futnak le (rendszergazdai jogosultsággal, a rendszer jelszót kérhet):': ('These commands will run (with administrator rights; the system may ask for a password):', 'Diese Befehle werden ausgeführt (mit Administratorrechten; das System fragt eventuell nach einem Passwort):', 'Ces commandes seront exécutées (avec droits d’administrateur ; le système peut demander un mot de passe) :'),
    'Folytatod?': ('Continue?', 'Fortfahren?', 'Continuer ?'),
    'Visszaállítva: ': ('Restored: ', 'Wiederhergestellt: ', 'Restaurées : '),
    'Sikertelen: ': ('Failed: ', 'Fehlgeschlagen: ', 'Échec : '),
    'Nincs kiválasztott nyomtató.': ('No printer selected.', 'Kein Drucker ausgewählt.', 'Aucune imprimante sélectionnée.'),
    'A mentés készült: ': ('Backup made: ', 'Sicherung erstellt: ', 'Sauvegarde créée : '),
    'Folyamatban…': ('Working…', 'In Arbeit…', 'En cours…'),
    'A jogosultság megszerzése megszakadt.': ('Authorization was cancelled.', 'Die Autorisierung wurde abgebrochen.', 'L’autorisation a été annulée.'),
    'Bezárás': ('Close', 'Schließen', 'Fermer'),
    'A meglévő nyomtató felülírása': ('Overwrite the existing printer', 'Vorhandenen Drucker überschreiben', 'Remplacer l’imprimante existante'),
    'USB': ('USB', 'USB', 'USB'), 'Hálózat': ('Network', 'Netzwerk', 'Réseau'), 'Egyéb': ('Other', 'Andere', 'Autre'),
}

def _legacy_make_tr(lang):
    idx = {'en': 0, 'de': 1, 'fr': 2}.get(lang)
    return (lambda text: text) if idx is None else (lambda text: (T.get(text) or (text, text, text))[idx])

def _qt_catalog(text, lang, fallback):
    if lang not in ('en', 'de', 'fr'):
        return fallback
    if lang not in _qt_catalog_cache:
        try:
            from PySide6.QtCore import QTranslator
            from pathlib import Path
            translator = QTranslator()
            path = Path(__file__).resolve().parent / 'i18n' / ('pp_backup' + '_' + lang + '.qm')
            _qt_catalog_cache[lang] = translator if translator.load(str(path)) else None
        except (ImportError, OSError, RuntimeError):
            _qt_catalog_cache[lang] = None
    translator = _qt_catalog_cache[lang]
    return (translator.translate('pp_backup', text) or fallback) if translator is not None else fallback

_qt_catalog_cache = {}

def make_tr(lang):
    legacy = _legacy_make_tr(lang)
    return lambda text: _qt_catalog(text, lang, legacy(text))

def _run(args, timeout=20, input_text=None):
    try:
        r = subprocess.run(args, capture_output=True, text=True, errors='replace', timeout=timeout, input=input_text, env=dict(os.environ, LC_ALL='C'))
        return r.returncode, r.stdout, r.stderr
    except (OSError, subprocess.SubprocessError) as e:
        return -1, '', str(e)

# ---------------------------------------------------------------- backup

def ppd_packages(ppd_text):
    """Packages that provide the filters and the driver named in a PPD (rpm -qf)."""
    paths = set()
    for m in re.finditer(r'^\*cupsFilter2?:\s*"([^"]*)"', ppd_text, re.M):
        prog = m.group(1).split()[-1]
        if prog in ('-', ''): continue
        for d in ('/usr/lib/cups/filter', '/usr/lib64/cups/filter', '/usr/libexec/cups/filter'):
            p = prog if prog.startswith('/') else os.path.join(d, prog)
            if os.path.exists(p): paths.add(p); break
    pkgs = []
    if shutil.which('rpm'):
        for p in sorted(paths):
            code, out, _ = _run(['rpm', '-qf', '--qf', '%{NAME}\n', p], 10)
            for name in out.split():
                if code == 0 and PKG_RE.fullmatch(name) and name not in pkgs and name not in ('cups', 'cups-filters', 'cups-filters-core'): pkgs.append(name)
    return pkgs

def scheme_package(uri):
    s = uri.split(':', 1)[0].lower()
    return {'hp': 'hplip', 'hpfax': 'hplip', 'cnijbe': 'cnijfilter2', 'cnijnet': 'cnijfilter2', 'cnijusb': 'cnijfilter2', 'implicitclass': 'cups-browsed'}.get(s)

def export_backup(path, cups_module=None, lpoptions_path=None):
    """Write a backup zip to PATH. Returns the number of printers saved."""
    cups = cups_module
    if cups is None:
        import cups
    conn = cups.Connection()
    printers = conn.getPrinters()
    try: default = conn.getDefault()
    except Exception: default = None
    manifest = {'format': FORMAT, 'version': VERSION, 'created': time.strftime('%Y-%m-%d %H:%M:%S'), 'host': socket.gethostname(), 'default': default, 'printers': []}
    files = {}
    for name, attrs in sorted(printers.items()):
        if not QUEUE_RE.fullmatch(name): continue
        uri = attrs.get('device-uri', '')
        entry = {'name': name, 'uri': uri, 'info': attrs.get('printer-info', '') or '', 'location': attrs.get('printer-location', '') or '',
                 'make_model': attrs.get('printer-make-and-model', '') or '', 'shared': bool(attrs.get('printer-is-shared', False)), 'ppd': None, 'packages': []}
        try:
            tmp = conn.getPPD(name)
            try: text = Path(tmp).read_text(errors='replace')
            finally:
                try: os.unlink(tmp)
                except OSError: pass
            if len(text) <= MAX_PPD:
                entry['ppd'] = 'ppd/' + name + '.ppd'; files[entry['ppd']] = text
                entry['packages'] = ppd_packages(text)
        except Exception:
            pass   # raw / driverless queue without a PPD
        pkg = scheme_package(uri)
        if pkg and pkg not in entry['packages']: entry['packages'].append(pkg)
        manifest['printers'].append(entry)
    # Ha nincs menthető CUPS-nyomtató, ne hozzunk létre üres ZIP-fájlt.
    if not manifest['printers']:
        return 0
    lp = Path(lpoptions_path) if lpoptions_path else Path.home() / '.cups' / 'lpoptions'
    if lp.is_file() and lp.stat().st_size < 1024 * 1024:
        files['lpoptions'] = lp.read_text(errors='replace'); manifest['lpoptions'] = 'lpoptions'
    fd, tmp = tempfile.mkstemp(prefix='.pantherprint-', dir=str(Path(path).parent))
    try:
        with os.fdopen(fd, 'wb') as stream:
            with zipfile.ZipFile(stream, 'w', zipfile.ZIP_DEFLATED) as z:
                z.writestr('manifest.json', json.dumps(manifest, ensure_ascii=False, indent=1))
                for n, text in files.items(): z.writestr(n, text)
        restored = read_backup(tmp)
        if {entry['name'] for entry in restored['printers']} != {entry['name'] for entry in manifest['printers']}:
            raise ValueError('A mentés nem állítható teljes egészében vissza. Ellenőrizd a nyomtatók kapcsolattípusát.')
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp): os.unlink(tmp)
    return len(manifest['printers'])

# ---------------------------------------------------------------- restore

def read_backup(path):
    """Validate and load a backup. Raises ValueError with a short reason."""
    p = Path(path)
    if not p.is_file() or p.stat().st_size > MAX_FILE: raise ValueError('size')
    try: z = zipfile.ZipFile(p)
    except zipfile.BadZipFile: raise ValueError('not a backup file')
    with z:
        entries = z.infolist()
        names = set(z.namelist())
        if len(entries) > MAX_ENTRIES or len(names) != len(entries) or sum(i.file_size for i in entries) > MAX_FILE: raise ValueError('archive limits')
        if 'manifest.json' not in names: raise ValueError('manifest missing')
        for info in z.infolist():
            if info.file_size > MAX_PPD * 2 or info.filename.startswith('/') or '..' in info.filename: raise ValueError('unsafe entry')
        m = json.loads(z.read('manifest.json').decode('utf-8'))
        if not isinstance(m, dict): raise ValueError('invalid manifest')
        if m.get('format') != FORMAT or int(m.get('version', 0)) > VERSION: raise ValueError('unknown format')
        printers = []
        rows = m.get('printers', [])
        if not isinstance(rows, list) or len(rows) > MAX_PRINTERS: raise ValueError('printer limits')
        seen = set()
        for e in rows:
            if not isinstance(e, dict): raise ValueError('invalid printer')
            name = str(e.get('name', '')); uri = str(e.get('uri', ''))
            if not QUEUE_RE.fullmatch(name): continue
            if name in seen: raise ValueError('duplicate printer')
            seen.add(name)
            scheme = uri.split(':', 1)[0].lower()
            if scheme not in URI_SCHEMES or any(c in uri for c in '\n\r\0'): continue
            ppd = None
            if e.get('ppd'):
                if e['ppd'] != 'ppd/' + name + '.ppd' or e['ppd'] not in names or z.getinfo(e['ppd']).file_size > MAX_PPD: raise ValueError('invalid PPD entry')
                ppd = z.read(e['ppd']).decode('utf-8', 'replace')
                if not ppd.startswith('*PPD-Adobe'): ppd = None
            packages = e.get('packages', [])
            if not isinstance(packages, list) or len(packages) > 128: raise ValueError('package limits')
            pkgs = [x for x in packages if isinstance(x, str) and PKG_RE.fullmatch(x)]
            clean = lambda v: re.sub(r'[\x00-\x1f]', ' ', str(v or ''))[:200]
            printers.append({'name': name, 'uri': uri, 'info': clean(e.get('info')), 'location': clean(e.get('location')), 'make_model': clean(e.get('make_model')),
                             'shared': bool(e.get('shared')), 'ppd': ppd, 'packages': pkgs})
        lpo = z.read('lpoptions').decode('utf-8', 'replace') if m.get('lpoptions') == 'lpoptions' and 'lpoptions' in names else None
    default = m.get('default') if QUEUE_RE.fullmatch(str(m.get('default') or '')) else None
    return {'created': str(m.get('created', ''))[:40], 'host': str(m.get('host', ''))[:100], 'default': default, 'printers': printers, 'lpoptions': lpo}

def backend_available(uri):
    scheme = uri.split(':', 1)[0].lower()
    if scheme in ('ipp', 'ipps', 'http', 'https', 'socket', 'lpd', 'dnssd'): return True   # built into CUPS
    return any(os.path.exists(os.path.join(d, scheme)) for d in ('/usr/lib/cups/backend', '/usr/lib64/cups/backend', '/usr/libexec/cups/backend'))

def package_installed(name):
    if not shutil.which('rpm'): return True   # cannot tell; do not block
    return _run(['rpm', '-q', '--quiet', name], 10)[0] == 0

def check(backup, existing):
    """Per-printer compatibility check. existing: set of queue names on this computer."""
    out = []
    for p in backup['printers']:
        missing = [x for x in p['packages'] if not package_installed(x)]
        backend = backend_available(p['uri'])
        out.append({'printer': p, 'exists': p['name'] in existing, 'missing': missing, 'backend': backend,
                    'ok': backend and not missing})
    return out

def connection_kind(uri):
    s = uri.split(':', 1)[0].lower()
    if s in ('usb', 'cnijusb', 'canon-usb', 'parallel', 'serial') or uri.startswith(('hp:/usb/', 'hpfax:/usb/')): return 'USB'
    if s in ('ipp', 'ipps', 'http', 'https', 'socket', 'lpd', 'dnssd', 'smb', 'implicitclass', 'cnijnet', 'bjnp') or uri.startswith(('hp:/net/', 'hpfax:/net/')): return 'Hálózat'
    return 'Egyéb'

def restore_commands(printer, ppd_path):
    """lpadmin commands that re-create one queue (run through pkexec)."""
    cmd = ['pkexec', 'lpadmin', '-p', printer['name'], '-E', '-v', printer['uri']]
    if ppd_path: cmd += ['-P', str(ppd_path)]
    else: cmd += ['-m', 'raw']
    if printer.get('info'): cmd += ['-D', printer['info']]
    if printer.get('location'): cmd += ['-L', printer['location']]
    cmd += ['-o', 'printer-is-shared=' + ('true' if printer.get('shared') else 'false')]
    return [cmd]

def restore_steps(plan):
    """Use explicit argument vectors, never a privileged shell."""
    steps = []
    for cmd in plan:
        if cmd[:2] != ['pkexec', 'lpadmin'] or cmd[2] not in ('-p', '-d'):
            raise ValueError('Invalid restore command')
        target = cmd[3] if cmd[2] == '-p' else 'default:' + cmd[3]
        steps.append((['/usr/bin/pkexec', '/usr/sbin/lpadmin'] + cmd[2:], target))
    return steps

def parse_restore_output(out):
    done = [l[5:] for l in out.splitlines() if l.startswith('PPOK ')]
    failed = [l[7:] for l in out.splitlines() if l.startswith('PPFAIL ')]
    return done, failed

def install_command(packages):
    from pp_package_client import install_command as package_command
    return package_command(packages)


def merge_lpoptions(current, saved, names):
    """Saved per-user options for the restored printers win; everything else is kept."""
    keep = [l for l in (current or '').splitlines() if l.split()[1:2] and l.split()[1].split('/')[0] not in names]
    add = [l for l in (saved or '').splitlines() if l.split()[1:2] and l.split()[1].split('/')[0] in names and l.split()[0] in ('Dest', 'Default')]
    return '\n'.join(keep + add) + '\n'

# ---------------------------------------------------------------- dialog

def open_backup(parent, lang='hu', on_change=None):
    from PySide6 import QtWidgets as W, QtCore as C
    tr = make_tr(lang)
    class BackupDialog(W.QDialog):
        def reject(self):
            proc = state.get('proc')
            if proc is not None and proc.state() != C.QProcess.NotRunning: return
            super().reject()
        def closeEvent(self, event):
            proc = state.get('proc')
            if proc is not None and proc.state() != C.QProcess.NotRunning:
                event.ignore(); return
            super().closeEvent(event)
    dlg = BackupDialog(parent); dlg.setWindowTitle('PantherPrint – ' + tr('Mentés és visszaállítás')); dlg.resize(760, 480)
    lay = W.QVBoxLayout(dlg)
    intro = W.QLabel(tr('A mentés tartalmazza a nyomtatók címét, illesztőprogram-leírását, beállításait és az alapértelmezett nyomtatót. Visszaállítható újratelepítés után vagy másik gépen.'))
    intro.setWordWrap(True); intro.setTextFormat(C.Qt.PlainText); lay.addWidget(intro)
    row = W.QHBoxLayout(); lay.addLayout(row)
    save_btn = W.QPushButton(tr('Nyomtatóbeállítások mentése…')); load_btn = W.QPushButton(tr('Visszaállítás mentésből…'))
    row.addWidget(save_btn); row.addWidget(load_btn)
    info = W.QLabel(); info.setWordWrap(True); info.setTextFormat(C.Qt.PlainText); lay.addWidget(info)
    table = W.QTableWidget(0, 3); table.setHorizontalHeaderLabels([tr('Nyomtató'), tr('Kapcsolat'), tr('Állapot')])
    table.horizontalHeader().setStretchLastSection(True); table.setEditTriggers(W.QAbstractItemView.NoEditTriggers); table.hide(); lay.addWidget(table, 1)
    opts = W.QHBoxLayout(); lay.addLayout(opts)
    overwrite = W.QCheckBox(tr('A meglévő nyomtató felülírása')); default_box = W.QCheckBox(tr('Alapértelmezett nyomtató')); lpo_box = W.QCheckBox(tr('Saját nyomtatási beállítások visszaállítása'))
    for b in (overwrite, default_box, lpo_box): b.hide(); opts.addWidget(b)
    default_box.setChecked(True); lpo_box.setChecked(True)
    actions = W.QHBoxLayout(); lay.addLayout(actions)
    install_btn = W.QPushButton(tr('Hiányzó csomagok telepítése')); restore_btn = W.QPushButton(tr('Kiválasztottak visszaállítása')); close_btn = W.QPushButton(tr('Bezárás'))
    install_btn.hide(); restore_btn.hide(); actions.addWidget(install_btn); actions.addWidget(restore_btn); actions.addStretch(1); actions.addWidget(close_btn)
    state = {'backup': None, 'rows': []}

    def existing_queues():
        try:
            import cups
            return set(cups.Connection().getPrinters())
        except Exception:
            return set()

    def do_save():
        home = Path.home()
        name = tr('PantherPrint-mentés').replace(' ', '-') + '-' + time.strftime('%Y-%m-%d') + '.ppbackup'
        path, _ = W.QFileDialog.getSaveFileName(dlg, tr('Nyomtatóbeállítások mentése…'), str(home / name), 'PantherPrint (*.ppbackup)')
        if not path: return
        if not path.endswith('.ppbackup'): path += '.ppbackup'
        try:
            n = export_backup(path)
            if not n: info.setText(tr('Nincs menthető nyomtató.')); return
            info.setText(tr('Mentve: ') + path + ' (' + str(n) + ' ' + tr('nyomtató') + ')')
        except Exception as e:
            W.QMessageBox.warning(dlg, 'PantherPrint', tr('A mentés sikertelen: ') + str(e)[:300])

    def refresh():
        b = state['backup']; existing = existing_queues()
        state['rows'] = check(b, existing)
        table.setRowCount(0)
        for r in state['rows']:
            p = r['printer']; i = table.rowCount(); table.insertRow(i)
            item = W.QTableWidgetItem(p['name'] + (' – ' + p['make_model'] if p['make_model'] else ''))
            item.setFlags(item.flags() | C.Qt.ItemIsUserCheckable)
            item.setCheckState(C.Qt.Checked if r['ok'] and not r['exists'] else C.Qt.Unchecked)
            table.setItem(i, 0, item); table.setItem(i, 1, W.QTableWidgetItem(tr(connection_kind(p['uri']))))
            if not r['backend']: st = tr('A kapcsolattípus nem támogatott ezen a gépen: ') + p['uri'].split(':', 1)[0]
            elif r['missing']: st = tr('Hiányzó csomag: ') + ', '.join(r['missing']) + ' – ' + tr('A hiányzó csomagok telepítése után visszaállítható.')
            elif r['exists']: st = tr('Már létezik ezen a gépen')
            else: st = tr('Visszaállítható')
            table.setItem(i, 2, W.QTableWidgetItem(st))
        table.resizeColumnsToContents(); table.show()
        missing = sorted({x for r in state['rows'] for x in r['missing']})
        install_btn.setVisible(bool(missing) and install_command(missing) is not None)
        restore_btn.show(); overwrite.setVisible(any(r['exists'] for r in state['rows']))
        default_box.setVisible(bool(b['default'])); lpo_box.setVisible(bool(b['lpoptions']))
        if b['default']: default_box.setText(tr('Alapértelmezett nyomtató') + ': ' + b['default'])

    def do_load():
        path, _ = W.QFileDialog.getOpenFileName(dlg, tr('Visszaállítás mentésből…'), str(Path.home()), 'PantherPrint (*.ppbackup)')
        if not path: return
        try: state['backup'] = read_backup(path)
        except (ValueError, OSError, KeyError, TypeError, RuntimeError, zipfile.BadZipFile) as e:
            W.QMessageBox.warning(dlg, 'PantherPrint', tr('A fájl nem olvasható PantherPrint-mentésként: ') + str(e)[:200]); return
        b = state['backup']
        info.setText(tr('A mentés készült: ') + b['created'] + ' (' + b['host'] + '), ' + str(len(b['printers'])) + ' ' + tr('nyomtató'))
        refresh()

    def confirm(cmds):
        text = tr('Az alábbi parancsok futnak le (rendszergazdai jogosultsággal, a rendszer jelszót kérhet):') + '\n\n' + '\n'.join(' '.join(c) for c in cmds)[:3000] + '\n\n' + tr('Folytatod?')
        return W.QMessageBox.question(dlg, tr('Mentés és visszaállítás'), text, W.QMessageBox.Yes | W.QMessageBox.No, W.QMessageBox.No) == W.QMessageBox.Yes

    def run_async(cmd, on_done):
        # Package installs can take minutes: keep the window responsive.
        proc = C.QProcess(dlg); state['proc'] = proc
        for b in (save_btn, load_btn, install_btn, restore_btn, close_btn): b.setEnabled(False)
        info.setText(tr('Folyamatban…'))
        def finished(code, status_):
            code = code if status_ == C.QProcess.NormalExit else 127
            out = bytes(proc.readAllStandardOutput()).decode('utf-8', 'replace'); err = bytes(proc.readAllStandardError()).decode('utf-8', 'replace')
            for b in (save_btn, load_btn, install_btn, restore_btn, close_btn): b.setEnabled(True)
            info.setText(''); on_done(code, out, err)
        proc.finished.connect(finished)
        proc.errorOccurred.connect(lambda error: finished(127, C.QProcess.CrashExit) if error == C.QProcess.FailedToStart else None)
        from pp_package_client import isolated_command
        cmd = isolated_command(cmd)
        proc.start(cmd[0], cmd[1:])

    def do_install():
        missing = sorted({x for r in state['rows'] for x in r['missing']})
        cmd = install_command(missing)
        if not cmd or not confirm([cmd]): return
        run_async(cmd, lambda code, out, err: refresh())

    def do_restore():
        chosen = [state['rows'][i] for i in range(table.rowCount()) if table.item(i, 0).checkState() == C.Qt.Checked]
        chosen = [r for r in chosen if r['ok'] and (not r['exists'] or overwrite.isChecked())]
        if not chosen: info.setText(tr('Nincs kiválasztott nyomtató.')); return
        b = state['backup']
        tmp = tempfile.mkdtemp(prefix='pantherprint-restore-'); os.chmod(tmp, 0o755)
        plan = []
        for r in chosen:
            p = r['printer']; ppd = None
            if p['ppd']:
                ppd = Path(tmp) / (p['name'] + '.ppd'); ppd.write_text(p['ppd']); os.chmod(ppd, 0o644)
            plan += restore_commands(p, ppd)
        names = {r['printer']['name'] for r in chosen}
        if default_box.isVisible() and default_box.isChecked() and b['default'] in names: plan.append(['pkexec', 'lpadmin', '-d', b['default']])
        if not confirm(plan):
            shutil.rmtree(tmp, ignore_errors=True); return
        def finished(code, out, err):
            shutil.rmtree(tmp, ignore_errors=True)
            done, failed = parse_restore_output(out)
            if code in (126, 127) and not done and not failed: failed = [tr('A jogosultság megszerzése megszakadt.')]
            if done and lpo_box.isVisible() and lpo_box.isChecked() and b['lpoptions']:
                lp = Path.home() / '.cups' / 'lpoptions'; lp.parent.mkdir(parents=True, exist_ok=True)
                current = lp.read_text(errors='replace') if lp.is_file() else ''
                lp.write_text(merge_lpoptions(current, b['lpoptions'], {d for d in done if not d.startswith('default:')}))
            msg = (tr('Visszaállítva: ') + ', '.join(sorted(d for d in done if not d.startswith('default:')))) if done else ''
            if failed: msg += ('\n' if msg else '') + tr('Sikertelen: ') + ', '.join(failed)
            W.QMessageBox.information(dlg, tr('Mentés és visszaállítás'), msg or tr('Sikertelen: ') + (err.strip()[-200:] or str(code)))
            refresh()
            if on_change and done: on_change()
        steps = iter(restore_steps(plan))
        results, errors = [], []
        def next_step():
            step = next(steps, None)
            if step is None:
                finished(0, '\n'.join(results), '\n'.join(errors)); return
            cmd, target = step
            def step_done(code, out, err):
                results.append(('PPOK ' if code == 0 else 'PPFAIL ') + target)
                if err: errors.append(err)
                if code in (126, 127):
                    results.extend('PPFAIL ' + name for _, name in steps)
                    finished(code, '\n'.join(results), '\n'.join(errors)); return
                next_step()
            run_async(cmd, step_done)
        next_step()

    save_btn.clicked.connect(do_save); load_btn.clicked.connect(do_load); install_btn.clicked.connect(do_install)
    restore_btn.clicked.connect(do_restore); close_btn.clicked.connect(dlg.accept)
    dlg.exec()
