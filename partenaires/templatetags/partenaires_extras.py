from datetime import timedelta

from django import template
from django.utils import timezone
from django.utils.formats import date_format

register = template.Library()


@register.filter
def jour_relatif(d):
    """« Aujourd'hui », « Demain », sinon « Samedi 26 déc. »."""
    ajd = timezone.localdate()
    if d == ajd:
        return "Aujourd'hui"
    if d == ajd + timedelta(days=1):
        return "Demain"
    return date_format(d, "l j F").capitalize()


@register.filter
def implique(annonce, profil):
    """Vrai si le profil est l'auteur ou un partant de l'annonce."""
    return profil is not None and (annonce.auteur_id == profil.pk or annonce.contient(profil))


@register.filter
def participe(annonce, profil):
    """Vrai si le profil est inscrit comme partant."""
    return profil is not None and annonce.contient(profil)
