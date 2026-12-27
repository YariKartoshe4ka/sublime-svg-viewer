"""Optional CloudConvert adapter. Only loaded after explicit opt-in."""
import os
import sys

import requests

path = os.path.dirname(__file__)
if path not in sys.path:
    sys.path.append(path)

import cloudconvert  # noqa: E402


class OnlineConverter:
    def __init__(self, settings):
        self.settings = settings

    def _select_key(self):
        keys_list = self.settings.get('online', {}).get('keys_list')
        if not keys_list:
            raise ValueError('Configure a CloudConvert API key list first')
        if keys_list.startswith('file://'):
            with open(keys_list[7:], encoding='utf-8') as file:
                keys = file.read().splitlines()
        else:
            response = requests.get(keys_list, timeout=10)
            response.raise_for_status()
            keys = response.text.splitlines()

        # The bundled SDK exposes the users endpoint through its REST client.
        for key in keys:
            key = key.strip()
            if not key:
                continue
            cloudconvert.configure(sandbox=False, api_key=key)
            try:
                result = cloudconvert.default_client().get('v2/users/me')
            except cloudconvert.exceptions.ClientError:
                continue
            # The SDK returns the error body for unauthorized requests.
            if result.get('data', {}).get('credits', 0) > 0:
                return
        raise ValueError('No available API keys. Check your keys or switch to offline mode.')

    def convert_online(self, input_file_name: str, output_file_name: str) -> bool:
        """ Converts file from SVG to PNG by cloudconvert.com service """

        # Getting settings for the further use
        engine = self.settings.get('online', {}).get('engine')
        dpi = self.settings.get('dpi')

        # Сhecks the converter for supportability
        if engine not in ['imagemagick', 'inkscape', 'chrome', 'graphicsmagick', 'rsvg']:
            raise ValueError(
                '"{}" converter not supported. Please choose'
                ' converter only from suggested list!'.format(engine)
            )

        self._select_key()

        def convert(engine: str, dpi: int) -> None:
            # Creating job with passed parameters
            job = cloudconvert.Job.create(payload={
                'tasks': {
                    'import-svg': {
                        'operation': 'import/upload'
                    },
                    'convert-svg-to-png': {
                        'operation': 'convert',
                        'input_format': 'svg',
                        'output_format': 'png',
                        'engine': engine,
                        'input': [
                            'import-svg'
                        ],
                        'pixel_density': dpi
                    },
                    'export-png': {
                        'operation': 'export/url',
                        'input': [
                            'convert-svg-to-png'
                        ],
                        'inline': False,
                        'archive_multiple_files': False
                    }
                }
            })

            # Getting IDs of tasks which we will still work with
            for task in job['tasks']:
                if task['operation'] == 'import/upload':
                    upload_task_id = task['id']
                elif task['operation'] == 'export/url':
                    export_task_id = task['id']

            # Getting upload task and uploading file
            upload_task = cloudconvert.Task.find(id=upload_task_id)
            cloudconvert.Task.upload(file_name=input_file_name, task=upload_task)

            # Waiting for conversion and getting URL to download result
            export_task = cloudconvert.Task.wait(id=export_task_id)
            file = export_task.get('result').get('files')[0]

            # Downloading picture
            cloudconvert.download(filename=output_file_name, url=file['url'])

        convert(engine, dpi)

        # Conversion was completed successfully
        return True
