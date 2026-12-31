# SPDX-License-Identifier: GPL-3.0-or-later
# GitHub Release update checker with strict HTTPS CA bundle handling for Decky Loader.
import json
import os
import re

UPDATE_INTERVAL = 6 * 60 * 60
UPDATE_MANUAL_COOLDOWN = 10

def normalize_repository(value):
    if not isinstance(value, str): return None
    value = value.strip()
    if value.startswith('https://github.com/'): value = value[len('https://github.com/'):]
    value = value.rstrip('/')
    if value.endswith('.git'): value = value[:-4]
    if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9-]{0,38}/[A-Za-z0-9_.-]{1,100}', value): return None
    if value.split('/')[1] in ('.', '..'): return None
    return value

def version_tuple(value):
    if not isinstance(value, str): return None
    m = re.fullmatch(r'v?(0|[1-9][0-9]{0,5})\.(0|[1-9][0-9]{0,5})\.(0|[1-9][0-9]{0,5})', value)
    return tuple(map(int, m.groups())) if m else None

def load_update_repository(path, manifest):
    # A distributed package with a publisher repository always takes precedence.
    official = normalize_repository(manifest.get('update_repository'))
    if official: return official, True
    try:
        data = json.loads(path.read_text())
        return normalize_repository(data.get('repository')) or '', False
    except (OSError, ValueError, AttributeError): return '', False

def release_result(repository, installed, payload):
    if not isinstance(payload, dict) or payload.get('draft') is not False or payload.get('prerelease') is not False:
        raise ValueError('GitHub no devolvió una Release estable.')
    tag = payload.get('tag_name')
    remote = version_tuple(tag)
    local = version_tuple(installed)
    if remote is None or local is None: raise ValueError('La versión debe usar una etiqueta vX.Y.Z.')
    latest = '.'.join(map(str, remote))
    available = remote > local
    # Build only an HTTPS link to the configured repository, never an arbitrary URL
    # from a remote response. No archive is downloaded or executed by the plugin.
    url = 'https://github.com/' + repository + '/releases/tag/' + tag
    assets = payload.get('assets')
    has_zip = any(isinstance(a, dict) and isinstance(a.get('name'), str) and a['name'].lower().endswith('.zip') for a in assets) if isinstance(assets, list) else False
    if available:
        msg = 'Nueva versión disponible: ' + latest
        if not has_zip: msg += ' (la Release no contiene un ZIP adjunto).'
    elif remote == local: msg = 'Estás usando la última versión.'
    else: msg = 'Tu versión es más reciente que la publicada.'
    return {'state': 'available' if available else 'current', 'latest': latest, 'release_url': url, 'has_zip': has_zip, 'message': msg}

def fetch_latest_release(repository, installed):
    # Optional HTTPS feature; importing network modules here keeps the audio
    # backend independent of SSL support in a given Decky Python runtime.
    import ssl
    import urllib.request
    import urllib.error
    class NoUpdateRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, req, fp, code, msg, headers, newurl):
            return None
    if normalize_repository(repository) != repository or not repository: raise ValueError('Repositorio inválido.')
    url = 'https://api.github.com/repos/' + repository + '/releases/latest'
    req = urllib.request.Request(url, headers={'Accept': 'application/vnd.github+json', 'User-Agent': 'NexusDeck/' + installed})
    ctx = ssl.create_default_context()
    for ca in ('/etc/ssl/certs/ca-certificates.crt', '/etc/ssl/cert.pem'):
        if os.path.isfile(ca):
            try: ctx.load_verify_locations(cafile=ca)
            except OSError: pass
            break
    else:
        try:
            import certifi
            ctx.load_verify_locations(cafile=certifi.where())
        except Exception:
            pass
    opener = urllib.request.build_opener(NoUpdateRedirect(), urllib.request.HTTPSHandler(context=ctx))
    try:
        with opener.open(req, timeout=8) as response:
            raw = response.read(1024 * 1024 + 1)
        if len(raw) > 1024 * 1024: raise ValueError('Respuesta de GitHub demasiado grande.')
        return release_result(repository, installed, json.loads(raw))
    except urllib.error.HTTPError as e:
        if e.code == 404: raise RuntimeError('No hay una Release pública disponible o el repositorio no existe.') from e
        if e.code in (403, 429): raise RuntimeError('GitHub limitó las consultas. Intenta más tarde.') from e
        raise RuntimeError('GitHub devolvió error ' + str(e.code) + '.') from e
    except (urllib.error.URLError, TimeoutError) as e:
        raise RuntimeError('No se pudo conectar a GitHub. Comprueba la conexión.') from e
