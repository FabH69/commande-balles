from django.contrib import admin
from django.utils.html import format_html

from .models import AbonnementPush, Annonce, Blocage, Invitation, Participation, Profil, Signalement


@admin.register(Invitation)
class InvitationAdmin(admin.ModelAdmin):
    list_display = ["libelle", "active", "lien", "cree_le"]
    readonly_fields = ["lien"]
    fields = ["libelle", "active", "code", "lien"]

    @admin.display(description="Lien à donner aux joueurs")
    def lien(self, obj):
        if not obj.pk:
            return "Enregistrez pour obtenir le lien."
        return format_html("<code>/partenaires/inscription/{}/</code> (à ajouter après l'adresse du site)", obj.code)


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
