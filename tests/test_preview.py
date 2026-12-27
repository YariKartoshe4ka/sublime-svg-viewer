"""Exercise the ST4 preview state without a running editor."""
import importlib.util
import os
import sys
import unittest
from unittest.mock import MagicMock, patch

import converter


def load_plugin():
    path = os.path.join(os.path.dirname(os.path.dirname(__file__)), 'svg-viewer.py')
    spec = importlib.util.spec_from_file_location('viewer_test.plugin', path)
    module = importlib.util.module_from_spec(spec)
    modules = {'sublime': MagicMock(),
               'sublime_plugin': MagicMock(ViewEventListener=object),
               'viewer_test.converter': converter}
    with patch.dict(sys.modules, modules):
        spec.loader.exec_module(module)
    module.settings = {}
    return module


class PreviewTests(unittest.TestCase):
    def setUp(self):
        self.plugin = load_plugin()
        self.window = MagicMock()
        self.path = os.path.abspath('example.svg')
        self.preview = self.plugin.Preview(self.window, self.path)
        self.plugin.previews[self.preview.key] = self.preview
        self.preview.create_tab(False)
        self.preview.sheet.window.return_value = self.window

    def test_scratch_tab_exposes_source(self):
        tab = self.window.new_file.return_value
        tab.set_scratch.assert_called_once_with(True)
        tab.set_read_only.assert_called_once_with(True)
        tab.settings().set.assert_any_call('svg_viewer_path', self.path)

    def test_wait_for_stable_revision(self):
        self.preview.refresh = MagicMock()
        view = self.window.find_open_file.return_value
        view.is_dirty.return_value = True
        view.change_count.side_effect = [1, 2, 2]
        self.preview.poll()
        self.preview.poll()
        self.preview.refresh.assert_not_called()
        self.preview.poll()
        self.preview.refresh.assert_called_once_with(view)

    def test_online_mode_never_polls_for_uploads(self):
        self.plugin.settings['force_offline_mode'] = False
        self.preview.refresh = MagicMock()
        self.preview.poll()
        self.preview.poll()
        self.preview.refresh.assert_not_called()

    def test_online_mode_never_converts_on_load(self):
        self.plugin.settings.update(force_offline_mode=False, always_view_svg_as_picture=True)
        listener = self.plugin.SvgViewerAlwaysViewSvgAsPictureEventListener()
        listener.view = MagicMock()
        listener.view.file_name.return_value = self.path
        listener.on_load()
        listener.view.run_command.assert_not_called()
        self.plugin.settings['force_offline_mode'] = True
        listener.on_load()
        listener.view.run_command.assert_called_once_with(
            'svg_viewer_view_svg', {'automatic': True})

    def test_queued_refresh_cannot_trigger_an_upload(self):
        self.preview.pending = True
        self.plugin.settings['force_offline_mode'] = False
        self.preview.refresh = MagicMock()
        self.preview.draw = MagicMock()
        self.preview.density = 1
        self.preview.done(b'X' * 16 + b'\0\0\0\1' * 2, None)
        self.preview.refresh.assert_not_called()
        self.assertFalse(self.preview.pending)

    def test_poll_on_older_sheets(self):
        del self.preview.sheet.is_selected
        self.preview.data = 'previous image'
        self.preview.draw = MagicMock()
        self.plugin.sublime.set_timeout.reset_mock()
        self.preview.poll()
        self.plugin.sublime.set_timeout.assert_called_once_with(self.preview.poll, 350)

    def test_zoom_limit(self):
        self.preview.data = 'previous image'
        self.preview.pixels = 16000000
        self.preview.refresh = MagicMock()
        self.preview.change_zoom(1)
        self.preview.refresh.assert_not_called()
        self.assertEqual(self.preview.zoom, 100)
