from django.contrib import admin
from django.contrib.auth import views as auth_views
from django.urls import path, include, re_path
from django.conf import settings
from django.conf.urls.static import static
from django.conf.urls.i18n import i18n_patterns
from django.contrib.sitemaps.views import sitemap
from django.http import HttpResponse
from core.media import serve_media
from core.security import PASSWORD_RESET_LIMIT, PASSWORD_RESET_WINDOW, rate_limit
from core.sitemaps import sitemaps
from unfold.sites import UnfoldAdminSite

admin.site.__class__ = UnfoldAdminSite

admin.site.site_header = "Дос-Мукасан — Управление"
admin.site.site_title  = "Дос-Мукасан"

def robots_txt(request):
    lines = [
        "User-agent: *",
        "Allow: /",
        f"Sitemap: {request.scheme}://{request.get_host()}/sitemap.xml",
    ]
    return HttpResponse("\n".join(lines), content_type="text/plain")

password_reset = rate_limit('password-reset', PASSWORD_RESET_LIMIT, PASSWORD_RESET_WINDOW, methods=('POST',))(
    auth_views.PasswordResetView.as_view(
        template_name='account/password_reset_form.html',
        email_template_name='account/password_reset_email.txt',
        subject_template_name='account/password_reset_subject.txt',
    )
)

urlpatterns = [
    path('sitemap.xml', sitemap, {'sitemaps': sitemaps}, name='sitemap'),
    path('robots.txt', robots_txt),
    path('i18n/', include('django.conf.urls.i18n')),

    path('account/password-reset/', password_reset, name='password_reset'),
    path('account/password-reset/', password_reset, name='admin_password_reset'),
    path('account/password-reset/sent/',
         auth_views.PasswordResetDoneView.as_view(template_name='account/password_reset_done.html'),
         name='password_reset_done'),
    path('account/password-reset/complete/',
         auth_views.PasswordResetCompleteView.as_view(template_name='account/password_reset_complete.html'),
         name='password_reset_complete'),
    path('account/password-reset/<uidb64>/<token>/',
         auth_views.PasswordResetConfirmView.as_view(template_name='account/password_reset_confirm.html'),
         name='password_reset_confirm'),
]

urlpatterns += i18n_patterns(
    path('mukasan-panel/', admin.site.urls),
    path('', include('core.urls')),
    prefix_default_language=False,
)

urlpatterns += [
    re_path(r'^media/(?P<path>.*)$', serve_media),
]
if settings.DEBUG:
    urlpatterns += static(settings.STATIC_URL, document_root=settings.STATIC_ROOT)
