Name:           pantherprint
Version:        0.5.0
Release:        0.beta.38
Summary:        Nyomtató- és szkennerkezelés
License:        GPL-3.0-only
BuildArch:      noarch
Source0:        PantherPrint-kozos-beta38.tar.gz
AutoReqProv:    no
Requires:       python3
Requires:       python3-pyside6-core
Requires:       python3-pyside6-gui
Requires:       python3-pyside6-widgets
Requires:       python3-pyside6-svg
Requires:       python3-cups
Requires:       python3-pillow
Requires:       printing-system
Requires:       cups-common
Requires:       /usr/bin/pkcon
Requires:       polkit
Requires:       /usr/bin/pkexec
Requires:       rpm
Requires:       gnupg2

%global __brp_python_bytecompile %{nil}

%description
PantherPrint és PantherScan közös forrásból, grafikus kiegészítőtelepítéssel.

%prep
%setup -q -n PantherPrint-kozos-beta38

%build

%install
mkdir -p %{buildroot}
cp -a usr %{buildroot}/

%files
/usr/libexec/pantherprint/pp-queue-helper
/usr/libexec/pantherprint/pp-install-helper
/usr/libexec/pantherprint/pp-component-install-helper
/usr/bin/pantherprint
/usr/share/pantherprint
/usr/share/pantherscan
/usr/share/applications/pantherprint.desktop
/usr/share/icons/hicolor/512x512/apps/pantherprint.png
/usr/share/icons/hicolor/512x512/apps/pantherscan.png
/usr/share/doc/pantherprint
/usr/share/doc/pantherscan
/usr/share/licenses/pantherprint
/usr/share/licenses/pantherscan
