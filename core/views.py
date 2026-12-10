import re
from html import escape as html_escape

from django.http import JsonResponse
from django.utils.translation import gettext as _
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_GET
from django.views.decorators.vary import vary_on_headers
from modeltranslation.utils import get_translation_fields

from .models import ArchiveDocument, EnsembleMember, News, Photo, Song, TimelineEvent
from .article_presentation import PERSON, legacy_source_author, split_byline
from .forms import ContactForm
from .security import CONTACT_LIMIT, CONTACT_WINDOW, SEARCH_LIMIT, SEARCH_WINDOW, client_ip, log, rate_limit

MAX_SEARCH_LENGTH = 100


def home(request):
    context = {
        'page_title': _('Дос-Мукасан — Легенда казахской музыки'),
        'latest_news': News.objects.filter(status='published').order_by('-published_at', '-created_at').first(),
    }
    return render(request, 'core/home.html', context)


def project(request):
    return redirect(reverse('core:home') + '#about')


def history_birth(request):
    context = {
        'page_title': _('Рождение и становление ансамбля') + ' | ' + _('Дос-Мукасан'),
    }
    return render(request, 'core/history_birth.html', context)


def history_idols(request):
    context = {
        'page_title': _('Страницы истории') + ' | ' + _('Дос-Мукасан'),
    }
    return render(request, 'core/history_idols.html', context)


def history_prehistory(request):
    context = {
        'page_title': _('Предыстория ансамбля') + ' | ' + _('Дос-Мукасан'),
        'history_citation_details': {1461: _('стр. 75, 77')},
        'history_bibliography': [{
            'anchor': 'prehistory-bronze-source',
            'author': _('С. Романовский'),
            'title': _('«Дос-Мукасан», увековеченный в бронзе'),
        }],
    }
    return render(request, 'core/history_prehistory.html', context)


def history_recognition(request):
    context = {
        'page_title': _('Признание') + ' | ' + _('Дос-Мукасан'),
    }
    return render(request, 'core/history_recognition.html', context)


def history_recognition_reviews(request):
    context = {
        'page_title': _('Смотры, конкурсы, фестивали') + ' | ' + _('Дос-Мукасан'),
    }
    return render(request, 'core/history_recognition_reviews.html', context)


def history_recognition_concerts(request):
    context = {
        'page_title': _('Концерты') + ' | ' + _('Дос-Мукасан'),
    }
    return render(request, 'core/history_recognition_concerts.html', context)


def history_recognition_lineup(request):
    context = {
        'page_title': _('Состав ансамбля') + ' | ' + _('Дос-Мукасан'),
    }
    return render(request, 'core/history_recognition_lineup.html', context)


def history_recognition_repertoire(request):
    context = {
        'page_title': _('Репертуар') + ' | ' + _('Дос-Мукасан'),
    }
    return render(request, 'core/history_recognition_repertoire.html', context)


def history_glory(request):
    context = {
        'page_title': _('В зените славы') + ' | ' + _('Дос-Мукасан'),
    }
    return render(request, 'core/history_glory.html', context)


def history_choice(request):
    context = {
        'page_title': _('Сложный выбор') + ' | ' + _('Дос-Мукасан'),
    }
    return render(request, 'core/history_choice.html', context)


def history_phenomenon(request):
    context = {
        'page_title': _('Феномен ансамбля «Дос-Мукасан»') + ' | ' + _('Дос-Мукасан'),
    }
    return render(request, 'core/history_phenomenon.html', context)


def history_anniversaries(request):
    context = {
        'page_title': _('И снова вместе') + ' | ' + _('Дос-Мукасан'),
    }
    return render(request, 'core/history_anniversaries.html', context)


def members(request):
    all_members = EnsembleMember.objects.all()
    context = {
        'founding': all_members.filter(is_founding=True),
        'other_members': all_members.filter(is_founding=False),
        'all_members': all_members,
        'page_title': _('Участники') + ' | ' + _('Дос-Мукасан'),
    }
    return render(request, 'core/members.html', context)


def parse_formatted_text(text, photos):
    if not text:
        return []

    photos = list(photos)

    def process_inline(value):
        value = html_escape(value)
        value = re.sub(r'\[жирный\](.*?)\[/жирный\]', r'<strong>\1</strong>', value, flags=re.DOTALL | re.IGNORECASE)
        value = re.sub(r'\[курсив\](.*?)\[/курсив\]', r'<em>\1</em>', value, flags=re.DOTALL | re.IGNORECASE)
        value = value.replace('\n', '<br>')
        return value

    def paragraph_options(raw):
        raw = (raw or '').lower()
        mode = 'hang' if 'выступ' in raw else 'indent'
        line_height = '1.9'
        indent = '2em'

        line_match = re.search(r'(?:междустрочный|интервал|строка)\s*[:= ]\s*(\d+(?:[\.,]\d+)?)', raw)
        if line_match:
            value = float(line_match.group(1).replace(',', '.'))
            line_height = str(min(max(value, 1.0), 2.8))

        indent_match = re.search(r'(?:отступ|выступ)\s*[:= ]\s*(\d+(?:[\.,]\d+)?)(px|em|rem|%)?', raw)
        if indent_match:
            value = float(indent_match.group(1).replace(',', '.'))
            unit = indent_match.group(2) or 'em'
            limits = {'px': 120, 'em': 6, 'rem': 6, '%': 40}
            value = min(max(value, 0), limits.get(unit, 6))
            indent = f'{value:g}{unit}'

        return {'mode': mode, 'indent': indent, 'line_height': line_height}

    pattern = re.compile(
        r'\[фото:(\d+)(?:\s+(половина|маленький))?\]'
        r'|\[центр\](.*?)\[/центр\]'
        r'|\[заголовок\](.*?)\[/заголовок\]'
        r'|\[подзаголовок\](.*?)\[/подзаголовок\]'
        r'|\[разделитель\]'
        r'|\[ссылка:(https?://[^\]]+)\]'
        r'|\[по_ширине\](.*?)\[/по_ширине\]'
        r'|\[абзац(?::([^\]]+))?\](.*?)\[/абзац\]'
        r'|\[фото_с_текстом:(\d+)(?:\s+(половина|маленький))?\](.*?)\[/фото_с_текстом\]',
        re.DOTALL | re.IGNORECASE,
    )

    blocks = []
    last_end = 0

    for match in pattern.finditer(text):
        text_before = text[last_end:match.start()]
        if text_before.strip():
            blocks.append({
                'type': 'text',
                'content': process_inline(text_before.strip()),
            })

        g = match.groups()

        if g[0] is not None:
            idx = int(g[0]) - 1
            size = g[1] or 'full'
            if 0 <= idx < len(photos):
                blocks.append({
                    'type': 'photo',
                    'url': photos[idx].image.url,
                    'caption': photos[idx].caption,
                    'size': size,
                })
            else:
                blocks.append({'type': 'text', 'content': f'[Фото {idx + 1} не найдено]'})

        elif g[2] is not None:
            blocks.append({'type': 'center', 'content': process_inline(g[2].strip())})

        elif g[3] is not None:
            blocks.append({'type': 'heading', 'content': process_inline(g[3].strip())})

        elif g[4] is not None:
            blocks.append({'type': 'subheading', 'content': process_inline(g[4].strip())})

        elif match.group(0).lower() == '[разделитель]':
            blocks.append({'type': 'divider'})

        elif g[5] is not None:
            blocks.append({'type': 'link', 'url': g[5]})

        elif g[6] is not None:
            blocks.append({'type': 'justify', 'content': process_inline(g[6].strip())})

        elif g[7] is not None:
            opts = paragraph_options(g[7])
            blocks.append({
                'type': 'paragraph',
                'content': process_inline(g[8].strip()),
                **opts,
            })

        elif g[9] is not None:
            idx = int(g[9]) - 1
            size = g[10] or 'half'
            if 0 <= idx < len(photos):
                blocks.append({
                    'type': 'media_text',
                    'url': photos[idx].image.url,
                    'caption': photos[idx].caption,
                    'size': size,
                    'content': process_inline(g[11].strip()),
                })
            else:
                blocks.append({'type': 'text', 'content': f'[Фото {idx + 1} не найдено]'})

        last_end = match.end()

    remaining = text[last_end:].strip()
    if remaining:
        blocks.append({
            'type': 'text',
            'content': process_inline(remaining),
        })

    return blocks


def member_detail(request, pk):
    member = get_object_or_404(EnsembleMember, pk=pk)

    try:
        from .models import MemberPhoto
        photos = MemberPhoto.objects.filter(member=member)
    except Exception:
        photos = []

    content_blocks = parse_formatted_text(member.bio_full, photos)
    short_blocks   = parse_formatted_text(member.bio_short, [])
    photos_in_text = {b['url'] for b in content_blocks if b['type'] in ('photo', 'media_text')}
    remaining_photos = [p for p in photos if p.image.url not in photos_in_text]

    context = {
        'member': member,
        'photos': remaining_photos,
        'content_blocks': content_blocks,
        'short_blocks': short_blocks,
        'others': EnsembleMember.objects.exclude(pk=pk)[:4],
        'page_title': f"{member.name} | {_('Дос-Мукасан')}",
    }
    return render(request, 'core/member_detail.html', context)


def gallery(request):
    category = request.GET.get('category', 'all')
    if category == 'video':
        items = Photo.objects.filter(media_type='youtube')
    elif category == 'all':
        items = Photo.objects.all()
    else:
        items = Photo.objects.filter(category=category)
    context = {
        'items': items,
        'categories': Photo.CATEGORIES,
        'active_category': category,
        'page_title': _('Галерея') + ' | ' + _('Дос-Мукасан'),
    }
    return render(request, 'core/gallery.html', context)


def music(request):
    songs = Song.objects.all()
    context = {
        'songs': songs,
        'page_title': _('Музыка') + ' | ' + _('Дос-Мукасан'),
    }
    return render(request, 'core/music.html', context)


def search_archive_documents(documents, query):


    query = re.sub(r'(?<=\.)\s+', '', query.strip())
    pattern = r'\s+'.join(
        re.escape(word).replace(r'\.', r'\.\s*') for word in query.split()
    )
    if not pattern:
        return documents
    pattern = re.compile(pattern, re.IGNORECASE)
    author_ids, title_ids = set(), set()
    title_fields = get_translation_fields('title')


    rows = ArchiveDocument.objects.values('pk', *get_translation_fields('title', 'author', 'source'))
    for row in rows.iterator():
        for field in title_fields:
            language = field.removeprefix('title_')
            title, byline = split_byline(row[field] or '')
            author = row[f'author_{language}'] or byline or legacy_source_author(row[f'source_{language}'] or '')
            if pattern.search(author):
                author_ids.add(row['pk'])
            if pattern.search(title):
                title_ids.add(row['pk'])
    author_query = author_ids or re.fullmatch(PERSON, query, re.IGNORECASE)
    return documents.filter(pk__in=author_ids if author_query else title_ids)


@rate_limit('search', SEARCH_LIMIT, SEARCH_WINDOW)
@vary_on_headers('HX-Request')
def archive(request):
    search_query = request.GET.get('q', '').strip()[:MAX_SEARCH_LENGTH]
    period = request.GET.get('period', '')
    year_from = request.GET.get('year')
    year_to = request.GET.get('to')
    selected_year = request.GET.get('selected_year')
    doc_type = request.GET.get('type', 'all')
    sort = request.GET.get('sort', 'new')
    documents = ArchiveDocument.objects.prefetch_related('archive_photos')

    if period and not year_from:
        if '-' in period:
            year_from, year_to = period.split('-', 1)
        else:
            year_from = period

    def valid_year(value):
        try:
            value = int(value)
            return value if 1 <= value <= 9999 else None
        except (ValueError, TypeError):
            return None

    year_from, year_to, selected_year = map(valid_year, (year_from, year_to, selected_year))
    period = f'{year_from}-{year_to}' if year_from and year_to else str(year_from or '')
    if selected_year:
        year_from = year_to = None
        period = ''

    if selected_year:
        documents = documents.filter(year=selected_year)
    else:
        if year_from:
            documents = documents.filter(year__gte=year_from)
        if year_to:
            documents = documents.filter(year__lte=year_to)

    if doc_type != 'all':
        documents = documents.filter(doc_type=doc_type)

    if search_query:
        documents = search_archive_documents(documents, search_query)

    if sort == 'old':
        documents = documents.order_by('year', 'id')
    elif sort == 'title':
        documents = documents.order_by('title')
    else:
        documents = documents.order_by('-year', '-id')

    years = ArchiveDocument.objects.exclude(year=None)
    all_years = years.values_list('year', flat=True).distinct().order_by('year')

    if selected_year:
        period_title = _('Материалы за %(year)s год') % {'year': selected_year}
    elif year_from and year_to:
        period_title = f'{year_from} — {year_to}'
    elif year_from:
        period_title = _('С %(year)s года') % {'year': year_from}
    else:
        period_title = _('Все материалы')

    context = {
        'documents': documents,
        'doc_types': ArchiveDocument.TYPES,
        'active_type': doc_type,
        'year_from': year_from,
        'year_to': year_to,
        'selected_year': selected_year,
        'search_query': search_query,
        'active_period': period,
        'periods': [
            ('1967-1969', '1967 — 1969'), ('1970-1974', '1970 — 1974'),
            ('1975-1979', '1975 — 1979'), ('1980-1989', _('1980-е годы')),
            ('1990-1999', _('1990-е годы')), ('2000-2009', _('2000-е годы')),
            ('2010', _('2010-е и далее')),
        ],
        'custom_period': period and period not in ('1967-1969', '1970-1974', '1975-1979', '1980-1989', '1990-1999', '2000-2009', '2010'),
        'sort': sort,
        'period_title': period_title,
        'all_years': all_years,
        'page_title': (_('Публикации · %(period)s') % {'period': period_title}) + ' | ' + _('Дос-Мукасан'),
    }
    if request.headers.get('HX-Request'):
        return render(request, 'core/partials/archive_results.html', context)
    return render(request, 'core/archive.html', context)


def render_description_with_photos(doc):
    return parse_formatted_text(doc.description, doc.archive_photos.all())


def archive_detail(request, pk):
    doc = get_object_or_404(ArchiveDocument.objects.select_related('book'), pk=pk)
    related = ArchiveDocument.objects.filter(year=doc.year).exclude(pk=pk)[:4]
    content_blocks = render_description_with_photos(doc)
    photos_in_text = {b['url'] for b in content_blocks if b['type'] in ('photo', 'media_text')}
    remaining_photos = [p for p in doc.archive_photos.all() if p.image.url not in photos_in_text]
    context = {
        'doc': doc,
        'related': related,
        'content_blocks': content_blocks,
        'remaining_photos': remaining_photos,
        'page_title': _('%(title)s | Публикации · Дос-Мукасан') % {'title': doc.display_title},
    }
    if request.GET.get('reader') == '1':
        return render(request, 'core/partials/article_reader.html', context)
    return render(request, 'core/archive_detail.html', context)


@rate_limit('contact', CONTACT_LIMIT, CONTACT_WINDOW, methods=('POST',))
def contact(request):
    success = False
    form = ContactForm(request.POST or None)
    if request.method == 'POST' and form.is_valid():
        if form.cleaned_data['website']:
            log.warning('contact form: hidden field filled, treated as a bot ip=%s', client_ip(request))
        success = True
        form = ContactForm()
    context = {
        'page_title': _('Контакты') + ' | ' + _('Дос-Мукасан'),
        'success': success,
        'form': form,
    }
    return render(request, 'core/contact.html', context)


def dashboard_callback(request, context):
    from auditlog.models import LogEntry
    context.update({
        'members_count':  EnsembleMember.objects.count(),
        'songs_count':    Song.objects.count(),
        'photos_count':   Photo.objects.count(),
        'archive_count':  ArchiveDocument.objects.count(),
        'timeline_count': TimelineEvent.objects.count(),
        'recent_log':     LogEntry.objects.select_related('actor', 'content_type')
                                         .order_by('-timestamp')[:10],
        'site_links': [
            {'title': 'Главная',   'url': '/'},
            {'title': 'Страницы истории', 'url': '/about/kumiry-molodezhi/'},
            {'title': 'Участники', 'url': '/members/'},
            {'title': 'Музыка',    'url': '/music/'},
            {'title': 'Галерея', 'url': '/gallery/'},
            {'title': 'Публикации', 'url': '/archive/'},
            {'title': 'Контакты',  'url': '/contact/'},
        ],
    })
    return context


@rate_limit('search', SEARCH_LIMIT, SEARCH_WINDOW)
@require_GET
def archive_autocomplete(request):
    q = request.GET.get('q', '').strip()
    if not 1 <= len(q) <= MAX_SEARCH_LENGTH:
        return JsonResponse([], safe=False)
    results = (
        search_archive_documents(ArchiveDocument.objects.all(), q)
        .values('id', 'title', 'year', 'doc_type')[:8]
    )
    data = [
        {
            'id': r['id'],
            'title': r['title'],
            'year': r['year'],
            'type': r['doc_type'],
        }
        for r in results
    ]
    return JsonResponse(data, safe=False)

def news_list(request):
    articles = News.objects.filter(status='published').order_by('-published_at', '-created_at')
    context = {
        'articles': articles,
        'page_title': _('Новости') + ' | ' + _('Дос-Мукасан'),
    }
    return render(request, 'core/news_list.html', context)


def news_detail(request, slug):
    article = get_object_or_404(News, slug=slug, status='published')
    photos = article.photos.all()
    content_blocks = parse_formatted_text(article.content, photos)
    photos_in_text = {b['url'] for b in content_blocks if b['type'] in ('photo', 'media_text')}
    remaining_photos = [p for p in photos if p.image.url not in photos_in_text]
    related = News.objects.filter(status='published').exclude(pk=article.pk).order_by('-published_at')[:3]
    context = {
        'article': article,
        'content_blocks': content_blocks,
        'remaining_photos': remaining_photos,
        'related': related,
        'page_title': f'{article.title} | Дос-Мукасан',
    }
    return render(request, 'core/news_detail.html', context)
