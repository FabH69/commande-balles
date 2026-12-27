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
    path("materiel/", views.materiel, name="materiel"),
    path("materiel/vendre/", views.vendre, name="vendre"),
    path("materiel/<int:pk>/", views.vente, name="vente"),
    path("materiel/<int:pk>/modifier/", views.modifier_vente, name="modifier_vente"),
    path("materiel/<int:pk>/vendu/", views.vendu, name="vendu"),
    path("materiel/<int:pk>/supprimer/", views.supprimer_vente, name="supprimer_vente"),
    path("materiel/photo/<int:pk>/", views.photo_vente, name="photo_vente"),
    path("profil/", views.profil, name="profil"),
    path("messages/", views.messagerie, name="messagerie"),
    path("messages/<int:pk>/", views.conversation, name="conversation"),
    path("messages/<int:pk>/nouveaux/", views.nouveaux, name="nouveaux"),
    path("joueur/<int:pk>/bloquer/", views.bloquer, name="bloquer"),
    path("joueur/<int:pk>/signaler/", views.signaler, name="signaler"),
    path("notifications/abonner/", views.push_abonner, name="push_abonner"),
    path("notifications/desabonner/", views.push_desabonner, name="push_desabonner"),
    path("notifications/essai/", views.push_essai, name="push_essai"),
    path("sw.js", views.service_worker, name="service_worker"),
    path("manifest.webmanifest", views.manifeste, name="manifeste"),
    path("inscription/<str:code>/", views.inscription, name="inscription"),
    path("connexion/", auth_views.LoginView.as_view(
        template_name="partenaires/connexion.html", authentication_form=ConnexionForm,
        redirect_authenticated_user=True,
        next_page="partenaires:accueil"), name="connexion"),
    path("deconnexion/", auth_views.LogoutView.as_view(next_page="partenaires:connexion"), name="deconnexion"),
]
