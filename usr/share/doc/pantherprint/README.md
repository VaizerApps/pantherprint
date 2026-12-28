PantherPrint 0.5.0 Beta 14

Printer monitoring and maintenance for blackPanther OS. User interface in Hungarian, English, German and French (automatic from the system language, or chosen in Settings).

- HP (HPLIP, LEDM and CDM, USB and network): ink levels, cleaning, alignment, reports.
- Canon: ink levels over USB (needs python3-libusb1) or from CUPS.
- Kyocera: toner levels from CUPS marker data.
- Any other brand (Brother, Epson, Xerox, Lexmark, Samsung, Ricoh, ...): ink/toner levels via standard IPP/CUPS marker attributes. Read live from the printer with ipptool when it is reachable over IPP, otherwise from the values CUPS stored during the last job. Head cleaning appears only when the printer driver lists the CUPS "Clean" command (e.g. Gutenprint).

Printer drivers are not bundled: they are system packages. Free driver packages are listed as weak dependencies (Recommends) and are installed with PantherPrint when the distribution provides them. Most printers from the last decade print without a driver (IPP Everywhere / AirPrint).

Kyocera and generic maintenance beyond head cleaning is not supported. Canon maintenance is not supported.

Developers: Vaizer Ákos, Ferenczi Gábor

PantherScan is integrated into the PantherPrint main window.
