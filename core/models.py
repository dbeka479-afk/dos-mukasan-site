from django.db import models
from django.core.validators import FileExtensionValidator
from django.utils.translation import gettext_lazy as _
from django.core.exceptions import ValidationError
from .article_presentation import legacy_source_author, split_byline
from .lyrics_align import LrcError, parse_lrc
from .validators import AUDIO_MAX_MB, PDF_MAX_MB, FileContentValidator, MaxFileSizeValidator, image_size

class EnsembleMember(models.Model):
    ROLE_CHOICES = [
        ('vocalist',    'Вокалист'),
        ('guitarist',   'Гитарист'),
        ('bassist',     'Басист'),
        ('drummer',     'Ударник'),
        ('keyboardist', 'Клавишник'),
        ('multi',       'Мультиинструменталист'),
        ('other',       'Другое'),
    ]

    name        = models.CharField("Полное имя", max_length=200)
    nickname    = models.CharField("Псевдоним / краткое имя", max_length=200, blank=True)
    role        = models.CharField("Роль / инструмент", max_length=200)
    role_type   = models.CharField("Тип роли", max_length=50, choices=ROLE_CHOICES, default='vocalist', blank=True)

    photo       = models.ImageField("Главное фото (для карточки на странице участников)", upload_to='members/', validators=[image_size], blank=True)
    photo_hero  = models.ImageField("Фото для страницы участника (фон сверху)", upload_to='members/', validators=[image_size], blank=True)

    birth_date  = models.DateField("Дата рождения", null=True, blank=True)
    death_date  = models.DateField("Дата смерти", null=True, blank=True,
                                    help_text="Оставьте пустым если жив")
    birth_place = models.CharField("Место рождения", max_length=300, blank=True)

    years_in_ensemble = models.CharField(
        "Годы в ансамбле",
        max_length=100, blank=True,
        help_text="Например: 1967–1985"
    )

    bio_short   = models.TextField("Краткая биография (для карточки)", blank=True,
                                    help_text="2-3 предложения для отображения в списке")
    bio_full    = models.TextField("Полная биография", blank=True,
                                    help_text="Подробная биография для отдельной страницы")

    achievements = models.TextField("Награды и звания", blank=True,
                                     help_text="Каждое с новой строки")

    is_featured  = models.BooleanField("Ключевой участник (Досым Сулеев)", default=False)
    is_founding  = models.BooleanField("Основатель ансамбля", default=False)
    order        = models.IntegerField("Порядок отображения", default=0)

    class Meta:
        verbose_name        = "Участник"
        verbose_name_plural = "Участники ансамбля"
        ordering            = ['order', 'name']

    def __str__(self):
        return self.name

class MemberPhoto(models.Model):
    member  = models.ForeignKey(
        EnsembleMember,
        on_delete=models.CASCADE,
        related_name='member_photos',
        verbose_name="Участник"
    )
    image   = models.ImageField("Фото", upload_to='members/gallery/', validators=[image_size])
    caption = models.CharField("Подпись", max_length=300, blank=True)
    year    = models.IntegerField("Год фото", null=True, blank=True)
    order   = models.IntegerField("Порядок", default=0)

    class Meta:
        verbose_name        = "Фото участника"
        verbose_name_plural = "Фото участника"
        ordering            = ['order', 'year']

    def __str__(self):
        return f"{self.member.name} — фото"

class Song(models.Model):
    title       = models.CharField("Название", max_length=300)
    author      = models.CharField("Автор(ы) песни", max_length=300, blank=True)
    year        = models.IntegerField("Год", null=True, blank=True)
    description = models.TextField("Описание", blank=True)
    lyrics      = models.TextField("Текст песни", blank=True, help_text="Показывается слушателю в плеере по кнопке с текстом песни")
    lyrics_timed = models.TextField(
        "Текст по времени", blank=True,
        help_text="По одной строке: [01:23.40] Текст строки. Пустая строка со временем — проигрыш без слов. "
                  "Заполняется автоматически или кнопкой «Синхронизировать текст»; можно вставить готовый LRC. "
                  "Пока поле пустое, в плеере показывается обычный текст песни.")
    audio_file  = models.FileField(
        "MP3 файл", upload_to='music/',
        validators=[FileExtensionValidator(allowed_extensions=['mp3', 'ogg', 'wav', 'flac', 'm4a']),
                    MaxFileSizeValidator(AUDIO_MAX_MB), FileContentValidator('audio')]
    )
    cover_image = models.ImageField("Обложка", upload_to='covers/', validators=[image_size], blank=True)
    duration    = models.CharField("Длительность", max_length=20, blank=True)
    is_featured = models.BooleanField("На главной", default=False)
    order       = models.IntegerField("Порядок", default=0)

    class Meta:
        verbose_name        = "Песня"
        verbose_name_plural = "Песни"
        ordering            = ['order', 'year']

    def __str__(self):
        return f"{self.title} ({self.year})" if self.year else self.title

    def lyric_lines(self):
        return [line.strip() for line in (self.lyrics or "").splitlines() if line.strip()]

    def timed_lines(self):
        try:
            entries = parse_lrc(self.lyrics_timed)
        except LrcError:
            return []
        return entries if any(text for _, text in entries) else []

    def timed_json(self):
        import json
        return json.dumps([[t, text] for t, text in self.timed_lines()], ensure_ascii=False)

    def clean(self):
        super().clean()
        if (self.lyrics_timed or '').strip():
            try:
                entries = parse_lrc(self.lyrics_timed)
            except LrcError as error:
                raise ValidationError({'lyrics_timed': str(error)})
            if not any(text for _, text in entries):
                raise ValidationError({'lyrics_timed': 'Нет ни одной строки текста со временем.'})

class Photo(models.Model):
    CATEGORIES = [
        ('concert',   'Концерты'),
        ('backstage', 'За кулисами'),
        ('archive',   'Архивные фото'),
        ('newspaper', 'Пресса'),
    ]
    MEDIA_TYPES = [
        ('photo',   'Загруженное фото'),
        ('youtube', 'YouTube видео'),
        ('url',     'Фото/видео по ссылке'),
    ]
    title       = models.CharField("Заголовок", max_length=300)
    media_type  = models.CharField("Тип", max_length=20, choices=MEDIA_TYPES, default='photo')
    image       = models.ImageField("Фото (загрузить файл)", upload_to='photos/', validators=[image_size], blank=True)
    image_url   = models.URLField("Ссылка на фото/видео (внешняя)", blank=True,
                                  help_text="Прямая ссылка на изображение или видео в интернете")
    video_url   = models.URLField("Ссылка на YouTube", blank=True,
                                  help_text="Например: https://www.youtube.com/watch?v=...")
    category    = models.CharField("Категория", max_length=50, choices=CATEGORIES, default='archive')
    year        = models.IntegerField("Год", null=True, blank=True)
    description = models.TextField("Описание", blank=True)
    order       = models.IntegerField("Порядок", default=0)

    class Meta:
        verbose_name        = "Фотография / Видео"
        verbose_name_plural = "📸 Галерея (фото и видео)"
        ordering            = ['order', '-year']

    def __str__(self):
        return self.title

    def _youtube_id(self):
        from urllib.parse import urlparse, parse_qs
        import re
        url = self.video_url or ''
        m = re.search(r'(?:youtu\.be/|youtube\.com/(?:shorts/|live/|embed/))([a-zA-Z0-9_-]{11})', url)
        if m:
            return m.group(1)
        try:
            params = parse_qs(urlparse(url).query)
            vid = params.get('v', [None])[0]
            if vid and re.fullmatch(r'[a-zA-Z0-9_-]{11}', vid):
                return vid
        except Exception:
            pass
        return None

    @property
    def thumbnail_url(self):
        if self.media_type == 'youtube':
            vid = self._youtube_id()
            return f'https://img.youtube.com/vi/{vid}/hqdefault.jpg' if vid else ''
        if self.media_type == 'url':
            return self.image_url
        return self.image.url if self.image else ''

    @property
    def embed_url(self):
        if self.media_type == 'youtube':
            vid = self._youtube_id()
            return f'https://www.youtube-nocookie.com/embed/{vid}' if vid else ''
        return ''

class Book(models.Model):
    title  = models.CharField("Название", max_length=300)
    author = models.CharField("Автор", max_length=300, blank=True)
    year   = models.IntegerField("Год издания", null=True, blank=True)
    cover  = models.ImageField("Фото обложки", upload_to='books/', validators=[image_size], blank=True,
                               help_text="Показывается над каждым отрывком из этой книги.")

    class Meta:
        verbose_name        = "Книга"
        verbose_name_plural = "Книги"
        ordering            = ['author', 'title']

    def __str__(self):
        return ' — '.join(filter(None, (self.author, self.title)))

class ArchiveDocument(models.Model):
    legacy_source_id = models.PositiveIntegerField("ID на старом сайте", null=True, blank=True, unique=True)
    TYPES = [
        ('article',     _('Статья')),
        ('newspaper',   _('Газетная статья')),
        ('certificate', _('Награды')),
    ]
    title         = models.CharField("Заголовок", max_length=300)
    author        = models.CharField("Автор", max_length=300, blank=True,
                                    help_text="Имя автора. Если не указано, используется подпись из старого заголовка.")
    doc_type      = models.CharField("Тип", max_length=50, choices=TYPES, default='article')

    pub_date      = models.DateField(
        "Точная дата публикации",
        null=True, blank=True,
        help_text="Например: 1969-03-16 (год-месяц-день). Если дата неизвестна — оставьте пустым."
    )
    year          = models.IntegerField(
        "Год документа",
        null=True, blank=True,
        help_text="Заполняется автоматически из даты. Или введите вручную если дата неизвестна."
    )

    preview_image = models.ImageField("Обложка", upload_to='doc_previews/', validators=[image_size], blank=True)
    description   = models.TextField("Текст / описание", blank=True)
    file          = models.FileField(
        "Файл (PDF)", upload_to='documents/', blank=True,
        validators=[FileExtensionValidator(allowed_extensions=['pdf']),
                    MaxFileSizeValidator(PDF_MAX_MB), FileContentValidator('pdf')]
    )
    source        = models.CharField("Источник (издание)", max_length=200, blank=True)
    book          = models.ForeignKey(
        Book, on_delete=models.SET_NULL, null=True, blank=True,
        related_name='excerpts', verbose_name="Книга",
        help_text="Заполните, если материал — отрывок из книги."
    )
    pages         = models.CharField("Страницы", max_length=50, blank=True, default='', db_default='',
                                     help_text="Например: 75–77")
    created_at    = models.DateTimeField("Дата добавления", auto_now_add=True)

    class Meta:
        verbose_name        = "Документ"
        verbose_name_plural = "Архивные документы"
        ordering            = ['-year', '-pub_date', '-created_at']

    def save(self, *args, **kwargs):
        if self.pub_date and not self.year:
            self.year = self.pub_date.year
        super().save(*args, **kwargs)

    @property
    def display_title(self):
        return split_byline(self.title)[0]

    @property
    def display_author(self):
        return self.author or split_byline(self.title)[1] or legacy_source_author(self.source)

    @property
    def card_image(self):
        if self.preview_image:
            return self.preview_image
        photo = next(iter(self.archive_photos.all()), None)
        return photo.image if photo else None

    def __str__(self):
        date_str = self.pub_date.strftime("%d.%m.%Y") if self.pub_date else str(self.year or '?')
        return f"{self.get_doc_type_display()}: {self.title} ({date_str})"

class HistoryReference(models.Model):
    chapter = models.CharField("Страница истории", max_length=60)
    section = models.CharField("Подраздел", max_length=20, blank=True)
    document = models.ForeignKey(ArchiveDocument, on_delete=models.CASCADE, related_name='history_references', verbose_name="Материал архива")
    source_url = models.URLField("Исходная ссылка", blank=True)
    order = models.PositiveIntegerField("Порядок", default=0)

    class Meta:
        verbose_name = "Источник раздела истории"
        verbose_name_plural = "Источники разделов истории"
        ordering = ['order', 'pk']
        constraints = [models.UniqueConstraint(fields=['chapter', 'section', 'document'], name='unique_history_reference')]

    def __str__(self):
        return f'{self.chapter}: {self.document.display_title}'

class ArchivePhoto(models.Model):
    document = models.ForeignKey(
        ArchiveDocument,
        on_delete=models.CASCADE,
        related_name='archive_photos',
        verbose_name="Документ"
    )
    image   = models.ImageField("Фото", upload_to='archive_photos/', validators=[image_size])
    caption = models.CharField("Подпись к фото", max_length=300, blank=True)
    order   = models.IntegerField("Порядок", default=0)

    class Meta:
        verbose_name        = "Фото документа"
        verbose_name_plural = "Фото документов"
        ordering            = ['order']

    def __str__(self):
        return f"Фото к: {self.document.title}"

class TimelineEvent(models.Model):
    year         = models.IntegerField("Год")
    title        = models.CharField("Заголовок", max_length=300)
    description  = models.TextField("Описание")
    image        = models.ImageField("Фото", upload_to='timeline/', validators=[image_size], blank=True)
    is_milestone = models.BooleanField("Ключевое событие", default=False)

    class Meta:
        verbose_name        = "Событие"
        verbose_name_plural = "История (Timeline)"
        ordering            = ['year']

    @property
    def decade(self):
        return (self.year // 10) * 10

    def __str__(self):
        return f"{self.year} — {self.title}"


class News(models.Model):
    STATUS_CHOICES = [
        ('draft',     'Черновик'),
        ('published', 'Опубликовано'),
        ('hidden',    'Скрыто'),
    ]

    title       = models.CharField("Заголовок", max_length=300)
    slug        = models.SlugField(
        "URL (slug)", max_length=320, unique=True, blank=True,
        help_text="Заполняется автоматически из заголовка. Можно изменить вручную."
    )
    excerpt     = models.TextField(
        "Краткое описание (для превью)", blank=True,
        help_text="2-3 предложения. Показывается в списке новостей и в Open Graph при публикации в соцсетях."
    )
    content     = models.TextField(
        "Текст новости", blank=True,
        help_text=(
            "Поддерживаются теги форматирования:\n"
            "[жирный]...[/жирный] · [курсив]...[/курсив] · [заголовок]...[/заголовок] · "
            "[подзаголовок]...[/подзаголовок] · [абзац]...[/абзац] · [центр]...[/центр] · "
            "[по_ширине]...[/по_ширине] · [разделитель] · [ссылка:https://...] · "
            "[фото:1] · [фото:1 половина] · [фото_с_текстом:1]...[/фото_с_текстом]"
        )
    )

    image       = models.ImageField(
        "Обложка (загрузить фото)", upload_to='news/', validators=[image_size], blank=True,
        help_text="Рекомендуется: 1200×630 пикселей. Показывается в списке и в соцсетях."
    )
    image_url   = models.URLField(
        "Обложка (внешняя ссылка на фото)", blank=True,
        help_text="Если фото не загружать — можно указать прямую ссылку. "
                  "Загруженное фото важнее — внешняя ссылка используется только если нет загруженного."
    )

    is_event    = models.BooleanField(
        "Это анонс события / концерта", default=False,
        help_text="Включи, если новость — анонс концерта или мероприятия. Появится дата и кнопка билетов."
    )
    event_date  = models.DateField(
        "Дата события (концерта)", null=True, blank=True,
        help_text="Когда состоится концерт или мероприятие."
    )
    event_place = models.CharField(
        "Место проведения", max_length=300, blank=True,
        help_text="Например: Алматы, Дворец Республики"
    )
    ticket_url  = models.URLField(
        "Ссылка на покупку билетов", blank=True,
        help_text="Ссылка на сайт продажи билетов (kassir.kz, ticketon.kz и др.). "
                  "Откроется в новой вкладке. Встраивание не используется — просто кнопка."
    )

    status      = models.CharField(
        "Статус", max_length=20, choices=STATUS_CHOICES, default='draft',
        help_text="Черновик — невидим на сайте. Опубликовано — видят все. Скрыто — убрано временно."
    )
    published_at = models.DateTimeField(
        "Дата публикации", null=True, blank=True,
        help_text="Заполняется автоматически при первой публикации."
    )
    created_at  = models.DateTimeField("Создано", auto_now_add=True)
    updated_at  = models.DateTimeField("Обновлено", auto_now=True)

    class Meta:
        verbose_name        = "Новость"
        verbose_name_plural = "Новости"
        ordering            = ['-published_at', '-created_at']

    def __str__(self):
        return self.title

    def save(self, *args, **kwargs):
        if not self.slug:
            from django.utils.text import slugify
            import time
            base = slugify(self.title, allow_unicode=True)
            if not base:
                base = f"news-{int(time.time())}"
            slug = base
            n = 1
            while News.objects.filter(slug=slug).exclude(pk=self.pk).exists():
                slug = f"{base}-{n}"
                n += 1
            self.slug = slug
        if self.status == 'published' and not self.published_at:
            from django.utils import timezone
            self.published_at = timezone.now()
        super().save(*args, **kwargs)

    @property
    def cover_url(self):
        if self.image:
            return self.image.url
        return self.image_url or ''


class NewsPhoto(models.Model):
    news    = models.ForeignKey(
        News, on_delete=models.CASCADE, related_name='photos', verbose_name="Новость"
    )
    image   = models.ImageField("Фото", upload_to='news/photos/', validators=[image_size])
    caption = models.CharField("Подпись", max_length=300, blank=True)
    order   = models.IntegerField("Порядок", default=0)

    class Meta:
        verbose_name        = "Фото к новости"
        verbose_name_plural = "Фото к новости"
        ordering            = ['order']

    def __str__(self):
        return f"Фото к: {self.news.title}"
