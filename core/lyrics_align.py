import difflib
import re

TIME_TAG = re.compile(r'\[(\d{1,3}):(\d{1,2}(?:[.,]\d{1,3})?)\]')
META_TAG = re.compile(r'^\[([a-z]+):(.*)\]$', re.IGNORECASE)
MAX_SECONDS = 3600


class LrcError(ValueError):
    pass


def parse_lrc(text):
    entries, offset = [], 0.0
    for number, raw in enumerate((text or '').splitlines(), 1):
        line = raw.strip()
        if not line:
            continue
        meta = META_TAG.match(line)
        if meta and not TIME_TAG.match(line):
            if meta.group(1).lower() == 'offset':
                try:
                    offset = int(meta.group(2).strip()) / 1000.0
                except ValueError:
                    raise LrcError(f'Строка {number}: непонятный сдвиг «{line}».')
            continue
        times, rest = [], line
        while True:
            tag = TIME_TAG.match(rest)
            if not tag:
                break
            minutes, seconds = int(tag.group(1)), float(tag.group(2).replace(',', '.'))
            if seconds >= 60:
                raise LrcError(f'Строка {number}: секунд больше 59 в «{tag.group(0)}».')
            times.append(minutes * 60 + seconds)
            rest = rest[tag.end():]
        if not times:
            raise LrcError(f'Строка {number}: нет времени в начале — нужно, например, [01:23.40] {line[:40]}')
        for t in times:
            t = max(0.0, t - offset)
            if t > MAX_SECONDS:
                raise LrcError(f'Строка {number}: время больше часа.')
            entries.append((round(t, 2), rest.strip()))
    entries.sort(key=lambda e: e[0])
    return entries


def format_time(seconds):
    minutes, rest = divmod(max(0.0, seconds), 60)
    return f'[{int(minutes):02d}:{rest:05.2f}]'


def format_lrc(entries):
    return '\n'.join(f'{format_time(t)} {text}'.rstrip() for t, text in entries)


_FOLD = str.maketrans({
    'ә': 'а', 'ғ': 'г', 'қ': 'к', 'ң': 'н', 'ө': 'о', 'ұ': 'у', 'ү': 'у', 'һ': 'х',
    'і': 'и', 'й': 'и', 'ё': 'е', 'ы': 'и', 'ъ': '', 'ь': '',
})


def fold(text):
    return re.sub(r'[^a-zа-я]', '', (text or '').lower().translate(_FOLD))


def similarity(a, b):
    a, b = fold(a), fold(b)
    if not a or not b:
        return 0.0
    return difflib.SequenceMatcher(None, a, b, autojunk=False).ratio()


def combine_words(primary, *others, tolerance=0.2):
    taken = sorted((w[0], w[1]) for w in primary)
    out = list(primary)
    for other in others:
        for w in other:
            if not any(a - tolerance < w[1] and w[0] < b + tolerance for a, b in taken):
                out.append(w)
        taken = sorted((w[0], w[1]) for w in out)
    return sorted(out, key=lambda w: w[0])


def match_lines(words, lines, min_similarity=0.5, out_of_order_similarity=0.6, max_gap=3.0,
                in_order_bonus=2.0):
    lines = [line.strip() for line in lines if line.strip()]
    n, count = len(words), len(lines)
    texts = list(dict.fromkeys(lines))
    sizes = {text: max(1, len(text.split())) for text in texts}

    sims = {}
    for i in range(n):
        for text in texts:
            k0 = sizes[text]
            for k in range(max(1, (k0 + 1) // 2), k0 + 4):
                j = i + k
                if j > n or any(words[m + 1][0] - words[m][1] > max_gap for m in range(i, j - 1)):
                    break
                heard = ' '.join(w[2] for w in words[i:j])
                sim = similarity(heard, text)
                if sim >= min_similarity:
                    covered = min(len(fold(heard)), len(fold(text)))
                    sims.setdefault(i, []).append((j, text, sim, covered))

    NONE = count
    best = [[0.0] * (count + 1) for _ in range(n + 1)]
    choice = [[None] * (count + 1) for _ in range(n + 1)]
    for i in range(n - 1, -1, -1):
        for p in range(count + 1):
            b, c = best[i + 1][p] - 0.05, None
            for j, text, sim, covered in sims.get(i, ()):
                base = sim * covered - 0.45 * len(fold(text)) - 0.5
                for idx in range(count):
                    if lines[idx] != text:
                        continue
                    in_order = p != NONE and idx == p + 1
                    if not in_order and sim < out_of_order_similarity:
                        continue
                    score = base + (in_order_bonus if in_order else 0.0) + best[j][idx]
                    if score > b:
                        b, c = score, (j, idx, sim)
            best[i][p], choice[i][p] = b, c
    out, i, p = [], 0, NONE
    while i < n:
        c = choice[i][p]
        if c is None:
            i += 1
            continue
        j, idx, sim = c
        out.append((words[i][0], words[j - 1][1], lines[idx], round(sim, 2)))
        i, p = j, idx
    return out


def keep_sung(matches, stretches, min_share=0.4):
    kept = []
    for match in matches:
        start, end = match[0], match[1]
        sung = sum(max(0.0, min(end, b) - max(start, a)) for a, b in stretches)
        if sung >= min_share * max(end - start, 0.1):
            kept.append(match)
    return kept


def to_entries(matches, onsets=(), pause=4.0, snap=0.6):
    entries = []
    for idx, (start, end, line, _sim) in enumerate(matches):
        near = [o for o in onsets if abs(o - start) <= snap]
        if near:
            start = min(near, key=lambda o: abs(o - start))
        if entries and start <= entries[-1][0]:
            start = entries[-1][0] + 0.05
        entries.append((round(start, 2), line))
        nxt = matches[idx + 1][0] if idx + 1 < len(matches) else None
        if nxt is None or nxt - end > pause:
            entries.append((round(end + 0.4, 2), ''))
    return entries
