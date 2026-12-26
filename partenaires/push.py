"""Notifications sur le téléphone (Web Push, norme VAPID).

La clé privée du site est créée automatiquement au premier usage, dans un fichier
hors du dépôt (réglage WEBPUSH_CLE, par défaut `.vapid-prive.pem` à la racine du
projet). Si on la perd, les joueurs doivent simplement réactiver les notifications.

Seuls Chrome / Android (fcm.googleapis.com) et Safari sur iPhone (web.push.apple.com)
sont joignables depuis un compte gratuit PythonAnywhere ; un échec d'envoi n'empêche
jamais le message d'être enregistré.
"""

import base64
import json
import logging
import os
from functools import lru_cache
from pathlib import Path

from django.conf import settings

logger = logging.getLogger(__name__)


def _chemin():
    return Path(getattr(settings, "WEBPUSH_CLE", Path(settings.BASE_DIR) / ".vapid-prive.pem"))


@lru_cache(maxsize=1)
def _vapid():
    from py_vapid import Vapid02

    chemin = _chemin()
    if chemin.exists():
        return Vapid02.from_file(str(chemin))
    v = Vapid02()
    v.generate_keys()
    chemin.parent.mkdir(parents=True, exist_ok=True)
    v.save_key(str(chemin))
    os.chmod(chemin, 0o600)
    return v


def cle_publique():
    """Clé publique au format attendu par PushManager.subscribe (base64url)."""
    from cryptography.hazmat.primitives import serialization

    brut = _vapid().public_key.public_bytes(serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint)
    return base64.urlsafe_b64encode(brut).rstrip(b"=").decode()


def _contact():
    contact = getattr(settings, "WEBPUSH_CONTACT", "")
    if contact:
        return contact
    hotes = [h for h in settings.ALLOWED_HOSTS if h not in ("127.0.0.1", "localhost", "*") and not h.startswith(".")]
    return f"https://{hotes[0]}" if hotes else "mailto:contact@example.com"


def envoyer(profil, titre, texte, url, tag=None):
    """Envoie la notification à tous les appareils du joueur. Renvoie le nombre d'envois réussis."""
    try:
        from pywebpush import WebPushException, webpush
    except ImportError:
        logger.warning("pywebpush absent : relancez deploiement/installer_pythonanywhere.sh")
        return 0

    from .models import AbonnementPush

    donnees = json.dumps({"titre": titre, "texte": texte, "url": url, "tag": tag or url})
    reussis = 0
    for ab in AbonnementPush.objects.filter(profil=profil):
        try:
            webpush(
                {"endpoint": ab.endpoint, "keys": {"p256dh": ab.p256dh, "auth": ab.auth}},
                data=donnees, vapid_private_key=_vapid(), vapid_claims={"sub": _contact()},
                ttl=24 * 3600, timeout=6, headers={"Urgency": "high"},
            )
            reussis += 1
        except WebPushException as e:
            code = getattr(e.response, "status_code", None)
            if code in (404, 410):  # abonnement expiré ou retiré par le joueur
                ab.delete()
            else:
                logger.warning("Notification non envoyée (%s) : %s", code, e)
        except Exception as e:  # réseau, proxy… : le message reste enregistré
            logger.warning("Notification non envoyée : %s", e)
    return reussis
