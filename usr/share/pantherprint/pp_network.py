#!/usr/bin/env python3
"""PantherPrint read-only IPv4 and local mDNS diagnostic helpers.

No configuration is changed. No firewall rules are installed or disabled.
"""
import ipaddress
import json
import os
import shutil
import socket
import subprocess

EXCLUDED_PREFIXES = ('lo', 'docker', 'veth', 'virbr', 'br-', 'tun', 'tap', 'wg', 'tailscale', 'zt', 'podman')
IP_PATHS = ('/usr/sbin/ip', '/sbin/ip', '/usr/bin/ip', '/bin/ip')


def ip_binary():
    found = shutil.which('ip')
    if found:
        return found
    return next((p for p in IP_PATHS if os.path.isfile(p) and os.access(p, os.X_OK)), None)


def _allowed_device(name):
    return bool(name) and not name.startswith(EXCLUDED_PREFIXES)


def _local_ipv4_via_ioctl():
    """Linux fallback when iproute2 is missing/inaccessible on user PATH."""
    import fcntl
    import struct
    interfaces = []
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        for _, name in socket.if_nameindex():
            if not _allowed_device(name):
                continue
            req = struct.pack('256s', name.encode()[:15])
            try:
                addr = socket.inet_ntoa(fcntl.ioctl(sock.fileno(), 0x8915, req)[20:24])
                mask = socket.inet_ntoa(fcntl.ioctl(sock.fileno(), 0x891b, req)[20:24])
                prefix = ipaddress.IPv4Network('0.0.0.0/' + mask).prefixlen
            except (OSError, ValueError):
                continue
            interfaces.append({'ifname': name, 'operstate': 'UP', 'addr_info': [
                {'family': 'inet', 'scope': 'global', 'local': addr, 'prefixlen': prefix}
            ]})
    return interfaces


def ipv4_hosts_from_interfaces(interfaces, max_addresses=254):
    """Scan at most a local /24 slice; never expand a large/VPN network."""
    addresses = []
    for iface in interfaces:
        dev = iface.get('ifname', '')
        if iface.get('operstate') == 'DOWN' or not _allowed_device(dev):
            continue
        for item in iface.get('addr_info', []):
            if item.get('family') != 'inet' or item.get('scope') != 'global':
                continue
            addr = ipaddress.ip_address(item['local'])
            if not addr.is_private or addr.is_loopback or addr.is_link_local:
                continue
            net = ipaddress.ip_network(str(addr) + '/' + str(item['prefixlen']), strict=False)
            small = net if net.prefixlen > 24 else ipaddress.ip_network(str(addr) + '/24', strict=False)
            for host in small.hosts():
                if host != addr:
                    addresses.append(str(host))
    return list(dict.fromkeys(addresses))[:max_addresses]


def local_ipv4_candidates():
    """Return (addresses, diagnostic). Fail open to ioctl on ip failure."""
    diag = {'interfaces': 0, 'addresses': 0, 'method': None, 'ip_path': ip_binary(), 'errors': []}
    interfaces = []
    if diag['ip_path']:
        try:
            r = subprocess.run([diag['ip_path'], '-j', '-4', 'addr', 'show'], capture_output=True,
                               text=True, timeout=4, env=dict(os.environ, LC_ALL='C'))
            if r.returncode == 0:
                interfaces = json.loads(r.stdout)
                if not isinstance(interfaces, list):
                    raise ValueError('Unexpected ip JSON response')
                diag['method'] = 'iproute2'
            else:
                diag['errors'].append('ip parancs: ' + (r.stderr or str(r.returncode)).strip()[:250])
        except (OSError, ValueError, subprocess.SubprocessError) as exc:
            diag['errors'].append('ip lekérdezés: ' + str(exc)[:250])
    else:
        diag['errors'].append('Az ip parancs nem található; tartalék interfészlekérdezés.')
    if not interfaces:
        try:
            interfaces = _local_ipv4_via_ioctl()
            if interfaces:
                diag['method'] = 'ioctl'
        except (OSError, ValueError) as exc:
            diag['errors'].append('ioctl lekérdezés: ' + str(exc)[:250])
    diag['interfaces'] = len(interfaces)
    try:
        addresses = ipv4_hosts_from_interfaces(interfaces)
    except (ValueError, KeyError, TypeError) as exc:
        addresses = []
        diag['errors'].append('Hálózati címek feldolgozása: ' + str(exc)[:250])
    diag['addresses'] = len(addresses)
    if not addresses:
        diag['errors'].append('Nincs vizsgálható helyi privát IPv4-cím.')
    return addresses, diag


def mdns_diagnostics(announced_printers=None):
    """Read-only service checks; no claim that a firewall definitely blocks traffic."""
    browser = shutil.which('avahi-browse')
    result = {'avahi_browse': bool(browser), 'avahi_service': 'ismeretlen',
              'shorewall': 'ismeretlen', 'mdns_announced_printers': announced_printers,
              'firewall_block_confirmed': False, 'suggestions': []}
    if announced_printers is None and browser:
        try:
            probe = subprocess.run([browser, '-prt', '_ipp._tcp'],
                                   capture_output=True, text=True, timeout=4)
            if probe.returncode == 0:
                result['mdns_announced_printers'] = len([line for line in probe.stdout.splitlines()
                                                           if line.startswith('=;')])
        except (OSError, subprocess.SubprocessError):
            pass
    systemctl = shutil.which('systemctl')
    if systemctl:
        for service, key in [('avahi-daemon', 'avahi_service'), ('shorewall', 'shorewall')]:
            try:
                p = subprocess.run([systemctl, 'is-active', service], capture_output=True,
                                   text=True, timeout=2)
                status = (p.stdout or '').strip()
                if status in ('active', 'inactive', 'failed', 'activating', 'deactivating'):
                    result[key] = status
            except (OSError, subprocess.SubprocessError):
                pass
    if not result['avahi_browse']:
        result['suggestions'].append('Az avahi-browse nem található; ellenőrizd az Avahi telepítését.')
    elif result['mdns_announced_printers'] == 0:
        result['suggestions'].append('Nincs mDNS nyomtatóhirdetés. Ez önmagában nem igazolja a hálózati vagy tűzfalhibát.')
    if result['avahi_service'] in ('inactive', 'failed'):
        result['suggestions'].append('Az Avahi szolgáltatás nem aktív; ellenőrizd a szolgáltatást.')
    if result['shorewall'] == 'failed':
        result['suggestions'].append('A Shorewall szolgáltatás állapota: failed. Ellenőrizd a szolgáltatásnaplót. Ez nem igazolja az mDNS-forgalom blokkolását.')
    if result['shorewall'] == 'active' and result['mdns_announced_printers'] == 0:
        result['suggestions'].append('Shorewall aktív. Az mDNS UDP 5353 forgalom szabályait rendszergazda ellenőrizheti; blokkolás nem igazolt. A tűzfalat ne kapcsold ki.')
    return result


PRINTER_DNSSD_TYPES = frozenset(('_ipp._tcp', '_ipps._tcp', '_pdl-datastream._tcp', '_printer._tcp'))


def parse_avahi_printer_services(output):
    """One avahi-browse -artp response -> resolved IPv4 printer name/host maps.

    Other mDNS service types are ignored, including HTTP/Samba adverts.
    No live network or filesystem operations are performed in this parser.
    """
    import re
    ipv4 = re.compile(r'^\d{1,3}(?:\.\d{1,3}){3}$')
    names, hosts = {}, {}
    count = 0
    for line in output.splitlines():
        fields = re.split(r'(?<!\\);', line)
        if (len(fields) < 9 or fields[0] != '=' or fields[2] != 'IPv4'
                or fields[4] not in PRINTER_DNSSD_TYPES or not ipv4.fullmatch(fields[7])):
            continue
        try:
            ipaddress.IPv4Address(fields[7])
        except ipaddress.AddressValueError:
            continue
        name = re.sub(r'\\(\d{3})', lambda m: chr(int(m.group(1))), fields[3]).replace('\\;', ';')
        names.setdefault(name, fields[7])
        hosts.setdefault(fields[6].strip().lower().rstrip('.'), fields[7])
        count += 1
    return {'names': names, 'hosts': hosts, 'announcements': count}


def is_local_shared_dnssd(uri, hostname, installed_queues=()):
    """Ignore re-announcements of this PC's own queues (including virtual PDFs)."""
    from urllib.parse import unquote, urlsplit
    if not uri.startswith('dnssd://'):
        return False
    service = unquote(urlsplit(uri).netloc).split('._', 1)[0].strip().lower()
    name = service.split(' @ ', 1)
    local = {hostname.lower(), hostname.split('.', 1)[0].lower()}
    if len(name) == 2 and name[1].strip().rstrip('.').split('.', 1)[0] in local:
        return True
    return False
