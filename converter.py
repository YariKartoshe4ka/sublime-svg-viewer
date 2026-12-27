"""SVG conversion. Call render() on a worker thread."""
import base64
import os
import shlex
import shutil
import struct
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


def run_local(source, target, settings, converters, content):
    engine = settings.get('offline', {}).get('engine', 'resvg')
    if engine not in converters:
        raise ValueError('Unknown offline converter: {}'.format(engine))
    # Tokenize before substitution. File names are always single literal arguments.
    parts = shlex.split(converters[engine])
    args = [executable(parts[0])]
    args.extend(part.format(name=source, out=target, dpi=settings.get('dpi', 96))
                for part in parts[1:])
    if content is not None:
        args = [args[0], '--dpi', str(settings.get('dpi', 96)), '--resources-dir',
                os.path.dirname(source), '-', target]
    if engine == 'resvg' and settings.get('scale', 1) != 1:
        args[1:1] = ['--zoom', str(settings['scale'])]
    stdin = subprocess.PIPE if content is not None else subprocess.DEVNULL
    proc = subprocess.Popen(args, stdin=stdin, stdout=subprocess.DEVNULL,
                            stderr=subprocess.PIPE,
                            creationflags=0x08000000 if os.name == 'nt' else 0)
    try:
        diagnostic = proc.communicate(input=content, timeout=30)[1]
    except subprocess.TimeoutExpired:
        proc.kill()
        proc.communicate()
        raise ValueError('{} timed out after 30 seconds'.format(engine))
    if proc.returncode:
        detail = diagnostic.decode('utf-8', 'replace').strip()
        raise ValueError('{} failed ({}): {}'.format(engine, proc.returncode, detail[:500]))


def render(source, settings, converters, content=None):
    with tempfile.TemporaryDirectory(prefix='svg-viewer-') as directory:
        target = os.path.join(directory, 'output.png')
        if settings.get('force_offline_mode', True):
            engine = settings.get('offline', {}).get('engine', 'resvg')
            if content is not None and engine != 'resvg':
                raise ValueError('Save the SVG first or use resvg for unsaved previews')
            run_local(source, target, settings, converters, content)
        else:
            if content is not None:
                raise ValueError('Save the SVG before online conversion')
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


def checkerboard(png, source, settings, converters):
    """Composite only the preview, at the exact pixel dimensions of the rendered PNG."""
    width, height = struct.unpack('>II', png[16:24])
    density = settings.get('density', 1)
    # minihtml lacks CSS background images. Let resvg blend transparency, including
    # antialiased edges, without parsing or changing the user's SVG.
    wrapper = """<svg xmlns="http://www.w3.org/2000/svg"
        xmlns:xlink="http://www.w3.org/1999/xlink" width="{w}" height="{h}">
        <defs><pattern id="checks" patternUnits="userSpaceOnUse" width="16" height="16"
                       patternTransform="scale({density})">
            <rect width="16" height="16" fill="white"/>
            <path fill="#e6e6e6" d="M0 0h8v8H0zM8 8h8v8H8z"/>
        </pattern></defs>
        <rect width="{w}" height="{h}" fill="url(#checks)"/>
        <image width="{w}" height="{h}" xlink:href="data:image/png;base64,{data}"/>
    </svg>""".format(w=width, h=height, density=density, data=base64.b64encode(png).decode('ascii'))
    return render(source, dict(settings, scale=1), converters, wrapper.encode('ascii'))
