import json
import os
import shutil
import struct
import tempfile
import unittest

from converter import executable, render


class ConverterTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = os.path.join(directory.name, 'a "quote" $(echo hello).SVG')
        with open('converters.json', encoding='utf-8') as stream:
            self.engines = json.load(stream)

    def test_missing(self):
        with self.assertRaisesRegex(ValueError, 'Cannot find'):
            render(self.path, {}, {'resvg': 'nonexistent-command-svg-viewer'})

    def test_unknown(self):
        with self.assertRaisesRegex(ValueError, 'Unknown'):
            render(self.path, {}, {})

    @unittest.skipUnless(shutil.which('true'), 'needs true')
    def test_empty_output(self):
        with self.assertRaisesRegex(ValueError, 'did not produce'):
            render(self.path, {}, {'resvg': 'true'})

    def test_local(self):
        try:
            executable('resvg')
        except ValueError:
            self.skipTest('install resvg to exercise rendering')
        with open(self.path, 'w', encoding='utf-8') as stream:
            stream.write('<svg xmlns="http://www.w3.org/2000/svg" width="21" height="13">'
                         '<circle r="5"/></svg>')
        png = render(self.path, {}, self.engines)
        self.assertEqual(struct.unpack('>II', png[16:24]), (21, 13))
        with open(self.path, 'w', encoding='utf-8') as stream:
            stream.write('<svg')
        with self.assertRaisesRegex(ValueError, 'resvg failed'):
            render(self.path, {}, self.engines)
