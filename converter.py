"""SVG conversion. Call render() on a worker thread."""
import os
import shlex
import shutil
import subprocess
import tempfile
import threading

_online_lock = threading.Lock()


def executable(name):
    # macOS GUI applications often inherit a minimal PATH.
    paths = [os.environ.get('PATH', os.defpath)]
    if os.name == 'posix':
        paths.extend(['/opt/homebrew/bin', '/usr/local/bin', os.path.expanduser('~/.cargo/bin')])
    result = shutil.which(os.path.expanduser(name), path=os.pathsep.join(paths))
    if not result:
        raise ValueError(
            'Cannot find {}. Install it or choose another offline converter.'.format(name))
    return result


def run_local(source, target, settings, converters):
    engine = settings.get('offline', {}).get('engine', 'resvg')
    if engine not in converters:
        raise ValueError('Unknown offline converter: {}'.format(engine))
    # Tokenize before substitution. File names are always single literal arguments.
    parts = shlex.split(converters[engine])
    args = [executable(parts[0])]
    args.extend(part.format(name=source, out=target, dpi=settings.get('dpi', 96))
                for part in parts[1:])
    proc = subprocess.Popen(args, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                            stderr=subprocess.PIPE,
                            creationflags=0x08000000 if os.name == 'nt' else 0)
    try:
        diagnostic = proc.communicate(timeout=30)[1]
    except subprocess.TimeoutExpired:
        proc.kill()
        proc.communicate()
        raise ValueError('{} timed out after 30 seconds'.format(engine))
    if proc.returncode:
        detail = diagnostic.decode('utf-8', 'replace').strip()
        raise ValueError('{} failed ({}): {}'.format(engine, proc.returncode, detail[:500]))


def render(source, settings, converters):
    with tempfile.TemporaryDirectory(prefix='svg-viewer-') as directory:
        target = os.path.join(directory, 'output.png')
        if settings.get('force_offline_mode', True):
            run_local(source, target, settings, converters)
        else:
            # The CloudConvert client stores credentials globally.
            with _online_lock:
                from .packages.online import OnlineConverter
                OnlineConverter(settings).convert_online(source, target)
        if not os.path.isfile(target):
            raise ValueError('Converter did not produce a PNG')
        with open(target, 'rb') as result:
            png = result.read()
        if not png.startswith(b'\x89PNG\r\n\x1a\n') or not png.endswith(b'IEND\xaeB`\x82'):
            raise ValueError('Converter returned an incomplete or invalid PNG')
        return png
