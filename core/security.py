import ipaddress
import logging
import time
from functools import wraps

from axes.signals import user_locked_out
from django.conf import settings
from django.contrib.auth.signals import user_logged_in, user_login_failed
from django.core.cache import cache
from django.core.mail import mail_admins
from django.dispatch import receiver
from django.http import HttpResponse
from django.utils import timezone
from django.utils.translation import gettext as _

log = logging.getLogger('security')

SEARCH_LIMIT, SEARCH_WINDOW = 120, 60
CONTACT_LIMIT, CONTACT_WINDOW = 5, 60 * 60
PASSWORD_RESET_LIMIT, PASSWORD_RESET_WINDOW = 5, 60 * 60


def client_ip(request):
    remote = request.META.get('REMOTE_ADDR') or ''
    proxies = settings.TRUSTED_PROXY_COUNT
    if proxies > 0:
        chain = [part.strip() for part in request.META.get('HTTP_X_FORWARDED_FOR', '').split(',') if part.strip()]
        if len(chain) >= proxies:
            try:
                return str(ipaddress.ip_address(chain[-proxies]))
            except ValueError:
                pass
    return remote


def _hit(name, window):
    now = time.time()
    key = f'{name}:{int(now // window)}'
    cache.add(key, 0, timeout=window)
    try:
        count = cache.incr(key)
    except ValueError:
        cache.set(key, 1, timeout=window)
        count = 1
    return count, int(window - now % window) + 1


def rate_limit(scope, limit, window, methods=None):
    def decorator(view):
        @wraps(view)
        def limited(request, *args, **kwargs):
            if methods is None or request.method in methods:
                address = client_ip(request)
                count, wait = _hit(f'limit:{scope}:{address}', window)
                if count > limit:
                    if count == limit + 1:
                        log.warning('request limit reached scope=%s ip=%s path=%s', scope, address, request.path)
                    response = HttpResponse(
                        _('Слишком много запросов. Попробуйте позже.'), status=429, content_type='text/plain; charset=utf-8',
                    )
                    response['Retry-After'] = str(wait)
                    return response
            return view(request, *args, **kwargs)
        return limited
    return decorator


def _agent(request):
    return (request.META.get('HTTP_USER_AGENT', '') if request else '')[:200]


def _notify_owner(subject, lines):
    mail_admins(subject, '\n'.join(lines), fail_silently=True)


@receiver(user_login_failed)
def note_failed_login(sender, credentials, request=None, **kwargs):
    address = client_ip(request) if request else '-'
    username = str(credentials.get('username', ''))[:150]
    log.warning('login failed user=%r ip=%s agent=%r', username, address, _agent(request))

    count, _wait = _hit('login-failures', settings.LOGIN_FAILURE_ALERT_WINDOW)
    if count == settings.LOGIN_FAILURE_ALERT_THRESHOLD:
        minutes = settings.LOGIN_FAILURE_ALERT_WINDOW // 60
        log.error('login failure spike: %s failures within %s minutes', count, minutes)
        _notify_owner('Всплеск неудачных входов', [
            f'За последние {minutes} мин. набралось {count} неудачных попыток входа на сайт.',
            f'Последняя попытка: логин {username!r}, адрес {address}.',
            f'Время: {timezone.localtime():%d.%m.%Y %H:%M}.',
            '',
            'Каждый адрес блокируется после нескольких ошибок подряд. Подробности — в журнале logs/security.log',
            'и в панели управления: Система → Неудачные входы.',
        ])


@receiver(user_locked_out)
def note_lockout(sender, request=None, username='', ip_address='', **kwargs):
    address = ip_address or (client_ip(request) if request else '-')
    if not cache.add(f'lockout-noted:{address}', 1, timeout=int(settings.AXES_COOLOFF_TIME.total_seconds())):
        return
    log.error('login locked ip=%s user=%r agent=%r', address, username, _agent(request))
    _notify_owner('Блокировка входа', [
        f'Адрес {address} заблокирован после {settings.AXES_FAILURE_LIMIT} неудачных попыток входа.',
        f'Последний логин, который пробовали: {username!r}.',
        f'Время: {timezone.localtime():%d.%m.%Y %H:%M}.',
        '',
        'Блокировка снимется сама через час. Если это были вы — подождите или выполните на сервере:',
        'python manage.py axes_reset',
    ])


@receiver(user_logged_in)
def note_login(sender, request, user, **kwargs):
    if user.is_staff:
        log.info('login ok user=%r ip=%s agent=%r', user.get_username(), client_ip(request), _agent(request))
