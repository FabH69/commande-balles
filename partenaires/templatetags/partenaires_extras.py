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


@register.simple_tag
def nb_non_lus(user):
    """Nombre de messages reçus non lus, pour la pastille de la barre du bas."""
    from ..models import Profil
    from ..views import non_lus

    if not getattr(user, "is_authenticated", False):
        return 0
    p = Profil.objects.filter(user=user).first()
    return non_lus(p) if p else 0


@register.simple_tag
def cle_push():
    """Clé publique VAPID du site, pour abonner le téléphone aux notifications."""
    from ..push import cle_publique

    try:
        return cle_publique()
    except ImportError:  # bibliothèque des notifications pas encore installée : la page reste utilisable
        return ""


@register.filter
def balles(annonce):
    """Une balle par place à prendre : True = encore libre, False = déjà prise."""
    libres = annonce.places_libres
    return [i < libres for i in range(annonce.places)]
