from django.urls import path, re_path
from django.views.generic.base import RedirectView
from . import views

app_name = 'core'

urlpatterns = [
    path('',                            views.home,                  name='home'),
    path('project/',                    views.project,               name='project'),
    path('about/',                      RedirectView.as_view(pattern_name='core:history_idols'), name='about'),
    path('about/rozhdenie/',            views.history_birth,         name='history_birth'),
    path('about/kumiry-molodezhi/',     views.history_idols,         name='history_idols'),
    path('about/predystoriya/',         views.history_prehistory,    name='history_prehistory'),
    path('about/priznanie/',            views.history_recognition,   name='history_recognition'),
    path('about/priznanie/smotry-konkursy-festivali/', views.history_recognition_reviews,    name='history_recognition_reviews'),
    path('about/priznanie/kontserty/',                 views.history_recognition_concerts,   name='history_recognition_concerts'),
    path('about/priznanie/sostav-ansamblya/',          views.history_recognition_lineup,     name='history_recognition_lineup'),
    path('about/priznanie/repertuar/',                 views.history_recognition_repertoire, name='history_recognition_repertoire'),
    path('about/v-zenite-slavy/',       views.history_glory,         name='history_glory'),
    path('about/slozhnyy-vybor/',       views.history_choice,        name='history_choice'),
    path('about/fenomen-ansamblya/',    views.history_phenomenon,    name='history_phenomenon'),
    path('about/yubileynye-kontserty/', views.history_anniversaries, name='history_anniversaries'),
    path('members/',                    views.members,               name='members'),
    path('members/<int:pk>/',           views.member_detail,         name='member_detail'),
    path('gallery/',                    views.gallery,               name='gallery'),
    path('music/',                      views.music,                 name='music'),
    path('news/',                       views.news_list,             name='news_list'),
    re_path(r'^news/(?P<slug>[\w-]+)/$', views.news_detail,          name='news_detail'),
    path('archive/',                    views.archive,               name='archive'),
    path('archive/<int:pk>/',           views.archive_detail,        name='archive_detail'),
    path('contact/',                    views.contact,               name='contact'),
    path('api/archive-autocomplete/',   views.archive_autocomplete,  name='archive_autocomplete'),
]
