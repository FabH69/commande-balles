from django.contrib.auth import views as auth_views
from django.urls import path

from . import views
from .forms import ConnexionForm

app_name = "partenaires"

urlpatterns = [
    path("", views.accueil, name="accueil"),
    path("annonce/<int:pk>/", views.annonce, name="annonce"),
    path("annonce/<int:pk>/partant/", views.partant, name="partant"),
    path("annonce/<int:pk>/desister/", views.desister, name="desister"),
    path("annonce/<int:pk>/annuler/", views.annuler, name="annuler"),
    path("publier/", views.publier, name="publier"),
    path("joueurs/", views.joueurs, name="joueurs"),
    path("profil/", views.profil, name="profil"),
    path("inscription/<str:code>/", views.inscription, name="inscription"),
    path("connexion/", auth_views.LoginView.as_view(
        template_name="partenaires/connexion.html", authentication_form=ConnexionForm,
        redirect_authenticated_user=True,
        next_page="partenaires:accueil"), name="connexion"),
    path("deconnexion/", auth_views.LogoutView.as_view(next_page="partenaires:connexion"), name="deconnexion"),
]
