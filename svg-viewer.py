import os
import tempfile
from json import loads
from threading import Thread

import sublime
import sublime_plugin

from .converter import render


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


def is_svg(name):
    return bool(name and name.lower().endswith(tuple(
        ext.lower() for ext in settings.get('extensions', ['.svg']))))


def convert(view, callback):
    name = view.file_name()
    options = {key: settings.get(key, default) for key, default in (
        ('force_offline_mode', True), ('offline', {}), ('online', {}), ('dpi', 96))}

    def work():
        try:
            png = render(name, options, converters)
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

        convert(view, show)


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
        if settings.get('always_view_svg_as_picture') and is_svg(self.view.file_name()):
            self.view.run_command('svg_viewer_view_svg', {'automatic': True})
