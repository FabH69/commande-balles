"""Notifications sur le téléphone (Web Push, norme VAPID).

Écrit sans bibliothèque Web Push : seule `cryptography` est nécessaire (le compte
gratuit PythonAnywhere a peu de place disque). Chiffrement « aes128gcm » (RFC 8291 /
RFC 8188) et signature VAPID (RFC 8292) ; l'envoi passe par urllib, qui suit le proxy
de PythonAnywhere (variables https_proxy).

La clé privée du site est créée automatiquement au premier usage, dans un fichier
hors du dépôt (réglage WEBPUSH_CLE, par défaut `.vapid-prive.pem` à la racine du
projet). Si on la perd, les joueurs doivent simplement réactiver les notifications.

Seuls Chrome / Android (fcm.googleapis.com) et Safari sur iPhone (web.push.apple.com)
sont joignables depuis un compte gratuit PythonAnywhere ; un échec d'envoi n'empêche
jamais le message d'être enregistré.
"""

import base64
import hashlib
import hmac
import json
import logging
import os
import struct
import time
import urllib.error
import urllib.request
from functools import lru_cache
from pathlib import Path
from urllib.parse import urlsplit

from django.conf import settings

logger = logging.getLogger(__name__)


def b64(octets):
    return base64.urlsafe_b64encode(octets).rstrip(b"=").decode()


def deb64(texte):
    texte = texte.strip()
    return base64.urlsafe_b64decode(texte + "=" * (-len(texte) % 4))


def _chemin():
    return Path(getattr(settings, "WEBPUSH_CLE", Path(settings.BASE_DIR) / ".vapid-prive.pem"))


@lru_cache(maxsize=1)
def _cle_privee():
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric import ec

    chemin = _chemin()
    if chemin.exists():
        return serialization.load_pem_private_key(chemin.read_bytes(), password=None)
    cle = ec.generate_private_key(ec.SECP256R1())
    chemin.parent.mkdir(parents=True, exist_ok=True)
    chemin.write_bytes(cle.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                                         serialization.NoEncryption()))
    os.chmod(chemin, 0o600)
    return cle


def _octets_publics(cle_publique):
    from cryptography.hazmat.primitives import serialization

    return cle_publique.public_bytes(serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint)


def cle_publique():
    """Clé publique au format attendu par PushManager.subscribe (base64url)."""
    return b64(_octets_publics(_cle_privee().public_key()))


def _contact():
    contact = getattr(settings, "WEBPUSH_CONTACT", "")
    if contact:
        return contact
    hotes = [h for h in settings.ALLOWED_HOSTS if h not in ("127.0.0.1", "localhost", "*") and not h.startswith(".")]
    return f"https://{hotes[0]}" if hotes else "mailto:contact@example.com"


def _jeton_vapid(endpoint):
    """JWT ES256 signé avec la clé du site (en-tête Authorization: vapid t=…, k=…)."""
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.asymmetric import ec
    from cryptography.hazmat.primitives.asymmetric.utils import decode_dss_signature

    morceaux = urlsplit(endpoint)
    entete = b64(json.dumps({"typ": "JWT", "alg": "ES256"}, separators=(",", ":")).encode())
    revendications = b64(json.dumps({"aud": f"{morceaux.scheme}://{morceaux.netloc}",
                                     "exp": int(time.time()) + 12 * 3600, "sub": _contact()},
                                    separators=(",", ":")).encode())
    a_signer = f"{entete}.{revendications}".encode()
    r, s = decode_dss_signature(_cle_privee().sign(a_signer, ec.ECDSA(hashes.SHA256())))
    signature = r.to_bytes(32, "big") + s.to_bytes(32, "big")
    return f"vapid t={a_signer.decode()}.{b64(signature)}, k={cle_publique()}"


def _hmac(cle, donnees):
    return hmac.new(cle, donnees, hashlib.sha256).digest()


def chiffrer(texte, p256dh, auth, sel=None, cle_ephemere=None):
    """Chiffre le contenu pour le navigateur abonné (RFC 8291, codage aes128gcm)."""
    from cryptography.hazmat.primitives.asymmetric import ec
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM

    ua_public = deb64(p256dh)
    secret_auth = deb64(auth)
    as_prive = cle_ephemere or ec.generate_private_key(ec.SECP256R1())
    as_public = _octets_publics(as_prive.public_key())
    partage = as_prive.exchange(ec.ECDH(), ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), ua_public))
    ikm = _hmac(_hmac(secret_auth, partage), b"WebPush: info\x00" + ua_public + as_public + b"\x01")
    sel = sel or os.urandom(16)
    prk = _hmac(sel, ikm)
    cek = _hmac(prk, b"Content-Encoding: aes128gcm\x00\x01")[:16]
    nonce = _hmac(prk, b"Content-Encoding: nonce\x00\x01")[:12]
    chiffre = AESGCM(cek).encrypt(nonce, texte + b"\x02", None)
    return sel + struct.pack("!IB", 4096, len(as_public)) + as_public + chiffre


def _poster(endpoint, corps, entetes):
    requete = urllib.request.Request(endpoint, data=corps, headers=entetes, method="POST")
    with urllib.request.urlopen(requete, timeout=6) as reponse:
        return reponse.status


def envoyer(profil, titre, texte, url, tag=None):
    """Envoie la notification à tous les appareils du joueur. Renvoie le nombre d'envois réussis."""
    from .models import AbonnementPush

    donnees = json.dumps({"titre": titre, "texte": texte, "url": url, "tag": tag or url}).encode()
    reussis = 0
    for ab in AbonnementPush.objects.filter(profil=profil):
        try:
            corps = chiffrer(donnees, ab.p256dh, ab.auth)
            _poster(ab.endpoint, corps, {
                "Authorization": _jeton_vapid(ab.endpoint), "Content-Encoding": "aes128gcm",
                "Content-Type": "application/octet-stream", "TTL": str(24 * 3600), "Urgency": "high",
            })
            reussis += 1
        except urllib.error.HTTPError as e:
            if e.code in (404, 410):  # abonnement expiré ou retiré par le joueur
                ab.delete()
            else:
                logger.warning("Notification non envoyée (%s) : %s", e.code, e.read()[:200])
        except ImportError:
            logger.warning("Bibliothèque cryptography absente : relancez deploiement/installer_pythonanywhere.sh")
            return 0
        except Exception as e:  # réseau, proxy, abonnement mal formé… : le message reste enregistré
            logger.warning("Notification non envoyée : %s", e)
    return reussis
