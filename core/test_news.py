from django.test import TestCase
from django.urls import reverse

from core.models import News


class NewsPagesTests(TestCase):
    def setUp(self):
        self.old = News.objects.create(title='Юбилей ансамбля', excerpt='Старая новость', status='published')
        self.new = News.objects.create(title='Арка в Алматы', content='[ссылка:https://example.com/arka]',
                                       status='published')
        self.draft = News.objects.create(title='Черновик не для сайта', status='draft')

    def test_slug_and_publish_date_are_filled_automatically(self):
        self.assertTrue(self.new.slug)
        self.assertIsNotNone(self.new.published_at)
        self.assertIsNone(self.draft.published_at)

    def test_list_shows_published_only(self):
        response = self.client.get(reverse('core:news_list'))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Юбилей ансамбля')
        self.assertContains(response, 'Арка в Алматы')
        self.assertNotContains(response, 'Черновик не для сайта')

    def test_article_page_opens_and_renders_link(self):
        response = self.client.get(reverse('core:news_detail', args=[self.new.slug]))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'https://example.com/arka')

    def test_draft_article_is_not_reachable(self):
        response = self.client.get(reverse('core:news_detail', args=[self.draft.slug]))
        self.assertEqual(response.status_code, 404)

    def test_home_window_shows_latest_published_news(self):
        response = self.client.get(reverse('core:home'))
        self.assertContains(response, 'id="newsToast"')
        self.assertContains(response, 'data-news="%s"' % self.new.slug)
        self.assertContains(response, reverse('core:news_detail', args=[self.new.slug]))

    def test_home_has_no_window_without_published_news(self):
        News.objects.update(status='hidden')
        response = self.client.get(reverse('core:home'))
        self.assertNotContains(response, 'id="newsToast"')

    def test_footer_links_to_news(self):
        response = self.client.get(reverse('core:members'))
        self.assertContains(response, 'href="%s"' % reverse('core:news_list'))
