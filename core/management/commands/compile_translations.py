from pathlib import Path

import polib
from django.conf import settings
from django.core.management.base import BaseCommand, CommandError


class Command(BaseCommand):
    help = 'Собирает переводы locale/*/LC_MESSAGES/*.po в .mo (без gettext).'

    def handle(self, *args, **options):
        catalogues = sorted(
            po_path
            for folder in settings.LOCALE_PATHS
            for po_path in Path(folder).glob('*/LC_MESSAGES/*.po')
        )
        if not catalogues:
            raise CommandError('Не найдено ни одного файла .po в папках LOCALE_PATHS.')
        for po_path in catalogues:
            try:
                catalogue = polib.pofile(str(po_path))
            except (OSError, ValueError) as error:
                raise CommandError(f'{po_path}: не удалось прочитать файл ({error}).') from error
            catalogue.save_as_mofile(str(po_path.with_suffix('.mo')))
            language = po_path.parent.parent.name
            self.stdout.write(
                f'{language}: переведено {len(catalogue.translated_entries())} строк, '
                f'без перевода {len(catalogue.untranslated_entries())}'
            )
        self.stdout.write(self.style.SUCCESS('Готово. Перезапустите сервер, чтобы он подхватил переводы.'))
