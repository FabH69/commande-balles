from django.contrib import admin

from .models import Cordage, Raquette, Session


class CordageInline(admin.TabularInline):
    model = Cordage
    extra = 0


@admin.register(Raquette)
class RaquetteAdmin(admin.ModelAdmin):
    list_display = ("__str__", "proprietaire", "plan_cordage", "active")
    list_filter = ("active", "proprietaire")
    inlines = [CordageInline]


@admin.register(Session)
class SessionAdmin(admin.ModelAdmin):
    list_display = ("date", "joueur", "type", "format", "duree", "adversaire", "score", "resultat")
    list_filter = ("type", "format", "resultat", "joueur")
    date_hierarchy = "date"


@admin.register(Cordage)
class CordageAdmin(admin.ModelAdmin):
    list_display = ("__str__", "raquette", "date_pose", "date_fin", "motif_fin")
    list_filter = ("motif_fin",)
