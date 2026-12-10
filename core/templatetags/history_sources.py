from django import template
from django.urls import reverse
from django.utils.html import format_html, format_html_join
from django.utils.translation import gettext as _

from core.models import HistoryReference

register = template.Library()


def _references(context, section):
    request = context['request']
    chapter = request.resolver_match.url_name
    cache = getattr(request, '_history_references', None)
    if cache is None:
        cache = request._history_references = {}
    key = (chapter, str(section))
    if key not in cache:
        cache[key] = list(HistoryReference.objects.filter(
            chapter=chapter, section=str(section),
        ).select_related('document'))
        for number, reference in enumerate(cache[key], 1):
            reference.number = number
            reference.citation_detail = context.get('history_citation_details', {}).get(
                reference.document.legacy_source_id, '',
            )
    return cache[key]


def _bibliography(context, section=''):
    start = len(_references(context, section)) + 1
    return [dict(note, number=number) for number, note in enumerate(
        context.get('history_bibliography', []), start,
    )]


@register.simple_tag(takes_context=True)
def history_note(context, anchor, section=''):
    for note in _bibliography(context, section):
        if note['anchor'] == anchor:
            title = ' — '.join(filter(None, (note.get('author'), note['title'])))
            label = _('Источник %(number)s: %(title)s') % {'number': note['number'], 'title': title}
            return format_html(
                '<sup class="hist-citation"><a href="#{}" title="{}" aria-label="{}">{}</a></sup>',
                anchor, title, label, note['number'],
            )
    return ''


@register.simple_tag(takes_context=True)
def history_cite(context, *source_ids, section=''):
    wanted = {int(source_id) for source_id in source_ids}
    links = []
    for reference in _references(context, section):
        document = reference.document
        if document.legacy_source_id not in wanted:
            continue
        title = ' — '.join(filter(None, (document.display_author, document.display_title)))
        if reference.citation_detail:
            title += ', ' + reference.citation_detail
        label = _('Источник %(number)s: %(title)s') % {'number': reference.number, 'title': title}
        links.append((reverse('core:archive_detail', args=[document.pk]), title, label, reference.number))
    if not links:
        return ''
    return format_html('<sup class="hist-citation">{}</sup>', format_html_join(
        ' ', '<a href="{}" title="{}" aria-label="{}">{}</a>', links,
    ))


@register.inclusion_tag('core/partials/history_sources.html', takes_context=True)
def history_sources(context, section=''):
    return {'references': _references(context, section), 'bibliography': _bibliography(context, section)}
