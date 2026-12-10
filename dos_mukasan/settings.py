import os
import secrets
import socket
from datetime import timedelta
from pathlib import Path

from django.urls import reverse_lazy
from django.utils.csp import CSP

BASE_DIR = Path(__file__).resolve().parent.parent


def _development_secret_key():
    key = os.environ.get('DJANGO_SECRET_KEY', '').strip()
    if key:
        return key
    path = BASE_DIR / '.dev-secret-key'
    try:
        key = path.read_text(encoding='utf-8').strip()
    except OSError:
        key = ''
    if not key:
        key = 'django-dev-' + secrets.token_urlsafe(64)
        try:
            path.write_text(key, encoding='utf-8')
        except OSError:
            pass
    return key


def _development_hosts():
    hosts = {'localhost', '127.0.0.1', '[::1]'}
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
            probe.connect(('10.255.255.255', 1))
            hosts.add(probe.getsockname()[0])
    except OSError:
        pass
    hosts.update(host.strip() for host in os.environ.get('DJANGO_DEV_HOSTS', '').split(',') if host.strip())
    return sorted(hosts)


SECRET_KEY = _development_secret_key()

DEBUG = True

ALLOWED_HOSTS = _development_hosts()

INSTALLED_APPS = [
    "unfold",
    "unfold.contrib.filters",
    "unfold.contrib.forms",
    "unfold.contrib.inlines",
    'modeltranslation',
    'django.contrib.admin',
    'django.contrib.auth',
    'django.contrib.contenttypes',
    'django.contrib.sessions',
    'django.contrib.messages',
    'django.contrib.staticfiles',
    'django.contrib.sitemaps',
    'auditlog',
    'axes',
    'core',
]

MIDDLEWARE = [
    'django.middleware.security.SecurityMiddleware',
    'core.middleware.BrowserRestrictionsMiddleware',
    'django.contrib.sessions.middleware.SessionMiddleware',
    'django.middleware.locale.LocaleMiddleware',
    'django.middleware.common.CommonMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware',
    'django.contrib.auth.middleware.AuthenticationMiddleware',
    'core.middleware.RequestSizeLimitMiddleware',
    'auditlog.middleware.AuditlogMiddleware',
    'django.contrib.messages.middleware.MessageMiddleware',
    'django.middleware.clickjacking.XFrameOptionsMiddleware',
    'axes.middleware.AxesMiddleware',
]

AUTHENTICATION_BACKENDS = [
    'axes.backends.AxesStandaloneBackend',
    'django.contrib.auth.backends.ModelBackend',
]

ROOT_URLCONF = 'dos_mukasan.urls'

TEMPLATES = [
    {
        'BACKEND': 'django.template.backends.django.DjangoTemplates',
        'DIRS': [BASE_DIR / 'templates'],
        'APP_DIRS': True,
        'OPTIONS': {
            'context_processors': [
                'django.template.context_processors.request',
                'django.template.context_processors.i18n',
                'django.contrib.auth.context_processors.auth',
                'django.contrib.messages.context_processors.messages',
            ],
        },
    },
]

WSGI_APPLICATION = 'dos_mukasan.wsgi.application'

DATABASES = {
    'default': {
        'ENGINE': 'django.db.backends.sqlite3',
        'NAME': BASE_DIR / 'db.sqlite3',
    }
}

AUTH_PASSWORD_VALIDATORS = [
    {
        'NAME': 'django.contrib.auth.password_validation.UserAttributeSimilarityValidator',
    },
    {
        'NAME': 'django.contrib.auth.password_validation.MinimumLengthValidator',
        'OPTIONS': {'min_length': 12},
    },
    {
        'NAME': 'django.contrib.auth.password_validation.CommonPasswordValidator',
    },
    {
        'NAME': 'django.contrib.auth.password_validation.NumericPasswordValidator',
    },
]

from django.utils.translation import gettext_lazy as _

LANGUAGE_CODE = 'ru'
LANGUAGES = [
    ('ru', _('Русский')),
    ('kk', _('Қазақша')),
    ('en', _('English')),
]
LOCALE_PATHS = [BASE_DIR / 'locale']

TIME_ZONE = 'Asia/Almaty'
USE_I18N = True
USE_TZ = True

STATIC_URL = '/static/'
STATIC_ROOT = BASE_DIR / 'staticfiles'
MEDIA_URL = '/media/'
MEDIA_ROOT = BASE_DIR / 'media'

DEFAULT_AUTO_FIELD = 'django.db.models.BigAutoField'

LOGIN_URL = 'admin:login'
LOGIN_REDIRECT_URL = 'core:home'

TRUSTED_PROXY_COUNT = 0

SESSION_COOKIE_AGE = 12 * 60 * 60
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = 'Lax'
CSRF_COOKIE_SAMESITE = 'Lax'
LANGUAGE_COOKIE_HTTPONLY = True
LANGUAGE_COOKIE_SAMESITE = 'Lax'
PASSWORD_RESET_TIMEOUT = 60 * 60

AXES_FAILURE_LIMIT = 5
AXES_COOLOFF_TIME = timedelta(hours=1)
AXES_LOCKOUT_PARAMETERS = ['ip_address']
AXES_RESET_ON_SUCCESS = True
AXES_CLIENT_IP_CALLABLE = 'core.security.client_ip'
AXES_ENABLE_ACCESS_FAILURE_LOG = True
AXES_SENSITIVE_PARAMETERS = ['password']
AXES_LOCKOUT_TEMPLATE = 'account/locked.html'
AXES_ENABLE_RETRY_AFTER_HEADER = True
AXES_VERBOSE = False

LOGIN_FAILURE_ALERT_THRESHOLD = 15
LOGIN_FAILURE_ALERT_WINDOW = 10 * 60
EMAIL_SUBJECT_PREFIX = '[Дос-Мукасан] '

MAX_BODY_BYTES_PUBLIC = 256 * 1024
MAX_BODY_BYTES_STAFF = 60 * 1024 * 1024

SECURE_CSP = {
    'default-src': [CSP.SELF],
    'script-src': [CSP.SELF, CSP.UNSAFE_INLINE],
    'style-src': [CSP.SELF, CSP.UNSAFE_INLINE, 'https://fonts.googleapis.com'],
    'font-src': [CSP.SELF, 'https://fonts.gstatic.com'],
    'img-src': [CSP.SELF, 'data:', 'https:'],
    'media-src': [CSP.SELF],
    'connect-src': [CSP.SELF],
    'frame-src': ['https://www.youtube-nocookie.com', 'https://www.openstreetmap.org'],
    'object-src': [CSP.NONE],
    'base-uri': [CSP.SELF],
    'form-action': [CSP.SELF],
    'frame-ancestors': [CSP.NONE],
}
PERMISSIONS_POLICY = 'camera=(), microphone=(), geolocation=(), payment=(), usb=()'

LOGGING = {
    'version': 1,
    'disable_existing_loggers': False,
    'formatters': {
        'security': {'format': '%(asctime)s %(levelname)s %(message)s'},
    },
    'handlers': {
        'security_console': {'class': 'logging.StreamHandler', 'formatter': 'security'},
    },
    'loggers': {
        'security': {'handlers': ['security_console'], 'level': 'INFO', 'propagate': False},
    },
}

UNFOLD = {
    "SITE_TITLE": "Дос-Мұқасан",
    "SITE_HEADER": "Панель управления",
    "SITE_URL": "/",
    "SHOW_HISTORY": True,
    "SHOW_VIEW_ON_SITE": True,
    "DASHBOARD_CALLBACK": "core.views.dashboard_callback",

    "COLORS": {
        "font": {
            "subtle-light":    "107 114 128",
            "subtle-dark":     "156 163 175",
            "default-light":   "75 85 99",
            "default-dark":    "209 213 219",
            "important-light": "17 24 39",
            "important-dark":  "243 244 246",
        },
        "primary": {
            "50":  "255 251 235",
            "100": "254 243 199",
            "200": "253 230 138",
            "300": "252 211 77",
            "400": "251 191 36",
            "500": "245 158 11",
            "600": "217 119 6",
            "700": "180 83 9",
            "800": "146 64 14",
            "900": "120 53 15",
            "950": "69 26 3",
        },
    },

    "SIDEBAR": {
        "show_search": True,
        "show_all_applications": False,
        "navigation": [
            {
                "title": "Сайт",
                "separator": True,
                "collapsible": False,
                "items": [
                    {
                        "title": "Открыть сайт",
                        "icon": "open_in_new",
                        "link": "/",
                        "new_window": True,
                    },
                    {
                        "title": "Дашборд",
                        "icon": "dashboard",
                        "link": reverse_lazy("admin:index"),
                    },
                ],
            },
            {
                "title": "Контент",
                "separator": True,
                "collapsible": False,
                "items": [
                    {
                        "title": "Новости",
                        "icon": "newspaper",
                        "link": reverse_lazy("admin:core_news_changelist"),
                    },
                    {
                        "title": "Участники",
                        "icon": "group",
                        "link": reverse_lazy("admin:core_ensemblemember_changelist"),
                    },
                    {
                        "title": "Песни",
                        "icon": "music_note",
                        "link": reverse_lazy("admin:core_song_changelist"),
                    },
                    {
                        "title": "Галерея",
                        "icon": "photo_library",
                        "link": reverse_lazy("admin:core_photo_changelist"),
                    },
                    {
                        "title": "Архив документов",
                        "icon": "folder_open",
                        "link": reverse_lazy("admin:core_archivedocument_changelist"),
                    },
                    {
                        "title": "Хронология",
                        "icon": "timeline",
                        "link": reverse_lazy("admin:core_timelineevent_changelist"),
                    },
                ],
            },
            {
                "title": "Система",
                "separator": True,
                "collapsible": True,
                "items": [
                    {
                        "title": "Пользователи",
                        "icon": "manage_accounts",
                        "link": reverse_lazy("admin:auth_user_changelist"),
                    },
                    {
                        "title": "Группы",
                        "icon": "groups",
                        "link": reverse_lazy("admin:auth_group_changelist"),
                    },
                    {
                        "title": "Журнал действий",
                        "icon": "history",
                        "link": reverse_lazy("admin:auditlog_logentry_changelist"),
                    },
                    {
                        "title": "Неудачные входы",
                        "icon": "gpp_maybe",
                        "link": reverse_lazy("admin:axes_accessfailurelog_changelist"),
                    },
                    {
                        "title": "Блокировки входа",
                        "icon": "lock_clock",
                        "link": reverse_lazy("admin:axes_accessattempt_changelist"),
                    },
                    {
                        "title": "Успешные входы",
                        "icon": "login",
                        "link": reverse_lazy("admin:axes_accesslog_changelist"),
                    },
                ],
            },
        ],
    },
}
