from django.contrib import admin
from django.urls import reverse
from django.utils.html import format_html
from django.utils.safestring import mark_safe

from .models import AbonnementPush, Annonce, Blocage, Invitation, Participation, PhotoVente, Profil, Signalement, Vente


def lien_complet(request, code):
    """Adresse complète du lien d'inscription, forme courte (https://site/rejoindre/CODE/)."""
    chemin = reverse("rejoindre", args=[code])
    hote = request.get_host()
    local = hote.split(":")[0] in ("127.0.0.1", "localhost", "testserver")
    schema = "https" if (request.is_secure() or not local) else request.scheme
    return f"{schema}://{hote}{chemin}"


BOUTON_COPIER = (
    '<button type="button" class="button" style="margin-left:8px;padding:4px 10px" '
    "onclick=\"var b=this,t=b.previousElementSibling;t.select();"
    "(navigator.clipboard?navigator.clipboard.writeText(t.value):Promise.reject())"
    ".catch(function(){document.execCommand('copy')})"
    ".finally(function(){b.textContent='Copié ✓';setTimeout(function(){b.textContent='Copier'},2000)});\">"
    "Copier</button>"
)


@admin.register(Invitation)
class InvitationAdmin(admin.ModelAdmin):
    list_display = ["libelle", "active", "lien", "cree_le"]
    readonly_fields = ["lien"]
    fields = ["libelle", "active", "code", "lien"]

    def get_queryset(self, request):
        # Garde la requête pour connaître l'adresse du site dans la colonne « lien ».
        self._requete = request
        return super().get_queryset(request)

    @admin.display(description="Lien à donner aux joueurs")
    def lien(self, obj):
        if not obj.pk:
            return "Enregistrez pour obtenir le lien."
        url = lien_complet(self._requete, obj.code)
        champ = format_html(
            '<input type="text" readonly value="{}" size="{}" onclick="this.select()" '
            'style="font-family:monospace;width:auto;max-width:none">',
            url,
            len(url) + 2,
        )
        return mark_safe(f'<span style="white-space:nowrap">{champ}{BOUTON_COPIER}</span>')


@admin.register(Profil)
class ProfilAdmin(admin.ModelAdmin):
    list_display = ["nom", "classement", "club", "jeu", "format", "telephone", "actif", "cree_le"]
    list_filter = ["actif", "club", "jeu", "format"]
    search_fields = ["nom", "club", "telephone", "user__email"]


class ParticipationInline(admin.TabularInline):
    model = Participation
    extra = 0


@admin.register(Annonce)
class AnnonceAdmin(admin.ModelAdmin):
    list_display = ["__str__", "jeu", "format", "niveau_min", "niveau_max", "annulee"]
    list_filter = ["annulee", "jeu", "format", "date"]
    inlines = [ParticipationInline]


@admin.register(Signalement)
class SignalementAdmin(admin.ModelAdmin):
    list_display = ["cree_le", "joueur", "par", "motif", "traite"]
    list_filter = ["traite", "motif"]
    list_editable = ["traite"]
    readonly_fields = ["par", "joueur", "motif", "details", "cree_le"]
    fields = ["joueur", "par", "motif", "details", "cree_le", "traite"]


@admin.register(Blocage)
class BlocageAdmin(admin.ModelAdmin):
    list_display = ["par", "bloque", "cree_le"]


@admin.register(AbonnementPush)
class AbonnementPushAdmin(admin.ModelAdmin):
    list_display = ["profil", "appareil", "cree_le"]
    readonly_fields = ["profil", "endpoint", "p256dh", "auth", "appareil", "cree_le"]


class PhotoVenteInline(admin.TabularInline):
    model = PhotoVente
    extra = 0
    fields = ["apercu", "cree_le"]
    readonly_fields = ["apercu", "cree_le"]

    @admin.display(description="photo")
    def apercu(self, obj):
        if not obj.pk:
            return ""
        return format_html('<img src="{}" style="max-height:90px">', reverse("partenaires:photo_vente", args=[obj.pk]))


@admin.register(Vente)
class VenteAdmin(admin.ModelAdmin):
    list_display = ["titre", "auteur", "categorie", "prix", "vendu", "retiree", "cree_le"]
    list_filter = ["vendu", "retiree", "categorie"]
    list_editable = ["retiree"]
    search_fields = ["titre", "auteur__nom"]
    readonly_fields = ["auteur", "cree_le"]
    inlines = [PhotoVenteInline]
