# PantherPrint – print statistics and cost tracking (Nyomtatási statisztikák)
# Separate module: pantherprint.py calls collect_jobs() periodically, record_levels() after each
# ink/toner query, and open_stats() from a button. CUPS keeps finished jobs only for a short time,
# so PantherPrint keeps its own log in ~/.local/share/pantherprint/stats.db (this computer only).
# License: GPL-3.0-only
import os, re, csv, time, sqlite3, datetime
from pathlib import Path
from urllib.parse import urlsplit, unquote

T = {
    'Nyomtatási statisztika': ('Print statistics', 'Druckstatistik', 'Statistiques d’impression'),
    'Időszak': ('Period', 'Zeitraum', 'Période'), 'Napi': ('Daily', 'Täglich', 'Quotidien'), 'Havi': ('Monthly', 'Monatlich', 'Mensuel'), 'Éves': ('Yearly', 'Jährlich', 'Annuel'),
    'Nyomtató': ('Printer', 'Drucker', 'Imprimante'), 'Összes nyomtató': ('All printers', 'Alle Drucker', 'Toutes les imprimantes'),
    'Feladat': ('Jobs', 'Aufträge', 'Tâches'), 'Oldal': ('Pages', 'Seiten', 'Pages'), 'Költség': ('Cost', 'Kosten', 'Coût'),
    'Dátum': ('Date', 'Datum', 'Date'), 'Dokumentum': ('Document', 'Dokument', 'Document'), 'Felhasználó': ('User', 'Benutzer', 'Utilisateur'),
    'Összesítés': ('Summary', 'Übersicht', 'Résumé'), 'Előzmények': ('History', 'Verlauf', 'Historique'), 'Kellékanyag-fogyás': ('Supply usage', 'Verbrauchsmaterial', 'Consommables'),
    'Árak beállítása…': ('Set prices…', 'Preise festlegen…', 'Définir les prix…'), 'Exportálás CSV-be…': ('Export to CSV…', 'Als CSV exportieren…', 'Exporter en CSV…'),
    'Bezárás': ('Close', 'Schließen', 'Fermer'), 'Mentve: ': ('Saved: ', 'Gespeichert: ', 'Enregistré : '),
    'Oldalár, fekete-fehér': ('Price per page, black and white', 'Preis pro Seite, schwarzweiß', 'Prix par page, noir et blanc'),
    'Oldalár, színes': ('Price per page, colour', 'Preis pro Seite, Farbe', 'Prix par page, couleur'),
    'Pénznem': ('Currency', 'Währung', 'Devise'),
    'Ha nem derül ki, színes volt-e a nyomtatás': ('If it is unknown whether a job was in colour', 'Wenn unbekannt ist, ob farbig gedruckt wurde', 'Si l’on ne sait pas si l’impression était en couleur'),
    'fekete-fehérnek számít': ('count it as black and white', 'als schwarzweiß zählen', 'la compter en noir et blanc'),
    'színesnek számít': ('count it as colour', 'als Farbe zählen', 'la compter en couleur'),
    'Tipp: az oldalár = patron vagy tinta ára ÷ a gyártó által megadott oldalszám.': ('Tip: price per page = price of the cartridge or ink ÷ the page yield given by the manufacturer.', 'Tipp: Seitenpreis = Preis von Patrone oder Tinte ÷ Reichweite laut Hersteller.', 'Astuce : prix par page = prix de la cartouche ou de l’encre ÷ rendement indiqué par le fabricant.'),
    'A statisztika a PantherPrint telepítésétől gyűlik; a CUPS a régebbi feladatokat nem őrzi meg.': ('Statistics are collected from the time PantherPrint was installed; CUPS does not keep older jobs.', 'Die Statistik wird ab der Installation von PantherPrint gesammelt; CUPS bewahrt ältere Aufträge nicht auf.', 'Les statistiques sont collectées depuis l’installation de PantherPrint ; CUPS ne conserve pas les tâches plus anciennes.'),
    'Nincs még adat.': ('No data yet.', 'Noch keine Daten.', 'Pas encore de données.'),
    'Szín': ('Colour', 'Farbe', 'Couleur'), 'Első mérés': ('First reading', 'Erste Messung', 'Première mesure'), 'Utolsó mérés': ('Last reading', 'Letzte Messung', 'Dernière mesure'),
    'Fogyás': ('Used', 'Verbrauch', 'Consommé'), 'Oldal közben': ('Pages in between', 'Seiten dazwischen', 'Pages entre-temps'),
    'fekete': ('black', 'Schwarz', 'noir'), 'cián': ('cyan', 'Cyan', 'cyan'), 'bíbor': ('magenta', 'Magenta', 'magenta'), 'sárga': ('yellow', 'Gelb', 'jaune'), 'háromszínű': ('tri-colour', 'Dreifarbig', 'trichrome'),
    'színes': ('colour', 'Farbe', 'couleur'), 'fekete-fehér': ('black and white', 'schwarzweiß', 'noir et blanc'), 'ismeretlen': ('unknown', 'unbekannt', 'inconnu'),
    'Mód': ('Mode', 'Modus', 'Mode'),
}
KEY_NAMES = {'black': 'fekete', 'cyan': 'cián', 'magenta': 'bíbor', 'yellow': 'sárga', 'tricolor': 'háromszínű'}

def _legacy_make_tr(lang):
    idx = {'en': 0, 'de': 1, 'fr': 2}.get(lang)
    return (lambda t: t) if idx is None else (lambda t: (T.get(t) or (t, t, t))[idx])

def _qt_catalog(text, lang, fallback):
    if lang not in ('en', 'de', 'fr'):
        return fallback
    if lang not in _qt_catalog_cache:
        try:
            from PySide6.QtCore import QTranslator
            from pathlib import Path
            translator = QTranslator()
            path = Path(__file__).resolve().parent / 'i18n' / ('pp_stats' + '_' + lang + '.qm')
            _qt_catalog_cache[lang] = translator if translator.load(str(path)) else None
        except (ImportError, OSError, RuntimeError):
            _qt_catalog_cache[lang] = None
    translator = _qt_catalog_cache[lang]
    return (translator.translate('pp_stats', text) or fallback) if translator is not None else fallback

_qt_catalog_cache = {}

def make_tr(lang):
    legacy = _legacy_make_tr(lang)
    return lambda text: _qt_catalog(text, lang, legacy(text))

def db_path():
    base = Path(os.environ.get('XDG_DATA_HOME') or Path.home() / '.local' / 'share')
    return base / 'pantherprint' / 'stats.db'

def connect(path=None):
    p = Path(path) if path else db_path()
    p.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(str(p), timeout=10)
    db.executescript('''
        CREATE TABLE IF NOT EXISTS jobs(printer TEXT, job_id INTEGER, name TEXT, user TEXT, completed INTEGER,
            pages INTEGER, sheets INTEGER, color INTEGER, state INTEGER, PRIMARY KEY(printer, job_id, completed));
        CREATE TABLE IF NOT EXISTS levels(printer TEXT, t INTEGER, key TEXT, level INTEGER, PRIMARY KEY(printer, t, key));
        CREATE TABLE IF NOT EXISTS seen(printer TEXT PRIMARY KEY, t INTEGER);
        CREATE TABLE IF NOT EXISTS readings(printer TEXT, key TEXT, t INTEGER, PRIMARY KEY(printer, key));
        CREATE TABLE IF NOT EXISTS prices(printer TEXT PRIMARY KEY, mono REAL, color REAL, currency TEXT, unknown_color INTEGER);
    ''')
    try: os.chmod(p, 0o600)   # document names are private
    except OSError: pass
    return db

# ---------------------------------------------------------------- collecting

def queue_of(job):
    return unquote(urlsplit(job.get('job-printer-uri', '') or '').path).rsplit('/', 1)[-1]

def collect_jobs(cups_module=None, path=None):
    """Copy finished CUPS jobs into the log. Returns the number of new jobs."""
    cups = cups_module
    if cups is None:
        import cups
    jobs = cups.Connection().getJobs(which_jobs='completed', my_jobs=False, requested_attributes=[
        'job-id', 'job-name', 'job-printer-uri', 'job-originating-user-name', 'time-at-completed', 'job-impressions-completed',
        'job-media-sheets-completed', 'job-state', 'print-color-mode'])
    db = connect(path); new = 0
    with db:
        for jid, j in jobs.items():
            printer = queue_of(j)
            if not printer or not j.get('time-at-completed'): continue
            mode = str(j.get('print-color-mode', '') or '').lower()
            color = 1 if mode == 'color' else 0 if mode in ('monochrome', 'bi-level', 'process-monochrome', 'auto-monochrome') else None
            pages = j.get('job-impressions-completed') or j.get('job-media-sheets-completed') or 0
            cur = db.execute('INSERT OR IGNORE INTO jobs VALUES (?,?,?,?,?,?,?,?,?)', (printer, int(jid), str(j.get('job-name', '') or '')[:200],
                             str(j.get('job-originating-user-name', '') or '')[:64], int(j['time-at-completed']), int(pages),
                             int(j.get('job-media-sheets-completed') or 0), color, int(j.get('job-state') or 0)))
            new += cur.rowcount
    db.close()
    return new

def record_levels(printer, inks, path=None, now=None):
    """Store ink/toner levels after a query; only changed values are kept."""
    if not printer or not inks: return 0
    now = int(time.time() if now is None else now); db = connect(path); added = 0
    with db:
        for key, item in inks.items():
            level = (item or {}).get('level')
            if level is None or (item or {}).get('waste') or not re.fullmatch(r'[a-z0-9-]{1,40}', key): continue
            last = db.execute('SELECT level FROM levels WHERE printer=? AND key=? ORDER BY t DESC LIMIT 1', (printer, key)).fetchone()
            if not last or last[0] != int(level):
                db.execute('INSERT OR REPLACE INTO levels VALUES (?,?,?,?)', (printer, now, key, int(level)))
                added += 1
            # Akkor is friss mérés, ha a százalék nem változott.
            db.execute('INSERT OR REPLACE INTO readings VALUES (?,?,?)', (printer, key, now))
        # A korábbi seen tábla kompatibilitás miatt megmarad.
        if any((item or {}).get('level') is not None and not (item or {}).get('waste')
               and re.fullmatch(r'[a-z0-9-]{1,40}', key) for key, item in inks.items()):
            db.execute('INSERT OR REPLACE INTO seen VALUES (?,?)', (printer, now))
    db.close()
    return added

def last_levels(printer, path=None):
    """Latest stored level per colour: {key: (level, unix time)}. Used while the printer sleeps."""
    if not printer: return {}
    p = Path(path) if path else db_path()
    if not p.exists(): return {}
    db = connect(p)
    try:
        rows = db.execute('SELECT key, level, MAX(t) FROM levels WHERE printer=? GROUP BY key', (printer,)).fetchall()
        seen_by_key = dict(db.execute('SELECT key, t FROM readings WHERE printer=?', (printer,)))
    finally:
        db.close()
    # Régi adatoknál csak a bizonyítható mérési időpontot (levels.t) használjuk.
    return {k: (int(l), int(seen_by_key.get(k, t))) for k, l, t in rows if l is not None}

# ---------------------------------------------------------------- queries

def prices(db):
    return {r[0]: {'mono': r[1] or 0.0, 'color': r[2] or 0.0, 'currency': r[3] or 'Ft', 'unknown_color': bool(r[4])} for r in db.execute('SELECT * FROM prices')}

def set_price(printer, mono, color, currency='Ft', unknown_color=False, path=None):
    db = connect(path)
    with db: db.execute('INSERT OR REPLACE INTO prices VALUES (?,?,?,?,?)', (printer, float(mono), float(color), currency[:8], int(bool(unknown_color))))
    db.close()

def job_cost(job, price):
    if not price: return 0.0
    color = job['color'] if job['color'] is not None else (1 if price.get('unknown_color') else 0)
    return job['pages'] * (price['color'] if color else price['mono'])

def jobs(db, printer=None, since=None, until=None):
    q = 'SELECT printer, job_id, name, user, completed, pages, sheets, color, state FROM jobs WHERE state=9'
    args = []
    if printer: q += ' AND printer=?'; args.append(printer)
    if since is not None: q += ' AND completed>=?'; args.append(int(since))
    if until is not None: q += ' AND completed<?'; args.append(int(until))
    q += ' ORDER BY completed DESC'
    keys = ('printer', 'job_id', 'name', 'user', 'completed', 'pages', 'sheets', 'color', 'state')
    return [dict(zip(keys, r)) for r in db.execute(q, args)]

def bucket(ts, period):
    d = datetime.datetime.fromtimestamp(ts)
    return d.strftime('%Y-%m-%d' if period == 'day' else '%Y-%m' if period == 'month' else '%Y')

def last_buckets(period, n, now=None):
    d = datetime.datetime.fromtimestamp(now or time.time())
    out = []
    for i in range(n - 1, -1, -1):
        if period == 'day': out.append((d - datetime.timedelta(days=i)).strftime('%Y-%m-%d'))
        elif period == 'month':
            y, m = d.year, d.month - i
            while m <= 0: m += 12; y -= 1
            out.append('%04d-%02d' % (y, m))
        else: out.append(str(d.year - i))
    return out

def series(db, period='day', printer=None, n=None, now=None):
    n = n or {'day': 14, 'month': 12, 'year': 5}[period]
    labels = last_buckets(period, n, now)
    counts = dict.fromkeys(labels, 0)
    for j in jobs(db, printer):
        b = bucket(j['completed'], period)
        if b in counts: counts[b] += j['pages']
    return [(l, counts[l]) for l in labels]

def summary(db, period='month', printer=None, now=None):
    """Totals per printer for the current day / month / year."""
    label = last_buckets(period, 1, now)[0]; pr = prices(db); out = {}
    for j in jobs(db, printer):
        if bucket(j['completed'], period) != label: continue
        s = out.setdefault(j['printer'], {'jobs': 0, 'pages': 0, 'cost': 0.0, 'currency': (pr.get(j['printer']) or {}).get('currency', '')})
        s['jobs'] += 1; s['pages'] += j['pages']; s['cost'] += job_cost(j, pr.get(j['printer']))
    return label, out

def consumption(db, printer, db_jobs=None):
    """Per colour: first and last reading, drop in percent and the pages printed in between."""
    out = []
    for (key,) in db.execute('SELECT DISTINCT key FROM levels WHERE printer=? ORDER BY key', (printer,)):
        rows = db.execute('SELECT t, level FROM levels WHERE printer=? AND key=? ORDER BY t', (printer, key)).fetchall()
        if len(rows) < 1: continue
        (t0, l0), (t1, l1) = rows[0], rows[-1]
        # Refills/new cartridges make the level jump up: count only the drops.
        used = sum(max(0, a[1] - b[1]) for a, b in zip(rows, rows[1:]))
        pages = sum(j['pages'] for j in jobs(db, printer, t0, t1 + 1))
        out.append({'key': key, 'first': (t0, l0), 'last': (t1, l1), 'used': used, 'pages': pages})
    return out

def csv_safe(value):
    """Spreadsheet-képletként értelmezhető szöveg semlegesítése."""
    text = str(value)
    return "'" + text if text.lstrip()[:1] in ('=', '+', '-', '@') else text

def export_csv(path, rows, prices_map, tr=lambda s: s):
    with open(path, 'w', newline='', encoding='utf-8') as f:
        w = csv.writer(f, delimiter=';')
        w.writerow([tr('Dátum'), tr('Nyomtató'), tr('Dokumentum'), tr('Felhasználó'), tr('Oldal'), tr('Mód'), tr('Költség')])
        for j in rows:
            pr = prices_map.get(j['printer'])
            mode = tr('színes') if j['color'] == 1 else tr('fekete-fehér') if j['color'] == 0 else tr('ismeretlen')
            w.writerow([datetime.datetime.fromtimestamp(j['completed']).strftime('%Y-%m-%d %H:%M'),
                        csv_safe(j['printer']), csv_safe(j['name']), csv_safe(j['user']), j['pages'], mode,
                        ('%.2f' % job_cost(j, pr)).replace('.', ',') if pr else ''])

# ---------------------------------------------------------------- dialog

def open_stats(parent, lang='hu', printers=()):
    from PySide6 import QtWidgets as W, QtCore as C, QtGui as G
    tr = make_tr(lang)

    class Chart(W.QWidget):
        def __init__(self):
            super().__init__(); self.data = []; self.setMinimumHeight(170)
        def set_data(self, data): self.data = data; self.update()
        def paintEvent(self, event):
            p = G.QPainter(self); p.setRenderHint(G.QPainter.Antialiasing)
            r = self.rect().adjusted(8, 8, -8, -26)
            if not self.data: p.end(); return
            top = max(1, max(v for _, v in self.data)); n = len(self.data); w = r.width() / n
            p.setPen(G.QColor('#8193a6'))
            for i, (label, v) in enumerate(self.data):
                h = int(r.height() * v / top); x = int(r.left() + i * w + w * 0.15); bw = max(2, int(w * 0.7))
                p.fillRect(x, r.bottom() - h, bw, h, G.QColor('#31c9e8'))
                if v: p.drawText(C.QRect(x - 10, r.bottom() - h - 16, bw + 20, 14), C.Qt.AlignCenter, str(v))
                short = label[5:] if len(label) == 10 else label
                if n <= 14 or i % 2 == 0: p.drawText(C.QRect(int(r.left() + i * w), r.bottom() + 4, int(w), 18), C.Qt.AlignCenter, short)
            p.end()

    dlg = W.QDialog(parent); dlg.setWindowTitle('PantherPrint – ' + tr('Nyomtatási statisztika')); dlg.resize(820, 600)
    lay = W.QVBoxLayout(dlg)
    top = W.QHBoxLayout(); lay.addLayout(top)
    period = W.QComboBox()
    for code, label in (('day', tr('Napi')), ('month', tr('Havi')), ('year', tr('Éves'))): period.addItem(label, code)
    period.setCurrentIndex(1)
    who = W.QComboBox(); who.addItem(tr('Összes nyomtató'), '')
    top.addWidget(W.QLabel(tr('Időszak'))); top.addWidget(period); top.addWidget(W.QLabel(tr('Nyomtató'))); top.addWidget(who, 1)
    note = W.QLabel(tr('A statisztika a PantherPrint telepítésétől gyűlik; a CUPS a régebbi feladatokat nem őrzi meg.')); note.setWordWrap(True); lay.addWidget(note)
    chart = Chart(); lay.addWidget(chart)
    tabs = W.QTabWidget(); lay.addWidget(tabs, 1)
    def table(headers):
        t = W.QTableWidget(0, len(headers)); t.setHorizontalHeaderLabels(headers); t.setEditTriggers(W.QAbstractItemView.NoEditTriggers)
        t.horizontalHeader().setStretchLastSection(True); return t
    sum_t = table([tr('Nyomtató'), tr('Feladat'), tr('Oldal'), tr('Költség')])
    hist_t = table([tr('Dátum'), tr('Nyomtató'), tr('Dokumentum'), tr('Oldal'), tr('Költség')])
    ink_t = table([tr('Szín'), tr('Első mérés'), tr('Utolsó mérés'), tr('Fogyás'), tr('Oldal közben')])
    tabs.addTab(sum_t, tr('Összesítés')); tabs.addTab(hist_t, tr('Előzmények')); tabs.addTab(ink_t, tr('Kellékanyag-fogyás'))
    row = W.QHBoxLayout(); lay.addLayout(row)
    price_btn = W.QPushButton(tr('Árak beállítása…')); export_btn = W.QPushButton(tr('Exportálás CSV-be…')); close = W.QPushButton(tr('Bezárás'))
    row.addWidget(price_btn); row.addWidget(export_btn); row.addStretch(1); row.addWidget(close)

    def fill(t, rows):
        t.setRowCount(0)
        for values in rows:
            i = t.rowCount(); t.insertRow(i)
            for c, v in enumerate(values): t.setItem(i, c, W.QTableWidgetItem(str(v)))
        t.resizeColumnsToContents()

    def money(v, cur): return ('%.0f' % v if v >= 100 else '%.2f' % v) + ' ' + cur if cur else '–'

    def refresh(*a):
        try: collect_jobs()
        except Exception: pass   # CUPS unavailable: show what is logged
        db = connect()
        names = sorted(set(printers) | {r[0] for r in db.execute('SELECT DISTINCT printer FROM jobs')} | {r[0] for r in db.execute('SELECT DISTINCT printer FROM levels')})
        cur = who.currentData()
        who.blockSignals(True); who.clear(); who.addItem(tr('Összes nyomtató'), '')
        for n in names: who.addItem(n, n)
        who.setCurrentIndex(max(0, who.findData(cur))); who.blockSignals(False)
        p = who.currentData() or None; per = period.currentData()
        chart.set_data(series(db, per, p))
        label, s = summary(db, per, p)
        fill(sum_t, [(name + '  (' + label + ')', v['jobs'], v['pages'], money(v['cost'], v['currency'])) for name, v in sorted(s.items())] or [(tr('Nincs még adat.'), '', '', '')])
        pr = prices(db)
        hist = jobs(db, p)[:300]
        fill(hist_t, [(datetime.datetime.fromtimestamp(j['completed']).strftime('%Y-%m-%d %H:%M'), j['printer'], j['name'], j['pages'],
                       money(job_cost(j, pr.get(j['printer'])), (pr.get(j['printer']) or {}).get('currency', ''))) for j in hist])
        rows = []
        for name in ([p] if p else names):
            for c in consumption(db, name):
                rows.append(((name + ': ' if not p else '') + tr(KEY_NAMES.get(c['key'], c['key'])),
                             '%d%% (%s)' % (c['first'][1], datetime.date.fromtimestamp(c['first'][0])), '%d%% (%s)' % (c['last'][1], datetime.date.fromtimestamp(c['last'][0])),
                             '%d%%' % c['used'], c['pages']))
        fill(ink_t, rows)
        db.close()

    def edit_prices():
        p = who.currentData()
        if not p: W.QMessageBox.information(dlg, tr('Árak beállítása…'), tr('Nyomtató') + ': ?'); return
        db = connect(); cur = prices(db).get(p, {'mono': 0.0, 'color': 0.0, 'currency': 'Ft', 'unknown_color': False}); db.close()
        d = W.QDialog(dlg); d.setWindowTitle(tr('Árak beállítása…') + ' – ' + p); f = W.QFormLayout(d)
        mono = W.QDoubleSpinBox(); color = W.QDoubleSpinBox()
        for s_, v in ((mono, cur['mono']), (color, cur['color'])): s_.setDecimals(2); s_.setMaximum(100000); s_.setValue(v)
        currency = W.QLineEdit(cur['currency']); currency.setMaxLength(8)
        unknown = W.QComboBox(); unknown.addItem(tr('fekete-fehérnek számít'), False); unknown.addItem(tr('színesnek számít'), True); unknown.setCurrentIndex(1 if cur['unknown_color'] else 0)
        f.addRow(tr('Oldalár, fekete-fehér'), mono); f.addRow(tr('Oldalár, színes'), color); f.addRow(tr('Pénznem'), currency)
        f.addRow(tr('Ha nem derül ki, színes volt-e a nyomtatás'), unknown)
        tip = W.QLabel(tr('Tipp: az oldalár = patron vagy tinta ára ÷ a gyártó által megadott oldalszám.')); tip.setWordWrap(True); f.addRow(tip)
        bb = W.QDialogButtonBox(W.QDialogButtonBox.Ok | W.QDialogButtonBox.Cancel); bb.accepted.connect(d.accept); bb.rejected.connect(d.reject); f.addRow(bb)
        if d.exec() == W.QDialog.Accepted:
            set_price(p, mono.value(), color.value(), currency.text().strip() or 'Ft', unknown.currentData()); refresh()

    def export():
        path, _ = W.QFileDialog.getSaveFileName(dlg, tr('Exportálás CSV-be…'), str(Path.home() / ('PantherPrint-statisztika-' + time.strftime('%Y-%m-%d') + '.csv')), 'CSV (*.csv)')
        if not path: return
        if not path.lower().endswith('.csv'): path += '.csv'
        db = connect(); export_csv(path, jobs(db, who.currentData() or None), prices(db), tr); db.close()
        W.QMessageBox.information(dlg, tr('Nyomtatási statisztika'), tr('Mentve: ') + path)

    period.currentIndexChanged.connect(refresh); who.currentIndexChanged.connect(refresh)
    price_btn.clicked.connect(edit_prices); export_btn.clicked.connect(export); close.clicked.connect(dlg.accept)
    refresh(); dlg.exec()
