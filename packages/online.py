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
        cloudconvert.configure(sandbox=False)
        self.__load_api_keys()

    def __load_api_keys(self) -> None:
        """ Loading API keys from remote source or local file """

        # Getting path to keys list
        keys_list = self.settings.get('online', {}).get('keys_list')

        # If local file scheme is selected, loads keys from defined file
        if keys_list.startswith('file://'):
            with open(keys_list[7:], encoding='utf-8') as file:
                self.API_KEYS = file.readlines()

        # Else, loading keys from remote source, it is assumed that
        # the Internet connection has already been checked
        else:
            self.API_KEYS = requests.get(keys_list, timeout=10).text.split('\n')

        # Setting current API key, first of API keys list
        self.API_KEY = self.API_KEYS[0]

        # Updating cloudconvert with new API key
        cloudconvert.configure(api_key=self.API_KEY)

    def convert_online(self, input_file_name: str, output_file_name: str) -> bool:
        """ Converts file from SVG to PNG by cloudconvert.com service """

        # Getting settings for the further use
        engine = self.settings.get('online', {}).get('engine')
        dpi = self.settings.get('dpi')

        # Сhecks the converter for supportability
        if engine not in ['imagemagick', 'inkscape', 'chrome', 'graphicsmagick', 'rsvg']:
            raise ValueError(
                '"{}" converter not supported. Please choose'
                'converter only from suggested list!'.format(engine)
            )

        last_api_key = self.API_KEYS[(self.API_KEYS.index(self.API_KEY) - 1) % len(self.API_KEYS)]

        # Searching for a workable key
        while True:
            # Testing selected API key
            try:
                # If key is invalid, removed or has not `users` scopes it will raise exception
                user = cloudconvert.User.user()

                # If key is valid, checking the remaining minutes
                if user['credits'] == 0:
                    raise cloudconvert.exceptions.ClientError()

            # If key is invalid or not workable
            except cloudconvert.exceptions.ClientError:
                # If it was the last key in the list, then the key was not found
                if self.API_KEY == last_api_key:
                    raise ValueError(
                        'No available API keys! Please create your own'
                        'or switch to offline mode by editing settings'
                    )

                # If there are still keys in the list left, go to another one
                self.API_KEY = self.API_KEYS[
                    (self.API_KEYS.index(self.API_KEY) + 1) % len(self.API_KEYS)
                ]
                cloudconvert.configure(api_key=self.API_KEY)
                continue

            else:
                # Key was found, break loop
                break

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
