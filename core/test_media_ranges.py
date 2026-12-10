import shutil
import tempfile
from pathlib import Path

from django.test import TestCase, override_settings

DATA = bytes(range(256)) * 40


class MediaRangeTests(TestCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.root = tempfile.mkdtemp()
        (Path(cls.root) / 'music').mkdir()
        (Path(cls.root) / 'music' / 'song.mp3').write_bytes(DATA)
        cls.override = override_settings(MEDIA_ROOT=cls.root)
        cls.override.enable()

    @classmethod
    def tearDownClass(cls):
        cls.override.disable()
        shutil.rmtree(cls.root, ignore_errors=True)
        super().tearDownClass()

    def get(self, **headers):
        return self.client.get('/media/music/song.mp3', headers=headers)

    def test_whole_file_says_parts_are_possible(self):
        response = self.get()
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response['Accept-Ranges'], 'bytes')
        self.assertEqual(b''.join(response.streaming_content), DATA)

    def test_middle_part(self):
        response = self.get(Range='bytes=100-199')
        self.assertEqual(response.status_code, 206)
        self.assertEqual(response['Content-Range'], 'bytes 100-199/10240')
        self.assertEqual(response['Content-Length'], '100')
        self.assertEqual(b''.join(response.streaming_content), DATA[100:200])

    def test_from_a_point_to_the_end(self):
        response = self.get(Range='bytes=10000-')
        self.assertEqual(response.status_code, 206)
        self.assertEqual(response['Content-Range'], 'bytes 10000-10239/10240')
        self.assertEqual(b''.join(response.streaming_content), DATA[10000:])

    def test_last_bytes(self):
        response = self.get(Range='bytes=-40')
        self.assertEqual(response.status_code, 206)
        self.assertEqual(b''.join(response.streaming_content), DATA[-40:])

    def test_end_past_the_file_is_cut_to_the_file(self):
        response = self.get(Range='bytes=10200-99999')
        self.assertEqual(response.status_code, 206)
        self.assertEqual(response['Content-Range'], 'bytes 10200-10239/10240')

    def test_part_outside_the_file_is_refused(self):
        response = self.get(Range='bytes=20000-')
        self.assertEqual(response.status_code, 416)
        self.assertEqual(response['Content-Range'], 'bytes */10240')

    def test_unreadable_range_gives_whole_file(self):
        response = self.get(Range='bytes=0-1,5-6')
        self.assertEqual(response.status_code, 200)

    def test_missing_file_and_escape_are_refused(self):
        self.assertEqual(self.client.get('/media/music/none.mp3').status_code, 404)
        for path in ('/media/../manage.py', '/media/%2e%2e/manage.py'):
            response = self.client.get(path, headers={'Range': 'bytes=0-9'})
            self.assertIn(response.status_code, (400, 404), path)
