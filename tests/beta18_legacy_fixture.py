# Beta 18 RPM updater parser, preserved for compatibility tests.
import re
UPDATE_VERSION = "0.5.0-beta.18"

def update_version_key(value):
    m = re.fullmatch('(\\d{1,6})\\.(\\d{1,6})\\.(\\d{1,6})(?:-beta\\.(\\d{1,6}))?', value)
    if not m:
        raise ValueError('version')
    return tuple(map(int, m.groups()[:3])) + (int(m[4]) if m[4] else 1000000,)

def update_manifest(data):
    if not isinstance(data, dict) or data.get('schema') != 1 or data.get('channel') != 'beta' or (type(data.get('available')) is not bool):
        raise ValueError('manifest')
    version = data['version']
    newer = update_version_key(version) > update_version_key(UPDATE_VERSION)
    package = data.get('package')
    if package is not None and (not (isinstance(package, dict) and package.get('test_only') is True)):
        if not isinstance(package, dict):
            raise ValueError('manifest')
        for field in ('id', 'signature_id'):
            if not isinstance(package.get(field), str) or not re.fullmatch('[A-Za-z0-9_-]{10,150}', package[field]):
                raise ValueError('manifest')
        if type(package.get('size')) is not int or not 0 < package['size'] <= 100 * 1024 * 1024:
            raise ValueError('manifest')
        if not isinstance(package.get('sha256'), str) or not re.fullmatch('[a-f0-9]{64}', package['sha256']):
            raise ValueError('manifest')
        expected = 'pantherprint-' + version.replace('-beta.', '-0.beta.') + '.noarch.rpm'
        if package.get('filename') != expected:
            raise ValueError('manifest')
    else:
        package = None
    return {'version': version, 'newer': newer and data['available'], 'changelog': str(data.get('changelog', ''))[:4000], 'package': package}
