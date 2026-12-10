import re

UPPER = 'A-ZА-ЯЁӘҒҚҢӨҰҮҺІ'
LETTER = 'A-Za-zА-Яа-яЁёӘәҒғҚқҢңӨөҰұҮүҺһІі'
INITIALS = rf'(?:[{UPPER}][a-z]?\.\s*){{1,3}}'
SURNAME = rf'[{UPPER}][{LETTER}\-]+'
PERSON = rf'(?:{INITIALS}{SURNAME}|{SURNAME}\s+{INITIALS})'
BYLINE = re.compile(
    rf'^(?P<author>{PERSON}(?:(?:,\s*|\s+(?:and|и|және)\s+){PERSON})*)'
    r'(?:\.\s+|\s+(?=[«“"]))(?P<title>.+)$'
)
PERSON_ONLY = re.compile(rf'{PERSON}\.?$')

KNOWN_PREFIXES = (
    'Sulu Байдабеккызы', 'Sulu Байдабекқызы', 'Sulu Baidabekkyzy',
    'Э Тореханов', 'Е Төреханов', 'E Torekhanov',
)
LEGACY_BYLINES = {
    'Улукпан СЫДЫКОВ': 'Улукпан Сыдыков',
    'Каржаубай Омарулы': 'Каржаубай Омарулы',
    'Фото Б. Мансурова': 'Б. Мансуров',
    'Дocымом Сулеевым вела Л.ГЕРЦИЙ.': 'Л. Герций',
}


def split_byline(title):
    match = BYLINE.match(title)
    if match:
        return match['title'].strip(), match['author'].strip()
    for prefix in KNOWN_PREFIXES:
        if title.startswith(prefix + '. ') or title.startswith(prefix + ' «') or title.startswith(prefix + ' “'):
            return title[len(prefix):].lstrip('. '), prefix
    return title, ''


def legacy_source_author(source):
    if source in LEGACY_BYLINES:
        return LEGACY_BYLINES[source]
    if PERSON_ONLY.fullmatch(source.strip()):
        return source.strip()
    return ''
