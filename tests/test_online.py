"""Use the bundled client with local test keys and a mocked HTTP transport."""
import os
import sys
import tempfile
import unittest
from contextlib import ExitStack
from unittest.mock import MagicMock, patch


class OnlineTests(unittest.TestCase):
    def setUp(self):
        self.http = MagicMock(__version__='test')
        stack = ExitStack()
        self.addCleanup(stack.close)
        stack.enter_context(patch.object(sys, 'path', sys.path[:]))
        stack.enter_context(patch.dict(sys.modules, requests=self.http))
        from packages import online
        transport = online.cloudconvert.cloudconvertrestclient
        stack.enter_context(patch.object(transport, 'requests', self.http))
        self.online = online
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.keys = os.path.join(directory.name, 'keys.txt')
        self.options = {'online': {'keys_list': 'file://' + self.keys, 'engine': 'inkscape'}}

    def test_key_rotation(self):
        with open(self.keys, 'w', encoding='utf-8') as keys:
            keys.write('invalid\n\nempty\n valid \n')
        self.http.request.side_effect = [
            MagicMock(status_code=401, content=b'{}'),
            MagicMock(status_code=200, content=b'{"data":{"credits":0}}'),
            MagicMock(status_code=200, content=b'{"data":{"credits":1}}'),
        ]
        self.online.OnlineConverter(self.options)._select_key()
        calls = self.http.request.call_args_list
        self.assertEqual([kwargs['headers']['Authorization'] for _, kwargs in calls],
                         ['Bearer invalid', 'Bearer empty', 'Bearer valid'])
        for args, _ in calls:
            self.assertEqual(args, ('GET', 'https://api.cloudconvert.com/v2/users/me'))

    def test_no_usable_key(self):
        with open(self.keys, 'w', encoding='utf-8') as keys:
            keys.write('denied\n')
        self.http.request.return_value = MagicMock(status_code=403, content=b'{}')
        with self.assertRaisesRegex(ValueError, 'No available API keys'):
            self.online.OnlineConverter(self.options).convert_online('in.svg', 'out.png')
