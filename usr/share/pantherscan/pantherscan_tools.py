# PantherScan – PDF tools, OCR and scanner diagnostics (no Qt; the windows are in pantherscan.py)
# PDF: qpdf (merge, split, pages, rotate, watermark, password), poppler (PDF -> image), ghostscript (compress).
# OCR: tesseract, offline. Diagnostics: SANE, mDNS (eSCL), USB devices, with advice per manufacturer.
# License: GPL-3.0-only
import os, re, shutil, subprocess, tempfile
from pathlib import Path

class ToolError(Exception):
    pass

PAGES_RE = re.compile(r'\s*(?:\d+(?:-(?:\d+|z))?|z)(?:\s*,\s*(?:\d+(?:-(?:\d+|z))?|z))*\s*')

def have(tool):
    return shutil.which(tool) is not None

def _abs(p):
    # Absolute paths: a file name starting with "-" can never be read as an option.
    return str(Path(p).resolve())

def run(args, timeout=900, ok_codes=(0,)):
    try:
        r = subprocess.run(args, capture_output=True, text=True, errors='replace', timeout=timeout, env=dict(os.environ, LC_ALL='C'))
    except FileNotFoundError:
        raise ToolError('missing: ' + args[0])
    except subprocess.TimeoutExpired:
        raise ToolError('timeout: ' + args[0])
    if r.returncode not in ok_codes:
        raise ToolError((r.stderr or r.stdout).strip()[-400:] or '%s: %d' % (args[0], r.returncode))
    return r.stdout

def qpdf(args):
    return run(['qpdf'] + args, ok_codes=(0, 3))   # 3 = finished with warnings

def page_count(pdf):
    return int(qpdf(['--show-npages', _abs(pdf)]).strip())

def check_pages(spec):
    if not spec or not PAGES_RE.fullmatch(spec): raise ToolError('pages')
    return re.sub(r'\s+', '', spec)

def expand_pages(spec, n):
    if len(spec) > 65536: raise ToolError('page selection too long')
    out = []
    for part in check_pages(spec).split(','):
        a, sep, b = part.partition('-')
        a = n if a == 'z' else int(a); b = a if not sep else (n if b == 'z' else int(b))
        if a <= b:
            first, last, step = max(1, a), min(n, b), 1
            count = max(0, last-first+1)
        else:
            first, last, step = min(n, a), max(1, b), -1
            count = max(0, first-last+1)
        if len(out) + count > 100000: raise ToolError('too many selected pages')
        if count: out.extend(range(first, last+step, step))
    return out

def merge(inputs, out):
    if len(inputs) < 1: raise ToolError('no input')
    qpdf(['--empty', '--pages'] + [_abs(p) for p in inputs] + ['--', _abs(out)])
    return [out]

def split(pdf, outdir):
    stem = re.sub(r'[^\w.-]+', '_', Path(pdf).stem, flags=re.U) or 'page'
    n = page_count(pdf); width = len(str(n))
    pattern = str(Path(outdir).resolve() / (stem + '-%d.pdf'))
    qpdf(['--split-pages', _abs(pdf), pattern])
    return sorted(Path(outdir).glob(stem + '-*.pdf'))

def keep_pages(pdf, pages, out):
    """New PDF with exactly these pages in this order (1-based list)."""
    if not pages: raise ToolError('no pages left')
    qpdf(['--empty', '--pages', _abs(pdf), ','.join(map(str, pages)), '--', _abs(out)])
    return [out]

def delete_pages(pdf, spec, out):
    n = page_count(pdf); drop = set(expand_pages(spec, n))
    return keep_pages(pdf, [p for p in range(1, n + 1) if p not in drop], out)

def reorder_pages(pdf, spec, out):
    return keep_pages(pdf, expand_pages(spec, page_count(pdf)), out)

def rotate(pdf, angle, spec, out):
    if angle not in (90, 180, 270): raise ToolError('angle')
    qpdf([_abs(pdf), _abs(out), '--rotate=+%d:%s' % (angle, check_pages(spec or '1-z'))])
    return [out]

def compress(pdf, out, level='ebook'):
    if level not in ('screen', 'ebook', 'printer'): raise ToolError('level')
    if have('gs'):
        run(['gs', '-q', '-dSAFER', '-dBATCH', '-dNOPAUSE', '-sDEVICE=pdfwrite', '-dCompatibilityLevel=1.5', '-dPDFSETTINGS=/' + level,
             '-sOutputFile=' + _abs(out), _abs(pdf)])
    else:   # lossless fallback
        qpdf(['--object-streams=generate', '--compress-streams=y', '--recompress-flate', _abs(pdf), _abs(out)])
    return [out]

def pdf_to_images(pdf, outdir, fmt='png', dpi=150):
    if fmt not in ('png', 'jpeg') or not 30 <= int(dpi) <= 1200: raise ToolError('format')
    stem = re.sub(r'[^\w.-]+', '_', Path(pdf).stem, flags=re.U) or 'page'
    run(['pdftoppm', '-' + fmt, '-r', str(int(dpi)), _abs(pdf), str(Path(outdir).resolve() / stem)])
    return sorted(Path(outdir).glob(stem + '-*.' + ('jpg' if fmt == 'jpeg' else 'png')))

def overlay(pdf, stamp_pdf, out):
    """Put STAMP_PDF (one page, e.g. a watermark) on every page."""
    qpdf([_abs(pdf), '--overlay', _abs(stamp_pdf), '--repeat=1', '--', _abs(out)])
    return [out]

def encrypt(pdf, out, password):
    """AES-256 password. The password goes through a private argument file, never the command line."""
    if not password: raise ToolError('password')
    with tempfile.TemporaryDirectory(prefix='pantherscan-') as tmp:
        os.chmod(tmp, 0o700)
        argfile = Path(tmp) / 'args'
        fd = os.open(argfile, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, 'w') as f:
            f.write('\n'.join([_abs(pdf), _abs(out), '--encrypt', password, password, '256', '--']) + '\n')
        qpdf(['@' + str(argfile)])
    return [out]

# ---------------------------------------------------------------- OCR

def ocr_languages():
    if not have('tesseract'): return []
    try: out = run(['tesseract', '--list-langs'], 30)
    except ToolError: return []
    return [l.strip() for l in out.splitlines()[1:] if re.fullmatch(r'[a-z_]{3,12}', l.strip())]

def pick_languages(available, ui_lang='hu'):
    """Hungarian and English when installed, plus the interface language."""
    want = ['hun', 'eng', {'de': 'deu', 'fr': 'fra'}.get(ui_lang, '')]
    chosen = [l for l in dict.fromkeys(want) if l and l in available]
    return '+'.join(chosen or available[:1])

def ocr_images(images, langs, dpi, out_pdf=None, out_txt=None, progress=None, cancelled=lambda: False):
    """Searchable PDF and/or plain text from page images, page by page with tesseract."""
    if not have('tesseract'): raise ToolError('missing: tesseract')
    if not re.fullmatch(r'[a-z_]+(\+[a-z_]+)*', langs or ''): raise ToolError('language')
    texts = []; parts = []
    # dpi=None: every image carries its own resolution (pages scanned at different settings).
    dpi_args = ['--dpi', str(int(dpi))] if dpi else []
    with tempfile.TemporaryDirectory(prefix='pantherscan-ocr-') as tmp:
        for i, img in enumerate(images, 1):
            if cancelled(): raise ToolError('cancelled')
            if progress: progress(i, len(images))
            base = str(Path(tmp) / ('p%04d' % i))
            if out_pdf:
                run(['tesseract', _abs(img), base, '-l', langs] + dpi_args + ['pdf'])
                parts.append(base + '.pdf')
            if out_txt:
                texts.append(run(['tesseract', _abs(img), 'stdout', '-l', langs] + dpi_args))
        if out_pdf: merge(parts, out_pdf)
    if out_txt:
        Path(out_txt).write_text('\n\f\n'.join(t.rstrip() for t in texts) + '\n', encoding='utf-8')
    return [p for p in (out_pdf, out_txt) if p]

# ---------------------------------------------------------------- scanner diagnostics

USB_VENDORS = {'03f0': 'HP', '04a9': 'Canon', '04b8': 'Epson', '04f9': 'Brother', '0482': 'Kyocera', '04e8': 'Samsung',
               '0924': 'Xerox', '043d': 'Lexmark', '05ca': 'Ricoh', '04da': 'Panasonic', '04c5': 'Fujitsu', '1083': 'Canon DR', '07b3': 'Plustek', '055f': 'Mustek'}
# Manufacturer -> (Hungarian advice key, SANE backends that usually handle it)
VENDOR_ADVICE = {
    'HP': ('A HP-szkennereket a HPLIP „hpaio” illesztője kezeli (hplip és lib64sane-hpaio1 csomag).', ('hpaio', 'escl', 'airscan')),
    'Canon': ('A legtöbb Canon-szkennert a SANE „pixma” illesztője kezeli (sane-backends csomag).', ('pixma', 'canon_lide70', 'canon630u', 'airscan', 'escl')),
    'Epson': ('Epson-szkennerekhez az Epson Scan 2 (epsonscan2) vagy a régebbi Image Scan (iscan) kell; sok típust a SANE „epson2”/„epsonds” illesztője is kezel.', ('epson2', 'epsonds', 'epkowa', 'epsonscan2', 'airscan', 'escl')),
    'Brother': ('Brother-szkennerekhez a Brother saját illesztője kell (típustól függően brscan4 vagy brscan5) a Brother támogatási oldaláról. Az újabb hálózati típusok illesztő nélkül, eSCL-en is működnek.', ('brother4', 'brother5', 'brother3', 'brother2', 'airscan', 'escl')),
    'Samsung': ('Samsung és Xerox multifunkciós készülékeket a SANE „xerox_mfp” illesztője kezeli.', ('xerox_mfp', 'airscan', 'escl')),
    'Xerox': ('Samsung és Xerox multifunkciós készülékeket a SANE „xerox_mfp” illesztője kezeli.', ('xerox_mfp', 'airscan', 'escl')),
    'Kyocera': ('Kyocera-szkennerekhez a Kyocera saját Linux-illesztője kell, vagy hálózaton az eSCL (ha a készülék támogatja).', ('kyocera', 'airscan', 'escl')),
}

def usb_devices(root='/sys/bus/usb/devices'):
    out = []
    for vid in Path(root).glob('*/idVendor'):
        d = vid.parent
        try:
            v = vid.read_text().strip().lower()
            if v not in USB_VENDORS: continue
            p = (d / 'idProduct').read_text().strip().lower() if (d / 'idProduct').exists() else ''
            name = (d / 'product').read_text().strip() if (d / 'product').exists() else ''
            classes = {f.read_text().strip() for f in d.parent.glob(d.name + ':*/bInterfaceClass')}
            out.append({'vendor': USB_VENDORS[v], 'id': v + ':' + p, 'name': name, 'printer': '07' in classes, 'vendor_specific': 'ff' in classes})
        except OSError:
            continue
    return out

def sane_backends(confdir='/etc/sane.d'):
    enabled = []
    files = [Path(confdir) / 'dll.conf'] + sorted((Path(confdir) / 'dll.d').glob('*'))
    for f in files:
        try:
            for line in f.read_text(errors='replace').splitlines():
                line = line.strip()
                if line and not line.startswith('#'): enabled.append(line.split()[0])
        except OSError:
            pass
    return enabled

def diagnose(sane_list=None, escl_list=None, usb=None, backends=None, tr=lambda s: s):
    """Findings for the diagnostics window: [(severity, Hungarian text, detail)]."""
    usb = usb_devices() if usb is None else usb
    backends = sane_backends() if backends is None else backends
    sane_list = sane_list or []; escl_list = escl_list or []
    findings = []
    if not have('scanimage'):
        findings.append(('error', tr('A SANE (sane-backends csomag) nincs telepítve, ezért USB-s szkennereket nem lehet használni.'), ''))
    seen_names = ' '.join((d.get('name', '') + ' ' + d.get('dev', '')).lower() for d in sane_list + escl_list)
    for dev in usb:
        vendor = dev['vendor']
        if vendor.lower().split()[0] in seen_names: continue
        advice, wanted = VENDOR_ADVICE.get(vendor, ('', ()))
        enabled = [b for b in wanted if b in backends]
        detail = dev['id'] + (' ' + dev['name'] if dev['name'] else '')
        if wanted and not enabled:
            findings.append(('warning', tr('Csatlakoztatott {v}-készülék, de nincs hozzá engedélyezett szkennerillesztő.').replace('{v}', vendor), detail + '\n' + tr(advice)))
        elif wanted:
            findings.append(('warning', tr('Csatlakoztatott {v}-készülék, de a SANE nem látja szkennerként.').replace('{v}', vendor), detail + '\n' + tr(advice) + '\n' +
                             tr('Ha az illesztő fent van, jogosultsági gond is lehet: húzd ki és dugd vissza a kábelt, vagy jelentkezz ki és be.')))
        else:
            findings.append(('info', tr('Csatlakoztatott {v}-készülék.').replace('{v}', vendor), detail))
    if not sane_list and not escl_list and not usb:
        findings.append(('warning', tr('Nem található szkenner. Hálózati készüléknél ellenőrizd, hogy be van-e kapcsolva és ugyanazon a hálózaton van-e; a címet kézzel is megadhatod.'), ''))
    if escl_list or sane_list:
        findings.append(('ok', tr('Elérhető szkennerek: ') + str(len(escl_list) + len(sane_list)), '\n'.join(d.get('name', '') for d in escl_list + sane_list)))
    return findings

def diagnostic_report(findings, extra):
    lines = ['PantherScan – diagnosztika', '']
    for sev, text, detail in findings:
        lines.append('[' + sev + '] ' + text)
        if detail: lines.append('    ' + detail.replace('\n', '\n    '))
    lines += ['', '=== SANE ===', 'scanimage: ' + (shutil.which('scanimage') or '-'), 'backends: ' + ', '.join(extra.get('backends', []))]
    lines += ['', '=== Devices ==='] + [str(d) for d in extra.get('devices', [])]
    lines += ['', '=== USB ==='] + [str(d) for d in extra.get('usb', [])]
    return '\n'.join(lines)
