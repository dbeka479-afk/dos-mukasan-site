import json

from django.contrib import admin
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, render
from django.urls import reverse
from django.templatetags.static import static
from django.utils.html import format_html
from django.utils.safestring import mark_safe
from modeltranslation.admin import TranslationAdmin, TranslationTabularInline
from unfold.admin import ModelAdmin as UnfoldModelAdmin, TabularInline as UnfoldTabularInline
from unfold.decorators import action
from .lyrics_align import format_lrc
from auditlog.registry import auditlog
from .models import (EnsembleMember, MemberPhoto, Song,
                     Photo, Book, ArchiveDocument, ArchivePhoto, TimelineEvent, HistoryReference,
                     News, NewsPhoto)

auditlog.register(EnsembleMember)
auditlog.register(Song)
auditlog.register(Photo)
auditlog.register(Book)
auditlog.register(ArchiveDocument)
auditlog.register(TimelineEvent)
auditlog.register(News)

@admin.register(HistoryReference)
class HistoryReferenceAdmin(UnfoldModelAdmin):
    list_display = ('chapter', 'section', 'document', 'order')
    list_filter = ('chapter', 'section')
    search_fields = ('document__title', 'document__author')
    autocomplete_fields = ('document',)

class UnfoldTranslationAdmin(UnfoldModelAdmin, TranslationAdmin):
    pass

class UnfoldTranslationTabularInline(UnfoldTabularInline, TranslationTabularInline):
    pass

class MemberPhotoInline(UnfoldTranslationTabularInline):
    model   = MemberPhoto
    extra   = 2
    fields  = ('image', 'caption', 'year', 'order', 'preview')
    readonly_fields = ('preview',)
    verbose_name        = "Фото участника"
    verbose_name_plural = "Фотографии участника"

    def preview(self, obj):
        if obj.image:
            return format_html(
                '<img src="{}" style="height:70px;border-radius:6px;object-fit:cover">',
                obj.image.url
            )
        return "—"
    preview.short_description = "Превью"

class ArchivePhotoInline(UnfoldTranslationTabularInline):
    model   = ArchivePhoto
    extra   = 2
    fields  = ('image', 'caption', 'order', 'preview')
    readonly_fields = ('preview',)
    verbose_name        = "Фото к документу"
    verbose_name_plural = "Фотографии к документу"

    def preview(self, obj):
        if obj.image:
            return format_html(
                '<img src="{}" style="height:70px;border-radius:6px;object-fit:cover">',
                obj.image.url
            )
        return "—"
    preview.short_description = "Превью"

@admin.register(EnsembleMember)
class EnsembleMemberAdmin(UnfoldTranslationAdmin):
    list_display  = ('thumb', 'name', 'role', 'is_founding', 'is_featured', 'order')
    list_editable = ('is_founding', 'is_featured', 'order')
    list_filter   = ('is_founding', 'is_featured')
    search_fields = ('name', 'role')
    inlines       = [MemberPhotoInline]

    fieldsets = (
        ('Основная информация', {
            'fields': ('name', 'nickname', 'role', 'role_type', 'order')
        }),
        ('Фотографии', {
            'fields': ('photo', 'photo_hero'),
            'description': (
                'Главное фото — карточка участника. '
                'Фото-герой — фон страницы участника (широкое).'
            ),
        }),
        ('Даты и место', {
            'fields': ('birth_date', 'birth_place', 'death_date', 'years_in_ensemble')
        }),
        ('Биография', {
            'fields': ('bio_short', 'bio_full', 'achievements')
        }),
        ('Отметки', {
            'fields': ('is_founding', 'is_featured'),
            'description': (
                'Основатель — отображается в разделе «Основатели» на странице Истории. '
                'Ключевой участник — выделяется в общем списке.'
            ),
        }),
    )

    class Media:
        js  = ('core/js/bio_toolbar.js',)
        css = {'all': ('core/css/bio_toolbar.css',)}

    def thumb(self, obj):
        url = obj.photo.url if obj.photo else static('core/img/anonymous-avatar.jpg')
        return format_html(
            '<img src="{}" style="height:44px;width:44px;border-radius:50%;object-fit:cover;object-position:top">',
            url
        )
    thumb.short_description = ""

@admin.register(Song)
class SongAdmin(UnfoldTranslationAdmin):
    list_display  = ('title', 'author', 'year', 'is_featured', 'duration', 'lyrics_sync_state')
    list_editable = ('is_featured',)
    list_filter   = ('is_featured',)
    search_fields = ('title', 'author')
    actions_detail = ['sync_lyrics']

    def lyrics_sync_state(self, obj):
        if obj.timed_lines():
            return '✓ размечен'
        return 'не размечен' if obj.lyric_lines() else '—'
    lyrics_sync_state.short_description = "Текст по времени"

    @action(description="Синхронизировать текст", url_path="sync-lyrics", permissions=["change"], icon="lyrics")
    def sync_lyrics(self, request, object_id):
        song = get_object_or_404(Song, pk=object_id)
        lines = song.lyric_lines()
        if request.method == 'POST':
            try:
                payload = json.loads(request.body.decode('utf-8') or '{}')
                times = [round(float(t), 2) for t in payload.get('times', [])]
            except (ValueError, TypeError, AttributeError):
                return JsonResponse({'ok': False, 'error': 'Не удалось прочитать разметку.'}, status=400)
            if times and len(times) != len(lines):
                return JsonResponse({'ok': False, 'error': 'Размечены не все строки.'}, status=400)
            if any(t < 0 or t > 3600 for t in times) or any(b < a for a, b in zip(times, times[1:])):
                return JsonResponse({'ok': False, 'error': 'Время строк должно идти по порядку.'}, status=400)
            song.lyrics_timed = format_lrc(list(zip(times, lines)))
            song.save(update_fields=['lyrics_timed'])
            return JsonResponse({'ok': True, 'saved': len(times)})
        timed = song.timed_lines()
        times = [t for t, _ in timed] if [text for _, text in timed] == lines else []
        context = {
            **self.admin_site.each_context(request),
            'opts': self.model._meta,
            'original': song,
            'song': song,
            'lines': lines,
            'times': times,
            'has_other_marking': bool(timed) and not times,
            'change_url': reverse('admin:core_song_change', args=[song.pk]),
            'title': f'Синхронизация текста: {song.title}',
        }
        return render(request, 'admin/core/song/sync_lyrics.html', context)

@admin.register(Photo)
class PhotoAdmin(UnfoldTranslationAdmin):
    list_display  = ('thumb', 'title', 'media_type', 'category', 'year')
    list_filter   = ('media_type', 'category')
    search_fields = ('title',)

    fieldsets = (
        ('Основное', {
            'fields': ('title', 'media_type', 'category', 'year', 'description', 'order'),
        }),
        ('Фото (загрузить файл)', {
            'fields': ('image',),
            'description': 'Тип = «Загруженное фото»',
            'classes': ('collapse',),
        }),
        ('Внешняя ссылка', {
            'fields': ('image_url',),
            'description': 'Прямая ссылка на изображение. Тип = «Фото/видео по ссылке»',
            'classes': ('collapse',),
        }),
        ('YouTube', {
            'fields': ('video_url',),
            'description': 'Ссылка на YouTube. Тип = «YouTube видео»',
            'classes': ('collapse',),
        }),
    )

    def thumb(self, obj):
        url = obj.thumbnail_url
        if url:
            return format_html(
                '<img src="{}" style="height:48px;width:48px;border-radius:6px;object-fit:cover">',
                url
            )
        if obj.media_type == 'youtube':
            return mark_safe(
                '<div style="height:48px;width:48px;border-radius:6px;background:#c00;'
                'display:flex;align-items:center;justify-content:center;color:#fff;font-size:0.8rem;font-weight:700">▶</div>'
            )
        return '—'
    thumb.short_description = ""

@admin.register(Book)
class BookAdmin(UnfoldTranslationAdmin):
    list_display  = ('thumb', 'title', 'author', 'year', 'excerpts_count')
    search_fields = ('title', 'author')

    def thumb(self, obj):
        if obj.cover:
            return format_html(
                '<img src="{}" style="height:44px;width:44px;border-radius:6px;object-fit:cover">',
                obj.cover.url
            )
        return '📖'
    thumb.short_description = ""

    def excerpts_count(self, obj):
        return obj.excerpts.count()
    excerpts_count.short_description = "Отрывков"

@admin.register(ArchiveDocument)
class ArchiveDocumentAdmin(UnfoldTranslationAdmin):
    list_display   = ('thumb', 'title', 'author', 'doc_type', 'year', 'source', 'photos_count')
    list_filter    = ('doc_type', 'year', 'book')
    search_fields  = ('title', 'author', 'source')
    date_hierarchy = 'pub_date'
    autocomplete_fields = ('book',)

    fieldsets = (
        ('Основная информация', {
            'fields': ('title', 'author', 'doc_type', 'source', 'pub_date', 'year')
        }),
        ('Книга', {
            'fields': ('book', 'pages'),
            'description': 'Для отрывков из книги: обложка книги показывается над текстом вместе со страницами.'
        }),
        ('Обложка', {
            'fields': ('preview_image',),
        }),
        ('Текст / описание', {
            'fields': ('description',),
            'description': 'Полный текст статьи или краткое описание'
        }),
        ('Файл', {
            'fields': ('file',),
            'classes': ('collapse',),
            'description': 'PDF или другой файл (необязательно)'
        }),
    )

    inlines = [ArchivePhotoInline]

    def thumb(self, obj):
        if obj.preview_image:
            return format_html(
                '<img src="{}" style="height:44px;width:44px;border-radius:6px;object-fit:cover">',
                obj.preview_image.url
            )
        icons = {'article': '📰', 'newspaper': '🗞', 'certificate': '🏆'}
        return format_html(
            '<div style="height:44px;width:44px;border-radius:6px;background:#111;'
            'display:flex;align-items:center;justify-content:center;font-size:1.3rem">{}</div>',
            icons.get(obj.doc_type, '📄')
        )
    thumb.short_description = ""

    def photos_count(self, obj):
        c = obj.archive_photos.count()
        return format_html('📷 {}', c) if c else '—'
    photos_count.short_description = "Фото"

    def save_model(self, request, obj, form, change):
        if obj.pub_date and not obj.year:
            obj.year = obj.pub_date.year
        super().save_model(request, obj, form, change)

@admin.register(TimelineEvent)
class TimelineEventAdmin(UnfoldTranslationAdmin):
    list_display  = ('year', 'title', 'is_milestone')
    list_editable = ('is_milestone',)
    ordering      = ('year',)

class NewsPhotoInline(UnfoldTranslationTabularInline):
    model   = NewsPhoto
    extra   = 2
    fields  = ('image', 'caption', 'order', 'preview')
    readonly_fields = ('preview',)
    verbose_name        = "Фото к новости"
    verbose_name_plural = "Фотографии (используй [фото:1], [фото:2] в тексте)"

    def preview(self, obj):
        if obj.image:
            return format_html(
                '<img src="{}" style="height:70px;border-radius:6px;object-fit:cover">',
                obj.image.url
            )
        return "—"
    preview.short_description = "Превью"


@admin.register(News)
class NewsAdmin(UnfoldTranslationAdmin):
    list_display   = ('cover_thumb', 'title', 'status_badge', 'is_event', 'event_date', 'published_at')
    list_filter    = ('status', 'is_event')
    search_fields  = ('title', 'excerpt', 'content')
    readonly_fields = ('slug', 'published_at', 'created_at', 'updated_at', 'cover_preview')
    inlines        = [NewsPhotoInline]

    fieldsets = (
        ('Основная информация', {
            'fields': ('title', 'slug', 'status', 'published_at'),
            'description': (
                '<b>Статус:</b> Черновик — невидим на сайте. '
                'Опубликовано — появляется в разделе «Новости» и в окошке на главной. '
                'Скрыто — убирает с сайта не удаляя.'
            ),
        }),
        ('Обложка', {
            'fields': ('image', 'cover_preview', 'image_url'),
            'description': (
                'Загрузи фото обложки (рекомендуется 1200×630 px). '
                'Если нет — можно указать внешнюю ссылку. '
                'Обложка показывается в списке новостей и при публикации в Telegram/WhatsApp/соцсетях.'
            ),
        }),
        ('Текст новости', {
            'fields': ('excerpt', 'content'),
            'description': (
                '<b>Краткое описание</b> — 2-3 предложения для списка новостей.<br>'
                '<b>Текст</b> — полный текст. Форматирование: '
                '[жирный]...[/жирный] · [курсив]...[/курсив] · [заголовок]...[/заголовок] · '
                '[разделитель] · [ссылка:https://...] · [фото:1] (нумерация фото снизу)'
            ),
        }),
        ('Концерт / Событие', {
            'fields': ('is_event', 'event_date', 'event_place', 'ticket_url'),
            'classes': ('collapse',),
            'description': (
                'Заполни этот блок, если новость — анонс концерта. '
                '<b>Ссылка на билеты</b> откроется в новой вкладке — встраивание не используется, '
                'потому что большинство сайтов билетов блокируют встраивание.'
            ),
        }),
        ('Служебное', {
            'fields': ('created_at', 'updated_at'),
            'classes': ('collapse',),
        }),
    )

    def cover_thumb(self, obj):
        url = obj.cover_url
        if url:
            return format_html(
                '<img src="{}" style="height:48px;width:80px;border-radius:6px;object-fit:cover">',
                url
            )
        return mark_safe(
            '<div style="height:48px;width:80px;border-radius:6px;background:#111;'
            'display:flex;align-items:center;justify-content:center;color:#555;font-size:1.1rem">📰</div>'
        )
    cover_thumb.short_description = ""

    def cover_preview(self, obj):
        url = obj.cover_url
        if url:
            return format_html(
                '<img src="{}" style="max-width:400px;max-height:200px;border-radius:8px;object-fit:cover;margin-top:6px">',
                url
            )
        return "—"
    cover_preview.short_description = "Превью обложки"

    def status_badge(self, obj):
        colors = {
            'draft':     ('#555', '#222', '✏️ Черновик'),
            'published': ('#1a7a1a', '#0d2e0d', '✅ Опубликовано'),
            'hidden':    ('#7a4a00', '#2e1c00', '🙈 Скрыто'),
        }
        bg, border, label = colors.get(obj.status, ('#555', '#222', obj.status))
        return format_html(
            '<span style="background:{};border:1px solid {};color:#ddd;'
            'padding:2px 8px;border-radius:12px;font-size:0.78rem;white-space:nowrap">{}</span>',
            bg, border, label
        )
    status_badge.short_description = "Статус"

    def save_model(self, request, obj, form, change):
        if obj.status == 'published' and not obj.published_at:
            from django.utils import timezone
            obj.published_at = timezone.now()
        super().save_model(request, obj, form, change)
