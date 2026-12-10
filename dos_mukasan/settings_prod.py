import os

from .env_checks import parse_allowed_hosts, require_strong_secret_key, whole_number
from .settings import *

DEBUG = False
SECRET_KEY = require_strong_secret_key(os.environ.get('DJANGO_SECRET_KEY'))
ALLOWED_HOSTS = parse_allowed_hosts(os.environ.get('ALLOWED_HOSTS', 'dos-mukasan.kz,www.dos-mukasan.kz'))

TRUSTED_PROXY_COUNT = whole_number('TRUSTED_PROXY_COUNT', os.environ.get('TRUSTED_PROXY_COUNT'), 1, 0, 5)

SECURE_SSL_REDIRECT             = True
SECURE_PROXY_SSL_HEADER         = ('HTTP_X_FORWARDED_PROTO', 'https')

SECURE_HSTS_SECONDS             = 31_536_000
SECURE_HSTS_INCLUDE_SUBDOMAINS  = True
SECURE_HSTS_PRELOAD             = True

SESSION_COOKIE_SECURE           = True
CSRF_COOKIE_SECURE              = True
SESSION_COOKIE_HTTPONLY         = True
CSRF_COOKIE_HTTPONLY            = True
LANGUAGE_COOKIE_SECURE          = True
SESSION_COOKIE_NAME             = '__Host-sessionid'
CSRF_COOKIE_NAME                = '__Host-csrftoken'

X_FRAME_OPTIONS                 = 'DENY'
SECURE_CONTENT_TYPE_NOSNIFF     = True

SECURE_REFERRER_POLICY          = 'strict-origin-when-cross-origin'
SECURE_CROSS_ORIGIN_OPENER_POLICY = 'same-origin'

STATIC_ROOT = BASE_DIR / 'staticfiles'
MEDIA_ROOT  = BASE_DIR / 'media'

MIDDLEWARE = [MIDDLEWARE[0], 'whitenoise.middleware.WhiteNoiseMiddleware', *MIDDLEWARE[1:]]
STORAGES = {
    "staticfiles": {
        "BACKEND": "whitenoise.storage.CompressedManifestStaticFilesStorage",
    },
    "default": {
        "BACKEND": "django.core.files.storage.FileSystemStorage",
    },
}

ADMINS = [os.environ.get('ADMIN_EMAIL', 'admin@dos-mukasan.kz')]
EMAIL_HOST = os.environ.get('EMAIL_HOST', '').strip()
if EMAIL_HOST:
    EMAIL_PORT = whole_number('EMAIL_PORT', os.environ.get('EMAIL_PORT'), 587, 1, 65535)
    EMAIL_HOST_USER = os.environ.get('EMAIL_HOST_USER', '')
    EMAIL_HOST_PASSWORD = os.environ.get('EMAIL_HOST_PASSWORD', '')
    EMAIL_USE_SSL = EMAIL_PORT == 465
    EMAIL_USE_TLS = not EMAIL_USE_SSL
    EMAIL_TIMEOUT = 10
    DEFAULT_FROM_EMAIL = os.environ.get('DEFAULT_FROM_EMAIL', EMAIL_HOST_USER or f'noreply@{ALLOWED_HOSTS[0]}')
    SERVER_EMAIL = DEFAULT_FROM_EMAIL
else:
    EMAIL_BACKEND = 'django.core.mail.backends.dummy.EmailBackend'

LOGGING = {
    'version': 1,
    'disable_existing_loggers': False,
    'formatters': {
        'plain': {'format': '%(asctime)s %(levelname)s %(name)s %(message)s'},
    },
    'handlers': {
        'console': {'class': 'logging.StreamHandler', 'formatter': 'plain'},
        'errors_file': {
            'level': 'ERROR',
            'class': 'logging.handlers.RotatingFileHandler',
            'filename': BASE_DIR / 'logs' / 'django_errors.log',
            'maxBytes': 2 * 1024 * 1024, 'backupCount': 5, 'delay': True, 'encoding': 'utf-8',
            'formatter': 'plain',
        },
        'security_file': {
            'class': 'logging.handlers.RotatingFileHandler',
            'filename': BASE_DIR / 'logs' / 'security.log',
            'maxBytes': 2 * 1024 * 1024, 'backupCount': 5, 'delay': True, 'encoding': 'utf-8',
            'formatter': 'plain',
        },
        'mail_admins': {
            'level': 'ERROR',
            'class': 'django.utils.log.AdminEmailHandler',
            'include_html': False,
        },
    },
    'loggers': {
        'django': {'handlers': ['console', 'errors_file'], 'level': 'WARNING', 'propagate': False},
        'django.request': {'handlers': ['console', 'errors_file', 'mail_admins'], 'level': 'ERROR', 'propagate': False},
        'django.security': {'handlers': ['console', 'security_file'], 'level': 'WARNING', 'propagate': False},
        'security': {'handlers': ['console', 'security_file'], 'level': 'INFO', 'propagate': False},
        'axes': {'handlers': ['console', 'security_file'], 'level': 'WARNING', 'propagate': False},
    },
}
