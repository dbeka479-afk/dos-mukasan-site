from django.core.management.base import BaseCommand, CommandError
from django.db.models import Q

from core.lyrics_align import format_lrc, format_time
from core.models import Song


class Command(BaseCommand):
    help = 'Расставляет время строк текста песен автоматически, слушая запись.'

    def add_arguments(self, parser):
        parser.add_argument('songs', nargs='*', help='номер или название песни; без них — все неразмеченные')
        parser.add_argument('--force', action='store_true', help='переразметить, даже если уже размечено')
        parser.add_argument('--dry-run', action='store_true', help='только показать, ничего не сохранять')
        parser.add_argument('--model', default='large-v3', help='модель распознавания (по умолчанию large-v3)')
        parser.add_argument('--model-dir', default=None, help='папка, где лежат скачанные модели')
        parser.add_argument('--cpu', action='store_true', help='не использовать видеокарту')

    def handle(self, *args, songs, force, dry_run, model, model_dir, cpu, **options):
        from core import lyrics_auto
        try:
            lyrics_auto.load_tools()
        except lyrics_auto.ToolsMissing as error:
            raise CommandError(str(error))

        chosen = self.pick(songs, force)
        if not chosen:
            self.stdout.write('Нечего размечать: у всех песен с текстом уже есть текст по времени (или добавьте --force).')
            return
        self.stdout.write('Загружаю распознавание речи (в первый раз скачивается модель, ~3 ГБ)…')
        recogniser = lyrics_auto.Recogniser(model, device='cpu' if cpu else None, model_dir=model_dir)
        self.stdout.write(f'Считаю на: {"видеокарте" if recogniser.device == "cuda" else "процессоре"}')

        for song in chosen:
            self.stdout.write(self.style.MIGRATE_HEADING(f'\n{song.pk}. {song.title}'))
            entries, missed = lyrics_auto.time_lyrics(
                song.audio_file.path, song.lyric_lines(), recogniser, log=self.stdout.write)
            sung = [text for _, text in entries if text]
            if not sung:
                self.stdout.write(self.style.WARNING('  не удалось узнать ни одной строки — пропускаю'))
                continue
            lrc = format_lrc(entries)
            self.stdout.write(f'  найдено строк: {len(sung)}')
            for a, b in missed:
                self.stdout.write(self.style.WARNING(
                    f'  поют, но строка не узнана: {format_time(a)}–{format_time(b)} '
                    '(может, этих слов нет в тексте — проверьте на слух)'))
            if dry_run:
                self.stdout.write(lrc)
                continue
            song.lyrics_timed = lrc
            song.save(update_fields=['lyrics_timed'])
            self.stdout.write(self.style.SUCCESS('  сохранено'))

    def pick(self, names, force):
        songs = Song.objects.exclude(lyrics='').exclude(audio_file='')
        if names:
            query = Q()
            for name in names:
                query |= Q(pk=int(name)) if name.isdigit() else Q(title__iexact=name)
            found = list(songs.filter(query))
            if not found:
                raise CommandError('Не нашёл таких песен (с текстом и файлом).')
        else:
            found = list(songs)
        if force:
            return found
        done = [s.title for s in found if s.lyrics_timed.strip()]
        if names and done:
            self.stdout.write('Уже размечены, пропускаю (добавьте --force, чтобы переразметить): ' + ', '.join(done))
        return [s for s in found if not s.lyrics_timed.strip()]
