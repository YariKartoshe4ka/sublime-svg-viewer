import base64
import os
import struct
import tempfile
from json import loads
from threading import Thread

import sublime
import sublime_plugin

from .converter import checkerboard, render


def plugin_loaded():
    """ Loads plugin and creates all necessary objects """

    # Getting directory where current script is stored
    base_dir = os.path.dirname(os.path.abspath(__file__))

    global settings, converters

    # Loading configurations
    settings = sublime.load_settings('svg-viewer.sublime-settings')

    with open(os.path.join(base_dir, 'converters.json'), encoding='utf-8') as file:
        converters = loads(file.read())

    try:
        converters.update(loads(sublime.load_resource('Packages/User/converters.json')))
    except Exception:
        pass

    for window in sublime.windows():
        if not hasattr(window, 'new_html_sheet'):
            continue
        for sheet in window.sheets():
            tab = sheet.view()
            name = (tab.settings().get('svg_viewer_path') if tab else
                    window.settings().get(source_key(sheet)))
            if name and sheet.name() == os.path.basename(name) + ' (Preview)':
                preview = Preview(window, name)
                previews[preview.key] = preview
                preview.sheet = sheet
                if tab:
                    preview.zoom = tab.settings().get('svg_viewer_zoom', 100)
                if settings.get('force_offline_mode', True):
                    preview.refresh(window.find_open_file(name))


ZOOMS = (25, 50, 75, 100, 150, 200, 300, 500, 800, 1000)


def local_resvg():
    return (settings.get('force_offline_mode', True)
            and settings.get('offline', {}).get('engine', 'resvg') == 'resvg')


def source_key(sheet):
    return 'svg_viewer_source_' + str(sheet.id())


def is_svg(name):
    return bool(name and name.lower().endswith(tuple(
        ext.lower() for ext in settings.get('extensions', ['.svg']))))


def convert(name, content, callback, zoom=100, density=1):
    options = {key: settings.get(key, default) for key, default in (
        ('force_offline_mode', True), ('offline', {}), ('online', {}), ('dpi', 96))}

    if local_resvg():
        options.update(scale=zoom * density / 100, density=density)

    checks = (hasattr(sublime.Window, 'new_html_sheet') and settings.get('checkerboard', True)
              and options['force_offline_mode']
              and options['offline'].get('engine', 'resvg') == 'resvg')

    def work():
        try:
            png = render(name, options, converters, content)
            if checks:
                png = checkerboard(png, name, options, converters)
        except Exception as exc:
            sublime.set_timeout(lambda message=str(exc): callback(None, message), 0)
        else:
            sublime.set_timeout(lambda: callback(png, None), 0)

    Thread(target=work, daemon=True).start()


class SvgViewerViewSvgCommand(sublime_plugin.TextCommand):
    def is_visible(self):
        name = self.view.file_name()
        return bool(name and (is_svg(name) or not settings.get('verify_file_extension', True)))

    def run(self, edit, automatic=False):  # noqa: U100
        view = self.view
        window = view.window()
        name = view.file_name()
        if not window or not name or not self.is_visible():
            return

        if hasattr(window, 'new_html_sheet'):
            key = (window.id(), name)
            if key not in previews:
                previews[key] = Preview(window, name)
            previews[key].show(view, automatic)
            return

        def show(png, error):
            if not view.is_valid() or view.window() != window or view.file_name() != name:
                return
            if error:
                sublime.error_message('SVG Viewer: ' + error)
                return
            if window.active_view() != view:
                return
            flags = sublime.TRANSIENT if not automatic and settings.get(
                'open_picture_in_preview_mode', True) else 0
            with tempfile.NamedTemporaryFile(suffix='.png', delete=False) as output:
                output.write(png)
            window.open_file(output.name, flags=flags)
            if automatic and not view.is_dirty():
                view.close()

        convert(name, None, show)


class SvgViewerChangeOfflineConverterCommand(sublime_plugin.TextCommand):
    """ Changes offline converter to another one from supported converters """

    def run(self, edit):  # noqa: U100
        # Setting engines from loaded converters dictionary
        self.engines = list(converters.keys())

        window = self.view.window()
        if window is None:
            return

        # Opening a panel with suggested engines
        window.show_quick_panel(self.engines, self.on_done)

    def on_done(self, index: int):
        # If index less than 0, panel was closed without selecting
        if index < 0:
            return

        # Getting dictionary with offline settings
        offline = settings.get('offline')

        # Setting new engine and updating offline settings
        offline['engine'] = self.engines[index]
        settings.set('offline', offline)

        # Saving settings
        sublime.save_settings('svg-viewer.sublime-settings')


class SvgViewerChangeOnlineConverterCommand(sublime_plugin.TextCommand):
    """ Changes online converter to another one from supported converters """

    def run(self, edit):  # noqa: U100
        # Setting engines which are available on cloudconvert.com
        self.engines = ['imagemagick', 'inkscape', 'chrome', 'graphicsmagick', 'rsvg']

        window = self.view.window()
        if window is None:
            return

        # Opening a panel with suggested engines
        window.show_quick_panel(self.engines, self.on_done)

    def on_done(self, index: int):
        # If index less than 0, panel was closed without selecting
        if index < 0:
            return

        # Getting dictionary with online settings
        online = settings.get('online')

        # Setting new engine and updating online settings
        online['engine'] = self.engines[index]
        settings.set('online', online)

        # Saving settings
        sublime.save_settings('svg-viewer.sublime-settings')


class SvgViewerAlwaysViewSvgAsPictureEventListener(sublime_plugin.ViewEventListener):
    """ Always opens SVG files as binary (PNG) pictures """

    def on_load(self):
        window = self.view.window()
        if not window or (window.id(), self.view.file_name()) in previews:
            return
        if (settings.get('force_offline_mode', True) and settings.get('always_view_svg_as_picture')
                and is_svg(self.view.file_name())):
            self.view.run_command('svg_viewer_view_svg', {'automatic': True})


previews = {}


def plugin_unloaded():
    previews.clear()


def revision(name, view):
    if view and view.is_dirty():
        return ('buffer', view.buffer_id(), view.change_count())
    try:
        stat = os.stat(name)
        return ('file', stat.st_mtime_ns, stat.st_size, stat.st_ino)
    except OSError:
        return ('missing',)


class Preview:
    """One sheet per window and path, with at most one outstanding render."""
    zoom = 100
    displayed = 100
    extent = None
    sample = None
    data = None
    sheet = None
    busy = False
    pending = False
    last = None
    focus = None

    def __init__(self, window, name):
        self.window = window
        self.name = name
        self.key = (window.id(), name)
        sublime.set_timeout(self.poll, 350)

    def active(self):
        if previews.get(self.key) is not self:
            return False
        if not self.window.is_valid() or (self.sheet and self.sheet.window() != self.window):
            if self.sheet and self.window.is_valid() and hasattr(self.window, 'settings'):
                self.window.settings().erase(source_key(self.sheet))
            del previews[self.key]
            return False
        return True

    def show(self, view, automatic):
        if self.sheet and self.sheet.window() == self.window:
            self.window.focus_sheet(self.sheet)
        else:
            self.sheet = None
            self.focus = view
            self.automatic = automatic
        self.refresh(view)

    def refresh(self, view):
        if self.busy:
            self.pending = True
            return
        self.busy = True
        self.last = revision(self.name, view)
        content = None
        if view and view.is_dirty():
            content = view.substr(sublime.Region(0, view.size())).encode('utf-8')
        if not local_resvg():
            self.zoom = 100
        self.density = 2 if local_resvg() else 1
        convert(self.name, content, self.done, self.zoom, self.density)

    def change_zoom(self, step):
        index = ZOOMS.index(self.zoom) + step
        if not 0 <= index < len(ZOOMS):
            return
        target = ZOOMS[index]
        # Avoid requesting enormous bitmaps on repeated zooms.
        if (self.data and step > 0 and
                self.pixels * (target / self.displayed) ** 2 > 32000000):
            sublime.status_message('SVG Viewer: zoom limited to 32 megapixels')
            return
        self.zoom = target
        self.refresh(self.window.find_open_file(self.name))

    def draw(self):
        tab = self.sheet.view()
        self.extent = tab.viewport_extent()
        x, y = self.extent
        left = max(0, int((x - self.width) / 2))
        top = max(0, int((y - self.height - tab.line_height()) / 2))
        html = ('<body style="margin:0;padding:0">'
                '<a href="zoom" style="display:block;padding:{}px {}px 0 {}px">'
                '<img width="{}" height="{}" src="data:image/png;base64,{}"></a></body>').format(
                    top, left, left, self.width, self.height, self.data)
        tab.erase_phantoms('svg_viewer')
        tab.add_phantom('svg_viewer', sublime.Region(0), html, sublime.LAYOUT_BLOCK, self.clicked)
        tab.settings().set('svg_viewer_zoom', self.displayed)
        tab.set_status('svg_viewer', 'Zoom {}%'.format(self.displayed))

    def clicked(self, href):
        # minihtml handles clicks inside the phantom before drag_select.
        if href == 'zoom' and self.active() and local_resvg():
            self.change_zoom(-1 if shift_down() else 1)

    def create_tab(self, transient):
        tab = self.window.new_file(sublime.TRANSIENT if transient else 0)
        tab.set_scratch(True)
        tab.set_read_only(True)
        tab.set_name(os.path.basename(self.name) + ' (Preview)')
        for key, value in {
                'svg_viewer_path': self.name, 'gutter': False, 'line_numbers': False,
                'word_wrap': False, 'scroll_past_end': False, 'margin': 0,
                'draw_centered': False, 'draw_white_space': 'none', 'caret_style': 'solid',
                'highlight_line': False, 'rulers': [], 'line_padding_top': 0,
                'line_padding_bottom': 0}.items():
            tab.settings().set(key, value)
        tab.sel().clear()
        self.sheet = tab.sheet()

    def poll(self):
        if not self.active():
            return
        # Sheet.is_selected() was added in build 4135.
        if (self.sheet and self.data
                and (not hasattr(self.sheet, 'is_selected') or self.sheet.is_selected())):
            tab = self.sheet.view()
            if tab and tab.viewport_extent() != self.extent:
                self.draw()
        # Never upload repeatedly, even if the user enabled manual online conversion.
        if (self.sheet and settings.get('live_preview', True)
                and settings.get('force_offline_mode', True)):
            view = self.window.find_open_file(self.name)
            current = revision(self.name, view)
            # Require two matching samples before rendering a changed document.
            if current != self.last and current == self.sample and not self.busy:
                self.refresh(view)
            self.sample = current
        sublime.set_timeout(self.poll, 350)

    def done(self, png, error):
        self.busy = False
        if not self.active():
            return
        view = self.window.find_open_file(self.name)
        # A queued offline refresh must not upload if the mode changed mid-render.
        pending, self.pending = self.pending, False
        if settings.get('force_offline_mode', True) and (
                pending or self.last != revision(self.name, view)):
            self.refresh(view)
            return
        if error:
            self.zoom = self.displayed
            if self.sheet or self.automatic:
                sublime.status_message('SVG Viewer: ' + error)
                print('SVG Viewer:', error)
            else:
                sublime.error_message('SVG Viewer: ' + error)
            if not self.sheet:
                del previews[self.key]
            return
        if not self.sheet and (not view or self.window.active_view() != self.focus
                               or view.file_name() != self.name):
            del previews[self.key]
            return
        width, height = struct.unpack('>II', png[16:24])
        self.pixels = width * height
        self.width = max(1, round(width / self.density))
        self.height = max(1, round(height / self.density))
        self.displayed = self.zoom
        self.data = base64.b64encode(png).decode('ascii')
        self.sample = self.last
        old = self.sheet
        if not old or not old.view():
            previous = self.window.active_sheet()
            transient = not old and not self.automatic and settings.get(
                'open_picture_in_preview_mode', True)
            self.create_tab(transient)
            if old:
                self.window.settings().erase(source_key(old))
                old.close()
                if previous and previous != old and previous.window():
                    self.window.focus_sheet(previous)
        self.draw()
        self.focus = None


class SvgViewerTogglePreviewCommand(sublime_plugin.WindowCommand):
    def preview(self):
        sheet = self.window.active_sheet()
        return next((p for p in previews.values() if p.sheet and p.sheet == sheet), None)

    def is_visible(self):
        # The palette may query visibility without a focused text view.
        return hasattr(self.window, 'new_html_sheet')

    def run(self):
        preview = self.preview()
        if preview:
            view = self.window.find_open_file(preview.name)
            if view:
                self.window.focus_view(view)
            else:
                self.window.open_file(preview.name)
        else:
            view = self.window.active_view()
            if view and is_svg(view.file_name()):
                view.run_command('svg_viewer_view_svg')
            else:
                sublime.status_message('SVG Viewer: Open an SVG source or preview first')


class SvgViewerZoomCommand(sublime_plugin.TextCommand):
    def is_visible(self, **kwargs):  # noqa: U100
        return bool(self.view.settings().get('svg_viewer_path')) and local_resvg()

    def run(self, edit, step):  # noqa: U100
        window = self.view.window()
        if window and local_resvg():
            preview = previews.get((window.id(), self.view.settings().get('svg_viewer_path')))
            if preview and preview.sheet == self.view.sheet():
                preview.change_zoom(step)


class SvgViewerMouseListener(sublime_plugin.EventListener):
    def on_text_command(self, view, command, args):
        if command != 'drag_select' or not view.settings().get('svg_viewer_path'):
            return
        args = args or {}
        if not any(args.get(k) for k in ('additive', 'subtractive', 'column')):
            return ('svg_viewer_zoom', {'step': -1 if args.get('extend') else 1})


def shift_down():
    # Phantom navigation callbacks receive only the href, without modifiers.
    import ctypes
    if sublime.platform() == 'osx':
        path = '/System/Library/Frameworks/CoreGraphics.framework/CoreGraphics'
        flags = ctypes.CDLL(path).CGEventSourceFlagsState
        flags.argtypes = [ctypes.c_int32]
        flags.restype = ctypes.c_uint64
        # Combined session includes remapped and virtual keyboards.
        return bool(flags(0) & (1 << 17))
    if sublime.platform() == 'windows':
        return bool(ctypes.windll.user32.GetKeyState(0x10) & 0x8000)
    return False
