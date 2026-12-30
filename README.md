# PantherPrint

Graphical printer monitoring, maintenance and document scanning for Linux. PantherScan and document conversion are included. Supported output formats include PDF, DOCX, ODT, XLSX, ODS, TXT, RTF, PPTX and ODP, depending on the input and installed tools.

## Beta 38

- RPM requires the system printing capability on blackPantherOS.
- Debian package requires CUPS and the Qt 6 Python bindings.
- The Debian package has been built and structurally checked. Installation, printing and scanning on Debian still need hardware testing.
- The HP M1536dnf scanner I/O issue and unknown Epson ink levels remain under investigation.

## Packages

The `dist/` directory contains the Beta 38 RPM and its detached signature, and the Debian package. The DEB is not signed with the PantherPrint release key. Its SHA-256 is listed in `dist/SHA256SUMS`.

On Debian, install the downloaded package with:

```sh
sudo apt install ./pantherprint_0.5.0~beta.38-1_all.deb
```

## Build

```sh
python3 debian/build-deb.py --output /path/to/empty/output
```

The build script uses dpkg-deb when available and otherwise creates a standard Debian archive with Python. GitHub Actions also inspects the package with dpkg-deb. Debian source packaging files are in `debian/`.

For RPM, run `bash rpm-epites.sh` on a system with RPM build tools.

## Website

Open `docs/index.html` for the bilingual website preview. The **Publish website** GitHub Actions workflow deploys it to GitHub Pages when Pages is configured to use GitHub Actions. Run the workflow manually to publish.

## Developers

- Vaizer Ákos
- Ferenczi Gábor

## License

GPL-3.0. See the licenses under `usr/share/licenses/`. Bundled third-party components retain their respective licenses.
