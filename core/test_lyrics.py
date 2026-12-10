import json
from unittest import mock

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import SimpleTestCase, TestCase, override_settings
from django.urls import reverse

from core import lyrics_auto
from core.lyrics_align import (LrcError, combine_words, format_lrc, match_lines, parse_lrc, similarity,
                               to_entries)
from core.models import Song

LYRICS = "Махаббатың құдірет күші әлдилеп\nЕкі жастың табыстырған\n\nТой үстінде тәтті күндер\n"


class LrcTests(SimpleTestCase):
    def test_round_trip(self):
        entries = [(21.3, 'Махаббатың құдірет күші'), (85.4, ''), (124.48, 'Жас шаңырақ')]
        self.assertEqual(parse_lrc(format_lrc(entries)), entries)
        self.assertEqual(format_lrc(entries).splitlines()[1], '[01:25.40]')

    def test_sorted_and_tags_and_repeats(self):
        text = ('[ar:Дос-Мукасан]\n[offset:500]\n'
                '[00:10.00][01:10.00] Припев\n[00:05,5] Начало\n\n[00:20] Конец')
        self.assertEqual(parse_lrc(text), [(5.0, 'Начало'), (9.5, 'Припев'), (19.5, 'Конец'), (69.5, 'Припев')])

    def test_malformed_lines_are_named(self):
        for text in ('Просто строка', '[00:75.00] Слишком много секунд', '[offset:abc]'):
            with self.assertRaises(LrcError):
                parse_lrc(text)


class MatchingTests(SimpleTestCase):
    LINES = ['Көрінсеңші көзіме егіндей боп', 'Жаңа шыққан егіннің көгіндей боп',
             'Айналайын көзіңнің қарасынан', 'Жайдарман жақын кел', 'Жан жар етем, қолың бер']

    @staticmethod
    def heard(*phrases):
        words, t = [], 0.0
        for phrase in phrases:
            for word in phrase.split():
                words.append((t, t + 0.9, word))
                t += 1.0
            t += 0.5
        return words

    def test_kazakh_letters_heard_as_russian_still_match(self):
        self.assertGreater(similarity('Жайдарыман жакын кел', 'Жайдарман жақын кел'), 0.85)

    def test_chorus_repeats_and_another_order(self):
        words = self.heard('Қөрінсеңші көзіме егіндей боп', 'Жайдарыман жақын кел', 'Жан жар етімі қолың бер',
                           'Әйе!', 'Айнал айын көзіңнің қарасынан', 'Жайдарыман жақын кел',
                           'Жан жар етем қолың бер')
        found = [m[2] for m in match_lines(words, self.LINES)]
        self.assertEqual(found, [self.LINES[0], self.LINES[3], self.LINES[4], self.LINES[2],
                                 self.LINES[3], self.LINES[4]])

    def test_noise_without_lines_is_skipped(self):
        self.assertEqual(match_lines(self.heard('Сау болыңыздар!', 'Altyazı M.K.'), self.LINES), [])

    def test_second_pass_fills_only_silence_of_the_first(self):
        first = [(0.0, 1.0, 'а'), (5.0, 6.0, 'б')]
        second = [(0.5, 1.5, 'дубль'), (2.5, 3.5, 'в')]
        self.assertEqual([w[2] for w in combine_words(first, second)], ['а', 'в', 'б'])

    def test_pause_after_a_line_and_start_moved_to_singing(self):
        matches = [(10.0, 13.0, 'Первая', 1.0), (13.2, 15.0, 'Вторая', 1.0), (40.0, 42.0, 'Третья', 1.0)]
        entries = to_entries(matches, onsets=[10.4, 39.8])
        self.assertEqual(entries, [(10.4, 'Первая'), (13.2, 'Вторая'), (15.4, ''), (39.8, 'Третья'), (42.4, '')])


@override_settings(MEDIA_ROOT='test_media_lyrics')
class TimedLyricsTests(TestCase):
    def setUp(self):
        self.song = Song(title='ТОЙ ЖЫРЫ', lyrics=LYRICS)
        self.song.audio_file.name = 'music/toi.mp3'
        self.song.save()
        self.admin = get_user_model().objects.create_superuser('boss', 'boss@example.com', 'a-strong-pass-123!')
        self.url = reverse('admin:core_song_sync_lyrics', args=[self.song.pk])

    def test_lines_ignore_blank_rows(self):
        self.assertEqual(self.song.lyric_lines(), [
            'Махаббатың құдірет күші әлдилеп', 'Екі жастың табыстырған', 'Той үстінде тәтті күндер'])

    def test_broken_timed_text_is_refused_by_the_form_and_ignored_by_the_player(self):
        self.song.lyrics_timed = 'Махаббатың без времени'
        with self.assertRaises(ValidationError):
            self.song.full_clean()
        self.assertEqual(self.song.timed_lines(), [])
        self.song.lyrics_timed = '[00:01.00]\n[00:02.00]'
        with self.assertRaises(ValidationError):
            self.song.full_clean()

    def test_sync_page_opens_for_admin(self):
        self.client.force_login(self.admin)
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context['lines'][-1], 'Той үстінде тәтті күндер')
        self.assertFalse(response.context['has_other_marking'])

    def test_sync_page_warns_about_a_marking_made_from_the_recording(self):
        self.song.lyrics_timed = '[00:01.00] Той үстінде тәтті күндер\n[00:05.00] Той үстінде тәтті күндер'
        self.song.save()
        self.client.force_login(self.admin)
        response = self.client.get(self.url)
        self.assertTrue(response.context['has_other_marking'])
        self.assertEqual(response.context['times'], [])

    def test_song_form_has_the_timed_text_field(self):
        self.client.force_login(self.admin)
        response = self.client.get(reverse('admin:core_song_change', args=[self.song.pk]))
        self.assertContains(response, 'name="lyrics_timed"')

    def test_sync_page_closed_to_visitors(self):
        self.assertNotEqual(self.client.get(self.url).status_code, 200)

    def test_tapped_marking_is_saved_as_timed_text(self):
        self.client.force_login(self.admin)
        response = self.client.post(self.url, json.dumps({'times': [1.234, 4, 9.5]}), content_type='application/json')
        self.assertEqual(response.status_code, 200)
        self.song.refresh_from_db()
        self.assertEqual(self.song.timed_lines(), [
            (1.23, 'Махаббатың құдірет күші әлдилеп'), (4.0, 'Екі жастың табыстырған'),
            (9.5, 'Той үстінде тәтті күндер')])
        self.assertEqual(self.client.get(self.url).context['times'], [1.23, 4.0, 9.5])

    def test_incomplete_or_unordered_marking_is_refused(self):
        self.client.force_login(self.admin)
        for times in ([1, 2], [5, 3, 9], [-1, 2, 3], 'abc'):
            response = self.client.post(self.url, json.dumps({'times': times}), content_type='application/json')
            self.assertEqual(response.status_code, 400, times)
        self.song.refresh_from_db()
        self.assertEqual(self.song.lyrics_timed, '')

    def test_clearing_marking(self):
        self.song.lyrics_timed = '[00:01.00] Той үстінде тәтті күндер'
        self.song.save()
        self.client.force_login(self.admin)
        self.client.post(self.url, json.dumps({'times': []}), content_type='application/json')
        self.song.refresh_from_db()
        self.assertEqual(self.song.lyrics_timed, '')

    def test_music_page_gives_player_the_timed_lines(self):
        self.song.lyrics_timed = '[00:01.50] Той "үстінде"\n[00:04.00]\n[00:09.25] Екі жастың'
        self.song.save()
        response = self.client.get(reverse('core:music'))
        self.assertContains(response, 'data-lyrics-timed="[[1.5, &quot;Той \\&quot;үстінде\\&quot;&quot;], '
                                      '[4.0, &quot;&quot;], [9.25, &quot;Екі жастың&quot;]]"')

    def test_untimed_song_gives_player_nothing_to_sync(self):
        response = self.client.get(reverse('core:music'))
        self.assertContains(response, 'data-lyrics-timed="[]"')


class AutoSyncCommandTests(TestCase):
    def test_without_the_tools_it_says_what_to_install(self):
        missing = lyrics_auto.ToolsMissing('Не хватает инструмента. pip install -r requirements-lyrics.txt')
        with mock.patch.object(lyrics_auto, 'load_tools', side_effect=missing):
            with self.assertRaisesMessage(CommandError, 'requirements-lyrics.txt'):
                call_command('auto_sync_lyrics')
