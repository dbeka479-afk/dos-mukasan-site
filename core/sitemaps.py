from django.contrib.sitemaps import Sitemap
from django.urls import reverse
from .models import EnsembleMember, ArchiveDocument


class StaticSitemap(Sitemap):
    changefreq = 'weekly'
    priority = 0.9

    def items(self):
        return ['core:home', 'core:history_idols', 'core:members',
                'core:gallery', 'core:music', 'core:archive']

    def location(self, item):
        return reverse(item)


class MemberSitemap(Sitemap):
    changefreq = 'monthly'
    priority = 0.7

    def items(self):
        return EnsembleMember.objects.all()

    def location(self, obj):
        return reverse('core:member_detail', args=[obj.pk])


class ArchiveSitemap(Sitemap):
    changefreq = 'monthly'
    priority = 0.6

    def items(self):
        return ArchiveDocument.objects.all()

    def location(self, obj):
        return reverse('core:archive_detail', args=[obj.pk])


sitemaps = {
    'static':   StaticSitemap,
    'members':  MemberSitemap,
    'archive':  ArchiveSitemap,
}
