import json
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from core.models import ArchiveDocument, ArchivePhoto, HistoryReference


class Command(BaseCommand):
    help = 'Import missing history sources and connect chapters to existing archive documents.'

    def add_arguments(self, parser):
        parser.add_argument('--manifest', type=Path, default=Path(settings.BASE_DIR) / 'core/data/history_archive.json')

    @transaction.atomic
    def handle(self, *args, **options):
        manifest = json.loads(options['manifest'].read_text(encoding='utf-8'))
        documents = {}
        added_documents = added_references = 0
        for entry in manifest['documents']:
            source_id = entry['source_id']
            document = ArchiveDocument.objects.filter(legacy_source_id=source_id).first()
            if document is None:
                title = entry.get('match_title_ru') or entry['fields']['title_ru']
                matches = list(ArchiveDocument.objects.filter(title_ru=title))
                if len(matches) > 1:
                    raise CommandError(f'Ambiguous archive title for source {source_id}: {title}')
                document = matches[0] if matches else None
                if document is None:
                    if 'fields' not in entry:
                        raise CommandError(f'Existing archive document not found: {title}')
                    for photo in entry.get('photos', []):
                        if not (Path(settings.MEDIA_ROOT) / photo['image']).is_file():
                            raise CommandError(f"Missing scan: {photo['image']}")
                    document = ArchiveDocument.objects.create(legacy_source_id=source_id, **entry['fields'])
                    added_documents += 1
                    for photo in entry.get('photos', []):
                        ArchivePhoto.objects.create(document=document, **photo)
                else:
                    if document.legacy_source_id not in (None, source_id):
                        raise CommandError(f'Conflicting source ID for archive document {document.pk}')
                    document.legacy_source_id = source_id
                    document.save(update_fields=['legacy_source_id'])
            documents[source_id] = document

        for order, entry in enumerate(manifest['references']):
            _, created = HistoryReference.objects.update_or_create(
                chapter=entry['chapter'], section=entry.get('section', ''),
                document=documents[entry['source_id']],
                defaults={'source_url': entry['source_url'], 'order': order},
            )
            added_references += created
            replaced_source_id = entry.get('replaces_source_id')
            if replaced_source_id and replaced_source_id != entry['source_id']:
                HistoryReference.objects.filter(
                    chapter=entry['chapter'], section=entry.get('section', ''),
                    document__legacy_source_id=replaced_source_id,
                ).delete()
        self.stdout.write(self.style.SUCCESS(
            f'Added {added_documents} documents and {added_references} history references.'
        ))
