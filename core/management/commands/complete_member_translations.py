import json
from pathlib import Path

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.db.models import Q

from core.models import EnsembleMember


class Command(BaseCommand):
    help = 'Заполнить пропущенные переводы участников без замены имеющихся переводов.'

    @transaction.atomic
    def handle(self, *args, **options):
        records = json.loads((Path(__file__).resolve().parents[2] / 'data' / 'member_translations.json').read_text(encoding='utf-8'))
        updated = 0
        for record in records:
            members = EnsembleMember.objects.rewrite(False).filter(Q(name_ru=record['name']) | Q(name=record['name']))
            if members.count() > 1:
                raise CommandError(f'Неоднозначное имя: {record["name"]}')
            member = members.first()
            if member is None:
                continue
            fields = {}
            for field, value in record['translations'].items():
                if not getattr(member, field):
                    fields[field] = value
            for field, correction in record.get('corrections', {}).items():
                if getattr(member, field) == correction['from']:
                    fields[field] = correction['to']
            if fields:
                members.update(**fields)
                updated += 1
        self.stdout.write(f'Обновлено участников: {updated}')
