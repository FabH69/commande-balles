from django.urls import path

from . import views

app_name = "tennis"

urlpatterns = [
    path("", views.accueil, name="accueil"),
    path("seances/", views.sessions, name="sessions"),
    path("seances/nouvelle/", views.session_form, name="session_creer"),
    path("seances/<int:pk>/", views.session_form, name="session_modifier"),
    path("seances/<int:pk>/supprimer/", views.session_supprimer, name="session_supprimer"),
    path("raquettes/", views.raquettes, name="raquettes"),
    path("raquettes/nouvelle/", views.raquette_form, name="raquette_creer"),
    path("raquettes/<int:pk>/", views.raquette_detail, name="raquette_detail"),
    path("raquettes/<int:pk>/modifier/", views.raquette_form, name="raquette_modifier"),
    path("raquettes/<int:raquette_pk>/cordage/", views.cordage_form, name="cordage_creer"),
    path("cordages/<int:pk>/", views.cordage_form, name="cordage_modifier"),
    path("cordages/<int:pk>/casse/", views.cordage_casse, name="cordage_casse"),
    path("cordages/<int:pk>/supprimer/", views.cordage_supprimer, name="cordage_supprimer"),
    path("stats/", views.stats, name="stats"),
    path("stats/cordages/", views.stats_cordages, name="stats_cordages"),
]
