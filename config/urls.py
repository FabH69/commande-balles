from django.contrib import admin
from django.urls import include, path
from django.views.generic import RedirectView

admin.site.site_header = "Commandes de balles"
admin.site.site_title = "Commandes de balles"
admin.site.site_url = "/balles/"

urlpatterns = [
    path("admin/", admin.site.urls),
    path("partenaires/", include("partenaires.urls")),
    path("tennis/", include("jeu.urls")),
    # Même adresse que dans l'appli immo, pour garder les raccourcis du téléphone.
    path("balles/", include("commandes.urls")),
    path("", RedirectView.as_view(url="/balles/", permanent=False)),
]
