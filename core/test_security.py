import io
import os
import re
import secrets
import subprocess
import sys
from pathlib import Path
from unittest import mock

from axes.models import AccessAttempt
from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from django.core import mail
from django.core.cache import cache
from django.core.exceptions import ImproperlyConfigured, ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.forms import modelform_factory
from django.shortcuts import resolve_url
from django.test import Client, RequestFactory, SimpleTestCase, TestCase, override_settings
from django.urls import reverse
from django.utils.html import escapejs
from PIL import Image

from core import security, validators
from core.models import ArchiveDocument, EnsembleMember, MemberPhoto, Song
from dos_mukasan.env_checks import parse_allowed_hosts, require_strong_secret_key, whole_number
from dos_mukasan.settings import _development_hosts

MODEL_BACKEND = 'django.contrib.auth.backends.ModelBackend'
GOOD_PASSWORD = 'Kobyz-Dombra-1967-Alatau'


def png_bytes():
    buffer = io.BytesIO()
    Image.new('RGB', (2, 2), 'red').save(buffer, 'PNG')
    return buffer.getvalue()


def make_user(username='boss', staff=True, email=''):
    return get_user_model().objects.create_user(
        username, email=email, password=GOOD_PASSWORD, is_staff=staff, is_superuser=staff,
    )


class SecretKeyRulesTests(SimpleTestCase):
    def test_weak_or_leaked_keys_are_refused(self):
        weak = [
            None,
            '',
            'замените-на-случайную-строку-50-символов',
            'django-insecure-' + secrets.token_urlsafe(64),
            'django-dev-' + secrets.token_urlsafe(64),
            'short-but-random-9fK2',
            'a' * 80,
        ]
        for key in weak:
            with self.subTest(key=key), self.assertRaises(ImproperlyConfigured):
                require_strong_secret_key(key)

    def test_long_random_key_is_accepted(self):
        key = secrets.token_urlsafe(64)
        self.assertEqual(require_strong_secret_key(key), key)


class AllowedHostsRulesTests(SimpleTestCase):
    def test_hosts_are_split_and_trimmed(self):
        self.assertEqual(parse_allowed_hosts(' dos-mukasan.kz, www.dos-mukasan.kz ,'), ['dos-mukasan.kz', 'www.dos-mukasan.kz'])

    def test_wildcard_or_empty_list_is_refused(self):
        for value in ('*', 'dos-mukasan.kz,*', '', ' , '):
            with self.subTest(value=value), self.assertRaises(ImproperlyConfigured):
                parse_allowed_hosts(value)


class EnvironmentNumberRulesTests(SimpleTestCase):
    def test_number_is_read_and_the_default_covers_an_unset_value(self):
        self.assertEqual(whole_number('TRUSTED_PROXY_COUNT', ' 2 ', 1, 0, 5), 2)
        for unset in (None, '', '  '):
            self.assertEqual(whole_number('TRUSTED_PROXY_COUNT', unset, 1, 0, 5), 1)

    def test_typos_and_out_of_range_values_are_refused(self):
        for value in ('one', '-1', '1.5', '6', '１', '1 2'):
            with self.subTest(value=value), self.assertRaises(ImproperlyConfigured):
                whole_number('TRUSTED_PROXY_COUNT', value, 1, 0, 5)


class DevelopmentSettingsTests(SimpleTestCase):
    def test_local_settings_answer_only_to_this_computer(self):
        hosts = _development_hosts()
        self.assertNotIn('*', hosts)
        self.assertIn('localhost', hosts)
        self.assertFalse([host for host in hosts if host.startswith('.')])

    def test_extra_local_host_names_come_from_the_environment(self):
        with mock.patch.dict(os.environ, {'DJANGO_DEV_HOSTS': ' demo.example , '}):
            self.assertIn('demo.example', _development_hosts())


class SourceHygieneTests(SimpleTestCase):
    def test_no_secret_key_is_written_in_the_settings_file(self):
        source = (Path(settings.BASE_DIR) / 'dos_mukasan' / 'settings.py').read_text(encoding='utf-8')
        self.assertIsNone(re.search(r'''SECRET_KEY\s*=\s*['"]''', source))

    def test_local_secret_file_is_kept_out_of_git(self):
        ignored = (Path(settings.BASE_DIR) / '.gitignore').read_text(encoding='utf-8').split()
        self.assertIn('.dev-secret-key', ignored)


class ProductionSettingsTests(SimpleTestCase):
    def manage(self, *args, **env):
        clean = {k: v for k, v in os.environ.items() if not k.startswith(('DJANGO_', 'ALLOWED_', 'ADMIN_', 'EMAIL_'))}
        clean.update({'PYTHONIOENCODING': 'utf-8'}, **env)
        return subprocess.run(
            [sys.executable, 'manage.py', *args, '--settings=dos_mukasan.settings_prod'],
            cwd=settings.BASE_DIR, env=clean, capture_output=True, encoding='utf-8', errors='replace', timeout=180,
        )

    def test_deploy_check_passes_with_a_strong_key(self):
        result = self.manage('check', '--deploy', '--fail-level', 'WARNING', DJANGO_SECRET_KEY=secrets.token_urlsafe(64))
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_server_refuses_to_start_with_a_missing_weak_or_development_key(self):
        for key in (None, 'too-short', 'django-dev-' + secrets.token_urlsafe(64)):
            with self.subTest(key=key):
                env = {} if key is None else {'DJANGO_SECRET_KEY': key}
                result = self.manage('check', **env)
                self.assertNotEqual(result.returncode, 0)
                self.assertIn('DJANGO_SECRET_KEY', result.stderr)

    def test_server_refuses_a_wildcard_host_list(self):
        result = self.manage('check', DJANGO_SECRET_KEY=secrets.token_urlsafe(64), ALLOWED_HOSTS='*')
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('ALLOWED_HOSTS', result.stderr)

    def test_server_refuses_a_mistyped_proxy_count(self):
        result = self.manage('check', DJANGO_SECRET_KEY=secrets.token_urlsafe(64), TRUSTED_PROXY_COUNT='many')
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('TRUSTED_PROXY_COUNT', result.stderr)

    def test_production_switches_are_locked_down(self):
        code = (
            "from django.conf import settings as s;"
            "print('FLAGS', s.DEBUG, s.SECURE_SSL_REDIRECT, s.SESSION_COOKIE_SECURE,"
            " s.CSRF_COOKIE_SECURE, s.SESSION_COOKIE_HTTPONLY, s.SECURE_HSTS_SECONDS >= 31536000, '*' in s.ALLOWED_HOSTS);"
            "print('COOKIES', s.SESSION_COOKIE_NAME, s.CSRF_COOKIE_NAME, s.SESSION_COOKIE_SAMESITE, s.CSRF_COOKIE_HTTPONLY)"
        )
        result = self.manage('shell', '-c', code, DJANGO_SECRET_KEY=secrets.token_urlsafe(64))
        self.assertEqual(result.returncode, 0, result.stderr)
        lines = result.stdout.splitlines()
        flags = [line for line in lines if line.startswith('FLAGS')][-1]
        self.assertEqual(flags, 'FLAGS False True True True True True False')
        cookies = [line for line in lines if line.startswith('COOKIES')][-1]
        self.assertEqual(cookies, 'COOKIES __Host-sessionid __Host-csrftoken Lax True')


class ClientIpTests(SimpleTestCase):
    def request(self, remote='203.0.113.9', forwarded=None):
        extra = {'REMOTE_ADDR': remote}
        if forwarded is not None:
            extra['HTTP_X_FORWARDED_FOR'] = forwarded
        return RequestFactory().get('/', **extra)

    @override_settings(TRUSTED_PROXY_COUNT=0)
    def test_forwarded_header_is_ignored_without_a_trusted_proxy(self):
        self.assertEqual(security.client_ip(self.request(forwarded='1.2.3.4')), '203.0.113.9')

    @override_settings(TRUSTED_PROXY_COUNT=1)
    def test_address_added_by_the_trusted_proxy_wins_over_a_spoofed_one(self):
        request = self.request(remote='10.0.0.1', forwarded='6.6.6.6, 198.51.100.7')
        self.assertEqual(security.client_ip(request), '198.51.100.7')

    @override_settings(TRUSTED_PROXY_COUNT=2)
    def test_two_proxies_are_skipped_from_the_right(self):
        request = self.request(remote='10.0.0.1', forwarded='6.6.6.6, 198.51.100.7, 172.16.0.1')
        self.assertEqual(security.client_ip(request), '198.51.100.7')

    @override_settings(TRUSTED_PROXY_COUNT=1)
    def test_garbage_or_missing_header_falls_back_to_the_connection_address(self):
        self.assertEqual(security.client_ip(self.request(forwarded='<script>')), '203.0.113.9')
        self.assertEqual(security.client_ip(self.request()), '203.0.113.9')


class AdminAccessTests(TestCase):
    def setUp(self):
        cache.clear()
        self.index = reverse('admin:index')
        self.staff = make_user()

    def test_anonymous_visitor_is_sent_to_the_login_page(self):
        response = self.client.get(self.index)
        self.assertEqual(response.status_code, 302)
        self.assertIn('login', response['Location'])

    def test_ordinary_account_cannot_open_the_admin(self):
        self.client.force_login(make_user('reader', staff=False), backend=MODEL_BACKEND)
        self.assertEqual(self.client.get(self.index).status_code, 302)

    def test_staff_signs_in_with_login_and_password_alone(self):
        response = self.client.post(reverse('admin:login'), {
            'username': 'boss', 'password': GOOD_PASSWORD, 'next': self.index,
        }, REMOTE_ADDR='203.0.113.70')
        self.assertRedirects(response, self.index, fetch_redirect_response=False)
        self.assertEqual(self.client.get(self.index).status_code, 200)

    def test_wrong_password_keeps_the_admin_closed(self):
        response = self.client.post(reverse('admin:login'), {
            'username': 'boss', 'password': 'wrong-password', 'next': self.index,
        }, REMOTE_ADDR='203.0.113.71')
        self.assertEqual(response.status_code, 200)
        self.assertNotIn('_auth_user_id', self.client.session)

    def test_login_page_offers_the_password_reset(self):
        self.assertContains(self.client.get(reverse('admin:login')), reverse('password_reset'))


@override_settings(ADMINS=['owner@example.com'], TRUSTED_PROXY_COUNT=0)
class LoginProtectionTests(TestCase):
    def setUp(self):
        cache.clear()
        self.staff = make_user()
        self.login_url = reverse('admin:login')

    def attempt(self, password='wrong-password', username='boss', ip='203.0.113.50', client=None):
        return (client or self.client).post(
            self.login_url, {'username': username, 'password': password, 'next': reverse('admin:index')},
            REMOTE_ADDR=ip,
        )

    def test_failed_login_is_written_to_the_security_log_without_the_password(self):
        with self.assertLogs('security', level='WARNING') as log:
            self.attempt(password='Secret-Guess-123')
        text = '\n'.join(log.output)
        self.assertIn('boss', text)
        self.assertIn('203.0.113.50', text)
        self.assertNotIn('Secret-Guess-123', text)

    def test_successful_staff_login_is_written_to_the_security_log(self):
        with self.assertLogs('security', level='INFO') as log:
            response = self.attempt(password=GOOD_PASSWORD)
        self.assertEqual(response.status_code, 302)
        self.assertIn('boss', '\n'.join(log.output))

    def test_address_is_locked_after_too_many_wrong_passwords(self):
        for _ in range(settings.AXES_FAILURE_LIMIT):
            self.attempt()
        response = self.attempt(password=GOOD_PASSWORD)
        self.assertEqual(response.status_code, 429)
        self.assertNotIn('_auth_user_id', self.client.session)

    def test_lock_applies_to_the_attacker_address_only(self):
        for _ in range(settings.AXES_FAILURE_LIMIT):
            self.attempt()
        response = self.attempt(password=GOOD_PASSWORD, ip='198.51.100.20', client=Client())
        self.assertEqual(response.status_code, 302)

    def test_owner_is_emailed_when_an_address_gets_locked(self):
        for _ in range(settings.AXES_FAILURE_LIMIT + 4):
            self.attempt()
        locked = [m for m in mail.outbox if 'блокиров' in m.subject.lower()]
        self.assertEqual(len(locked), 1)
        self.assertEqual(locked[0].to, ['owner@example.com'])
        self.assertIn('203.0.113.50', locked[0].body)

    def test_attempted_passwords_are_not_stored_with_the_attempt(self):
        self.attempt(password='Almost-Right-Password-1')
        self.attempt(password='Almost-Right-Password-2')
        stored = ' '.join(f'{a.post_data} {a.get_data}' for a in AccessAttempt.objects.all())
        self.assertTrue(AccessAttempt.objects.exists())
        self.assertNotIn('Almost-Right-Password', stored)

    @override_settings(LOGIN_FAILURE_ALERT_THRESHOLD=4)
    def test_owner_gets_one_email_when_failures_spike_across_many_addresses(self):
        for n in range(6):
            self.attempt(ip=f'198.51.100.{n + 1}', client=Client())
        spikes = [m for m in mail.outbox if 'всплеск' in m.subject.lower()]
        self.assertEqual(len(spikes), 1)
        self.assertEqual(spikes[0].to, ['owner@example.com'])


class PasswordStorageTests(TestCase):
    def test_password_is_stored_only_as_a_slow_salted_hash(self):
        user = make_user()
        self.assertNotIn(GOOD_PASSWORD, user.password)
        algorithm, iterations = user.password.split('$')[:2]
        self.assertEqual(algorithm, 'pbkdf2_sha256')
        self.assertGreaterEqual(int(iterations), 600_000)
        self.assertTrue(user.check_password(GOOD_PASSWORD))

    def test_short_common_or_numeric_passwords_are_refused(self):
        for password in ('Short1!aB', 'password12345', '123456789012'):
            with self.subTest(password=password), self.assertRaises(ValidationError):
                validate_password(password)
        validate_password(GOOD_PASSWORD)

    def test_login_session_is_short_and_hidden_from_scripts(self):
        self.assertTrue(settings.SESSION_COOKIE_HTTPONLY)
        self.assertIn(settings.SESSION_COOKIE_SAMESITE, ('Lax', 'Strict'))
        self.assertLessEqual(settings.SESSION_COOKIE_AGE, 12 * 60 * 60)


@override_settings(TRUSTED_PROXY_COUNT=0)
class PasswordResetTests(TestCase):
    def setUp(self):
        cache.clear()
        self.user = make_user(email='boss@example.com')

    def request_link(self, email='boss@example.com'):
        return self.client.post(reverse('password_reset'), {'email': email})

    def emailed_link(self):
        return re.search(r'https?://[^/]+(/account/password-reset/\S+)', mail.outbox[-1].body).group(1)

    def test_link_sets_a_new_password_once_and_then_stops_working(self):
        self.assertRedirects(self.request_link(), reverse('password_reset_done'))
        self.assertEqual(len(mail.outbox), 1)
        link = self.emailed_link()

        form_page = self.client.get(link, follow=True)
        self.assertTrue(form_page.context['validlink'])
        new_password = 'Zhetigen-Sybyzgy-2026-Almaty'
        done = self.client.post(form_page.redirect_chain[-1][0], {'new_password1': new_password, 'new_password2': new_password})
        self.assertRedirects(done, reverse('password_reset_complete'))
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password(new_password))

        reused = Client().get(link, follow=True)
        self.assertFalse(reused.context['validlink'])

    def test_unknown_address_gets_the_same_answer_and_no_email(self):
        self.assertRedirects(self.request_link('nobody@example.com'), reverse('password_reset_done'))
        self.assertEqual(mail.outbox, [])

    def test_link_expires_within_an_hour(self):
        self.assertLessEqual(settings.PASSWORD_RESET_TIMEOUT, 60 * 60)

    def test_reset_requests_are_rate_limited(self):
        statuses = [self.request_link('nobody@example.com').status_code for _ in range(8)]
        self.assertEqual(statuses[0], 302)
        self.assertEqual(statuses[-1], 429)


@override_settings(TRUSTED_PROXY_COUNT=0)
class ContactFormTests(TestCase):
    def setUp(self):
        cache.clear()
        self.url = reverse('core:contact')
        self.valid = {'name': 'Айгуль', 'email': 'aigul@example.com', 'subject': 'Архив', 'message': 'Здравствуйте!'}

    def post(self, **changes):
        return self.client.post(self.url, {**self.valid, **changes})

    def test_valid_message_is_accepted(self):
        self.assertTrue(self.post().context['success'])

    def test_server_rejects_what_the_browser_checks_would_have_stopped(self):
        cases = {
            'email': 'not-an-email',
            'name': 'x' * 201,
            'subject': 'x' * 301,
            'message': 'x' * 5001,
        }
        for field, value in cases.items():
            with self.subTest(field=field):
                response = self.post(**{field: value})
                self.assertFalse(response.context['success'])
                self.assertIn(field, response.context['form'].errors)

    def test_blank_and_line_break_tricks_are_rejected(self):
        self.assertIn('message', self.post(message='   \n ').context['form'].errors)
        self.assertIn('name', self.post(name='Имя\r\nBcc: victim@example.com').context['form'].errors)
        self.assertIn('subject', self.post(subject='Тема\nBcc: victim@example.com').context['form'].errors)

    def test_rejected_text_comes_back_escaped(self):
        response = self.post(email='bad', name='<script>alert(1)</script>')
        self.assertNotContains(response, '<script>alert(1)</script>')
        self.assertContains(response, '&lt;script&gt;alert(1)&lt;/script&gt;')

    def test_bot_filling_the_hidden_field_is_logged_and_gets_nothing(self):
        with self.assertLogs('security', level='WARNING') as log:
            response = self.post(website='http://spam.example')
        self.assertIn('contact', '\n'.join(log.output).lower())
        self.assertEqual(response.status_code, 200)

    def test_form_cannot_be_posted_from_another_site(self):
        self.assertEqual(Client(enforce_csrf_checks=True).post(self.url, self.valid).status_code, 403)

    def test_one_address_cannot_flood_the_form(self):
        statuses = [self.post().status_code for _ in range(8)]
        self.assertEqual(statuses[0], 200)
        self.assertEqual(statuses[-1], 429)


@override_settings(TRUSTED_PROXY_COUNT=0)
class CrossOriginTests(TestCase):
    foreign = 'https://evil.example'

    def setUp(self):
        cache.clear()
        ArchiveDocument.objects.create(title='Алатау', year=1969)

    def grants(self, response):
        return [name for name in response.headers if name.lower().startswith('access-control-')]

    def test_no_answer_grants_access_to_another_site(self):
        urls = [reverse('core:home'), reverse('core:archive_autocomplete') + '?q=Алатау', reverse('core:contact'),
                resolve_url(settings.LOGIN_URL), '/robots.txt', '/sitemap.xml']
        for url in urls:
            with self.subTest(url=url):
                response = self.client.get(url, HTTP_ORIGIN=self.foreign)
                self.assertEqual(response.status_code, 200)
                self.assertEqual(self.grants(response), [])

    def test_permission_question_from_another_site_is_not_approved(self):
        for url in (reverse('core:archive_autocomplete'), reverse('core:contact'), resolve_url(settings.LOGIN_URL)):
            with self.subTest(url=url):
                response = self.client.options(
                    url, HTTP_ORIGIN=self.foreign,
                    HTTP_ACCESS_CONTROL_REQUEST_METHOD='POST', HTTP_ACCESS_CONTROL_REQUEST_HEADERS='content-type',
                )
                self.assertEqual(self.grants(response), [])

    def test_form_posted_from_another_site_is_refused_even_with_a_valid_token(self):
        client = Client(enforce_csrf_checks=True)
        url = reverse('core:contact')
        client.get(url)
        form = {'name': 'Айгуль', 'email': 'aigul@example.com', 'message': 'Здравствуйте!',
                'csrfmiddlewaretoken': client.cookies['csrftoken'].value}
        self.assertEqual(client.post(url, form, HTTP_ORIGIN='http://testserver').status_code, 200)
        self.assertEqual(client.post(url, form, HTTP_ORIGIN=self.foreign).status_code, 403)


@override_settings(TRUSTED_PROXY_COUNT=0)
class SearchLimitTests(TestCase):
    def setUp(self):
        cache.clear()
        ArchiveDocument.objects.create(title='Алатау', year=1969)

    def test_search_answers_normally_and_ignores_oversized_queries(self):
        url = reverse('core:archive_autocomplete')
        self.assertEqual(len(self.client.get(url, {'q': 'Алатау'}).json()), 1)
        self.assertEqual(self.client.get(url, {'q': 'А' * 500}).json(), [])
        page = self.client.get(reverse('core:archive'), {'q': 'А' * 500})
        self.assertEqual(page.status_code, 200)
        self.assertLessEqual(len(page.context['search_query']), 100)

    def test_one_address_cannot_hammer_the_search(self):
        url = reverse('core:archive_autocomplete')
        statuses = [self.client.get(url, {'q': 'а'}).status_code for _ in range(security.SEARCH_LIMIT + 1)]
        self.assertEqual(statuses[0], 200)
        self.assertEqual(statuses[-1], 429)
        blocked = self.client.get(url, {'q': 'а'})
        self.assertIn('Retry-After', blocked.headers)
        self.assertEqual(self.client.get(url, {'q': 'а'}, REMOTE_ADDR='198.51.100.77').status_code, 200)


class AdminPathDisclosureTests(TestCase):
    def setUp(self):
        self.admin_path = reverse('admin:index')
        self.member = EnsembleMember.objects.create(name='Тест', role='Вокал')

    def empty_pages(self):
        EnsembleMember.objects.all().delete()
        return [reverse('core:members'), reverse('core:gallery'), reverse('core:music')]

    def test_robots_file_does_not_point_at_the_admin(self):
        robots = self.client.get('/robots.txt').content.decode()
        self.assertNotIn(self.admin_path.strip('/'), robots)
        self.assertIn('Sitemap:', robots)

    def test_visitors_never_see_admin_links(self):
        detail = self.client.get(reverse('core:member_detail', args=[self.member.pk]))
        self.assertNotContains(detail, self.admin_path)
        for url in self.empty_pages():
            with self.subTest(url=url):
                self.assertNotContains(self.client.get(url), self.admin_path)

    def test_staff_still_get_their_shortcuts(self):
        self.client.force_login(make_user(), backend=MODEL_BACKEND)
        detail = self.client.get(reverse('core:member_detail', args=[self.member.pk]))
        self.assertContains(detail, self.admin_path)
        for url in self.empty_pages():
            with self.subTest(url=url):
                self.assertContains(self.client.get(url), self.admin_path)


class StoredTextEscapingTests(TestCase):
    def test_markup_in_a_biography_is_shown_as_text(self):
        member = EnsembleMember.objects.create(
            name='Тест', role='Вокал', bio_full='<script>alert(1)</script>[жирный]<img src=x onerror=alert(2)>[/жирный]',
        )
        response = self.client.get(reverse('core:member_detail', args=[member.pk]))
        self.assertNotContains(response, '<script>alert(1)</script>')
        self.assertNotContains(response, '<img src=x onerror=alert(2)>')
        self.assertContains(response, '&lt;script&gt;alert(1)&lt;/script&gt;')
        self.assertContains(response, '<strong>&lt;img src=x onerror=alert(2)&gt;</strong>')

    def test_photo_caption_cannot_break_out_of_the_click_handler(self):
        member = EnsembleMember.objects.create(name='Тест', role='Вокал', bio_full='Текст')
        caption = "O'Neil');alert(document.domain);//"
        MemberPhoto.objects.create(member=member, image='members/gallery/a.jpg', caption=caption)
        html = self.client.get(reverse('core:member_detail', args=[member.pk])).content.decode()
        handlers = re.findall(r'onclick="(openMemberLb\([^"]*)"', html)
        self.assertTrue(handlers)
        for handler in handlers:
            self.assertNotIn('&#x27;', handler)
            self.assertIn(escapejs(caption), handler)

    def test_search_text_is_echoed_escaped(self):
        payload = '"><script>alert(1)</script>'
        for url in (reverse('core:archive'), reverse('core:gallery')):
            with self.subTest(url=url):
                response = self.client.get(url, {'q': payload, 'category': payload, 'type': payload, 'sort': payload})
                self.assertEqual(response.status_code, 200)
                self.assertNotContains(response, '<script>alert(1)</script>')


class UploadRulesTests(TestCase):
    def errors(self, instance, field):
        try:
            instance.full_clean()
        except ValidationError as error:
            return error.message_dict.get(field, [])
        return []

    def test_audio_must_really_be_audio(self):
        fake = SimpleUploadedFile('song.mp3', b'<html><script>alert(1)</script></html>', content_type='audio/mpeg')
        self.assertTrue(self.errors(Song(title='x', audio_file=fake), 'audio_file'))
        for name, head in (('a.mp3', b'ID3\x03\x00\x00\x00\x00\x00\x21'), ('b.mp3', b'\xff\xfb\x90\x64\x00'),
                           ('c.ogg', b'OggS\x00\x02'), ('d.wav', b'RIFF\x24\x00\x00\x00WAVEfmt '),
                           ('e.flac', b'fLaC\x00\x00\x00\x22'), ('f.m4a', b'\x00\x00\x00\x20ftypM4A ')):
            with self.subTest(name=name):
                real = SimpleUploadedFile(name, head + b'\x00' * 64, content_type='audio/mpeg')
                self.assertEqual(self.errors(Song(title='x', audio_file=real), 'audio_file'), [])

    def test_document_must_really_be_a_pdf(self):
        fake = SimpleUploadedFile('paper.pdf', b'MZ\x90\x00 this is a program', content_type='application/pdf')
        self.assertTrue(self.errors(ArchiveDocument(title='x', file=fake), 'file'))
        real = SimpleUploadedFile('paper.pdf', b'%PDF-1.7\n%\xe2\xe3\xcf\xd3\n', content_type='application/pdf')
        self.assertEqual(self.errors(ArchiveDocument(title='x', file=real), 'file'), [])

    def test_oversized_files_are_refused(self):
        too_big = SimpleUploadedFile('big.bin', b'0' * (1024 * 1024 + 1))
        with self.assertRaises(ValidationError):
            validators.MaxFileSizeValidator(1)(too_big)
        validators.MaxFileSizeValidator(1)(SimpleUploadedFile('ok.bin', b'0' * 1024))

    def test_every_upload_field_has_a_size_limit(self):
        limits = {}
        for model in (EnsembleMember, MemberPhoto, Song, ArchiveDocument):
            for field in model._meta.get_fields():
                if getattr(field, 'upload_to', None):
                    sizes = [v.megabytes for v in field.validators if isinstance(v, validators.MaxFileSizeValidator)]
                    self.assertTrue(sizes, f'{model.__name__}.{field.name} has no size limit')
                    limits[f'{model.__name__}.{field.name}'] = sizes[0]
        self.assertLessEqual(limits['EnsembleMember.photo'], 10)
        self.assertLessEqual(limits['Song.audio_file'], 50)
        self.assertLessEqual(limits['ArchiveDocument.file'], 50)

    def test_picture_field_accepts_real_pictures_only(self):
        Form = modelform_factory(EnsembleMember, fields=['name', 'role', 'photo'])
        data = {'name': 'Тест', 'role': 'Вокал'}
        for name, body in (('x.jpg', b'<svg xmlns="http://www.w3.org/2000/svg" onload="alert(1)"/>'),
                           ('x.svg', b'<svg xmlns="http://www.w3.org/2000/svg" onload="alert(1)"/>'),
                           ('x.html', b'<script>alert(1)</script>'), ('x.php', b'<?php echo 1; ?>')):
            with self.subTest(name=name):
                form = Form(data, {'photo': SimpleUploadedFile(name, body, content_type='image/jpeg')})
                self.assertIn('photo', form.errors)
        ok = Form(data, {'photo': SimpleUploadedFile('ok.png', png_bytes(), content_type='image/png')})
        self.assertTrue(ok.is_valid(), ok.errors)

    def test_visitors_cannot_send_large_request_bodies(self):
        big = b'x' * (settings.MAX_BODY_BYTES_PUBLIC + 1)
        response = self.client.post(reverse('core:contact'), big, content_type='application/octet-stream')
        self.assertEqual(response.status_code, 413)

    def test_files_already_on_the_site_do_not_block_saving(self):
        self.assertEqual(self.errors(Song(title='x', audio_file='music/not-on-disk.mp3'), 'audio_file'), [])


class ResponseHeaderTests(TestCase):
    def test_public_pages_load_no_scripts_from_other_sites(self):
        html = self.client.get(reverse('core:home')).content.decode()
        self.assertEqual(re.findall(r'<script[^>]+src="(?:https?:)?//[^"]+"', html), [])

    def test_public_pages_carry_a_content_security_policy(self):
        policy = self.client.get(reverse('core:home'))['Content-Security-Policy']
        for part in ("default-src 'self'", "object-src 'none'", "base-uri 'self'", "form-action 'self'", "frame-ancestors 'none'"):
            self.assertIn(part, policy)
        script_rule = next(rule for rule in policy.split(';') if rule.strip().startswith('script-src'))
        self.assertNotIn('http', script_rule)
        self.assertNotIn('unsafe-eval', script_rule)

    def test_pages_cannot_be_framed_or_content_sniffed(self):
        response = self.client.get(reverse('core:home'))
        self.assertEqual(response['X-Frame-Options'], 'DENY')
        self.assertEqual(response['X-Content-Type-Options'], 'nosniff')
        self.assertIn(response['Referrer-Policy'], ('same-origin', 'strict-origin-when-cross-origin'))
        for feature in ('camera=()', 'microphone=()', 'geolocation=()', 'payment=()'):
            self.assertIn(feature, response['Permissions-Policy'])

    def test_admin_keeps_its_own_scripts_working(self):
        self.client.force_login(make_user(), backend=MODEL_BACKEND)
        response = self.client.get(reverse('admin:index'))
        self.assertEqual(response.status_code, 200)
        self.assertNotIn('Content-Security-Policy', response)

    def test_error_page_does_not_describe_the_site_internals(self):
        response = self.client.get('/no-such-page/')
        self.assertEqual(response.status_code, 404)
        for leak in ('URLconf', 'Traceback', 'settings.py', 'DEBUG'):
            self.assertNotContains(response, leak, status_code=404)


class ServiceFileExposureTests(TestCase):
    def test_database_backups_and_configuration_are_not_downloadable(self):
        paths = [
            '/db.sqlite3', '/.env', '/.env.example', '/.git/config', '/.gitignore', '/cleanup-recovery.zip',
            '/requirements.txt', '/manage.py', '/logs/django_errors.log', '/logs/security.log',
            '/media/../db.sqlite3', '/media/%2e%2e/db.sqlite3', '/media/..%2fdb.sqlite3', '/media/..%5cdb.sqlite3',
            '/media/../dos_mukasan/settings.py', '/static/../db.sqlite3', '/media/',
        ]
        for path in paths:
            with self.subTest(path=path):
                self.assertIn(self.client.get(path).status_code, (400, 404))


class LoginPageTests(TestCase):
    def test_sign_in_and_reset_pages_load_nothing_from_other_sites(self):
        for url in (resolve_url(settings.LOGIN_URL), reverse('password_reset'), reverse('password_reset_done')):
            with self.subTest(url=url):
                response = self.client.get(url)
                self.assertEqual(response.status_code, 200)
                html = response.content.decode()
                self.assertEqual(re.findall(r'''(?:src|href)=["'](?:https?:)?//[^"']+''', html), [])
                self.assertRegex(html, r'name="robots" content="(noindex|NONE)')
