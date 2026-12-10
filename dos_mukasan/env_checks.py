from django.core.exceptions import ImproperlyConfigured

MIN_SECRET_KEY_LENGTH = 50
DEVELOPMENT_KEY_PREFIXES = ('django-insecure-', 'django-dev-')
PLACEHOLDER_WORDS = ('замените', 'changeme', 'change-me', 'your-secret')
NEW_KEY_HINT = 'Generate one with: python -c "import secrets; print(secrets.token_urlsafe(64))"'


def require_strong_secret_key(value):
    key = (value or '').strip()
    lowered = key.lower()
    if not key:
        problem = 'is not set'
    elif lowered.startswith(DEVELOPMENT_KEY_PREFIXES):
        problem = 'is a development key and must not be used on the server'
    elif any(word in lowered for word in PLACEHOLDER_WORDS):
        problem = 'still holds the placeholder text from .env.example'
    elif len(key) < MIN_SECRET_KEY_LENGTH:
        problem = f'is too short ({len(key)} characters, at least {MIN_SECRET_KEY_LENGTH} required)'
    elif len(set(key)) < 20:
        problem = 'is not random enough'
    else:
        return key
    raise ImproperlyConfigured(f'DJANGO_SECRET_KEY {problem}. {NEW_KEY_HINT}')


def parse_allowed_hosts(value):
    hosts = [host.strip() for host in (value or '').split(',') if host.strip()]
    if not hosts:
        raise ImproperlyConfigured('ALLOWED_HOSTS is empty. List the site domains, separated by commas.')
    if '*' in hosts:
        raise ImproperlyConfigured('ALLOWED_HOSTS must list the real site domains; "*" accepts any address.')
    return hosts


def whole_number(name, value, default, lowest, highest):
    text = (value or '').strip()
    if not text:
        return default
    if not text.isascii() or not text.isdigit() or not lowest <= int(text) <= highest:
        raise ImproperlyConfigured(f'{name} must be a whole number from {lowest} to {highest}, got {text!r}.')
    return int(text)
