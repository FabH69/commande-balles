import hashlib
import hmac
import json
import os
import shutil
import urllib.error
import tempfile
from datetime import time, timedelta
from pathlib import Path
from unittest import mock

from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from . import push
from .models import AbonnementPush, Annonce, Blocage, Invitation, Message, Participation, PhotoVente, Profil, Signalement, Vente


def joueur(nom, cl="30/1", staff=False, creneaux=None):
    u = get_user_model().objects.create_user(username=f"{nom.lower()}@club.fr", password="mdp-solide-2026", is_staff=staff)
    return Profil.objects.create(user=u, nom=nom, classement=cl, telephone="06 11 22 33 44", creneaux=creneaux or [])


def annonce(auteur, jeu="simple", jours=2, **kw):
    return Annonce.objects.create(auteur=auteur, date=timezone.localdate() + timedelta(days=jours), heure=time(19, 0),
                                  jeu=jeu, format="match", niveau_min="30/3", niveau_max="15/4", **kw)


class InscriptionTests(TestCase):
    def donnees(self, **kw):
        d = {"email": "Lea@Club.fr", "mot_de_passe": "raquette-jaune-77", "nom": "Léa P.", "classement": "30/2",
             "jeu": "simple", "format": "match", "creneaux": ["Sam matin"], "telephone": "0611223344",
             "majeur": "on", "accord": "on"}
        d.update(kw)
        return d

    def test_inscription_par_lien_du_club(self):
        inv = Invitation.objects.create()
        r = self.client.post(reverse("partenaires:inscription", args=[inv.code]), self.donnees())
        self.assertRedirects(r, reverse("partenaires:accueil"))
        p = Profil.objects.get()
        self.assertEqual(p.user.username, "lea@club.fr")
        self.assertEqual(p.creneaux, ["Sam matin"])
        self.assertEqual(p.club, "")

    def test_inscription_avec_club(self):
        inv = Invitation.objects.create()
        self.client.post(reverse("partenaires:inscription", args=[inv.code]), self.donnees(club="AS Grézieu Tennis"))
        self.assertEqual(Profil.objects.get().club, "AS Grézieu Tennis")

    def test_lien_inconnu_ou_ferme(self):
        inv = Invitation.objects.create(active=False)
        self.assertEqual(self.client.get(reverse("partenaires:inscription", args=[inv.code])).status_code, 404)
        self.assertEqual(self.client.get(reverse("partenaires:inscription", args=["nimporte"])).status_code, 404)

    def test_telephone_portable_controle(self):
        inv = Invitation.objects.create()
        url = reverse("partenaires:inscription", args=[inv.code])
        for faux in ["0411223344", "061122334", "06112233445", "06 11 22 33 4x", "0811223344"]:
            r = self.client.post(url, self.donnees(telephone=faux))
            self.assertContains(r, "10 chiffres commençant par 06 ou 07")
        self.assertFalse(Profil.objects.exists())
        self.client.post(url, self.donnees(telephone="07.11.22-33 44"))
        self.assertEqual(Profil.objects.get().telephone, "07 11 22 33 44")

    def test_plus_33_accepte(self):
        from .forms import normaliser_telephone
        self.assertEqual(normaliser_telephone("+33 6 11 22 33 44"), "06 11 22 33 44")

    def test_bouton_afficher_mot_de_passe(self):
        inv = Invitation.objects.create()
        r = self.client.get(reverse("partenaires:inscription", args=[inv.code]))
        self.assertContains(r, 'class="voir-mdp" aria-controls="id_mot_de_passe"')

    def test_majeur_obligatoire(self):
        inv = Invitation.objects.create()
        d = self.donnees()
        del d["majeur"]
        r = self.client.post(reverse("partenaires:inscription", args=[inv.code]), d)
        self.assertEqual(r.status_code, 200)
        self.assertFalse(Profil.objects.exists())

    def test_connexion_email_insensible_a_la_casse(self):
        joueur("Paul")
        r = self.client.post(reverse("partenaires:connexion"), {"username": "PAUL@club.fr", "password": "mdp-solide-2026"})
        self.assertRedirects(r, reverse("partenaires:accueil"))


class AccesTests(TestCase):
    def test_joueur_ne_voit_pas_balles(self):
        p = joueur("Paul")
        self.client.force_login(p.user)
        for url in ["/", "/balles/", "/balles/joueurs/", "/balles/commandes/1/", "/admin/"]:
            r = self.client.get(url)
            self.assertRedirects(r, reverse("partenaires:accueil"), fetch_redirect_response=False, msg_prefix=url)
        # Le suivi tennis reste accessible : chacun n'y voit que ses données.
        self.assertEqual(self.client.get("/tennis/").status_code, 200)

    def test_staff_garde_balles(self):
        p = joueur("Fabien", staff=True)
        self.client.force_login(p.user)
        self.assertEqual(self.client.get("/balles/").status_code, 200)
        self.assertEqual(self.client.get(reverse("partenaires:accueil")).status_code, 200)

    def test_anonyme_renvoye_vers_connexion(self):
        r = self.client.get(reverse("partenaires:accueil"))
        self.assertRedirects(r, reverse("partenaires:connexion") + "?next=" + reverse("partenaires:accueil"))

    def test_staff_sans_profil_doit_le_remplir(self):
        u = get_user_model().objects.create_user(username="admin", password="x", is_staff=True)
        self.client.force_login(u)
        self.assertRedirects(self.client.get(reverse("partenaires:accueil")), reverse("partenaires:profil"))


class AnnonceTests(TestCase):
    def setUp(self):
        self.auteur = joueur("Camille", creneaux=["Sam matin"])
        self.moi = joueur("Paul", creneaux=["Sam matin"])
        self.client.force_login(self.moi.user)

    def test_publier(self):
        r = self.client.post(reverse("partenaires:publier"), {
            "date": (timezone.localdate() + timedelta(days=1)).isoformat(), "heure": "10:00",
            "jeu": "double", "format": "match", "niveau_min": "15/4", "niveau_max": "30/2", "note": ""})
        a = Annonce.objects.get()
        self.assertRedirects(r, reverse("partenaires:annonce", args=[a.pk]) + "?nouvelle=1")
        self.assertEqual((a.niveau_min, a.niveau_max), ("30/2", "15/4"))  # remis dans l'ordre
        self.assertEqual(a.places, 3)
        page = self.client.get(reverse("partenaires:annonce", args=[a.pk]))
        self.assertContains(page, "https://wa.me/?text=")

    def test_date_passee_refusee(self):
        r = self.client.post(reverse("partenaires:publier"), {
            "date": (timezone.localdate() - timedelta(days=1)).isoformat(), "heure": "10:00",
            "jeu": "simple", "format": "match", "niveau_min": "30", "niveau_max": "30"})
        self.assertEqual(r.status_code, 200)
        self.assertFalse(Annonce.objects.exists())

    def test_partant_pourvoit_et_montre_le_numero(self):
        a = annonce(self.auteur)
        page = self.client.get(reverse("partenaires:annonce", args=[a.pk]))
        self.assertNotContains(page, "06 11 22 33 44")
        r = self.client.post(reverse("partenaires:partant", args=[a.pk]), follow=True)
        self.assertTrue(a.participations.filter(joueur=self.moi).exists())
        self.assertContains(r, "06 11 22 33 44")
        self.assertContains(r, "Pourvue")

    def test_pas_de_place_en_trop(self):
        a = annonce(self.auteur)
        Participation.objects.create(annonce=a, joueur=joueur("Julie"))
        self.client.post(reverse("partenaires:partant", args=[a.pk]))
        self.assertEqual(a.participations.count(), 1)

    def test_pas_partant_de_sa_propre_annonce(self):
        a = annonce(self.moi)
        self.client.post(reverse("partenaires:partant", args=[a.pk]))
        self.assertEqual(a.participations.count(), 0)

    def test_desister_et_annuler(self):
        a = annonce(self.auteur, jeu="double")
        self.client.post(reverse("partenaires:partant", args=[a.pk]))
        self.client.post(reverse("partenaires:desister", args=[a.pk]))
        self.assertEqual(a.participations.count(), 0)
        # Seul l'auteur peut annuler
        self.assertEqual(self.client.post(reverse("partenaires:annuler", args=[a.pk])).status_code, 404)
        mienne = annonce(self.moi)
        self.client.post(reverse("partenaires:annuler", args=[mienne.pk]))
        mienne.refresh_from_db()
        self.assertTrue(mienne.annulee)

    def test_filtres_accueil(self):
        annonce(self.auteur)
        hors = Annonce.objects.create(auteur=self.auteur, date=timezone.localdate() + timedelta(days=1), heure=time(9, 0),
                                      jeu="simple", format="match", niveau_min="15", niveau_max="0")
        r = self.client.get(reverse("partenaires:accueil") + "?f=niveau")
        self.assertEqual([a.pk for a in r.context["annonces"]], [Annonce.objects.exclude(pk=hors.pk).get().pk])
        r = self.client.get(reverse("partenaires:accueil") + "?f=mes")
        self.assertEqual(r.context["annonces"], [])

    def test_joueurs_proches_et_creneaux(self):
        joueur("Loin", cl="0")
        r = self.client.get(reverse("partenaires:joueurs"))
        noms = [j.nom for j in r.context["joueurs"]]
        self.assertEqual(noms, ["Camille"])
        self.assertEqual(r.context["joueurs"][0].communs, ["Sam matin"])
        self.assertNotContains(r, "06 11 22 33 44")
        r = self.client.get(reverse("partenaires:joueurs") + "?tous=1&c=Lun+soir")
        self.assertEqual(r.context["joueurs"], [])

    def test_club_modifiable_et_visible(self):
        r = self.client.get(reverse("partenaires:profil"))
        self.assertContains(r, "Club où je suis licencié(e)")
        p = self.moi
        self.client.post(reverse("partenaires:profil"), {
            "nom": p.nom, "classement": p.classement, "club": "TC Brindas", "jeu": p.jeu,
            "format": p.format, "creneaux": p.creneaux, "telephone": p.telephone})
        p.refresh_from_db()
        self.assertEqual(p.club, "TC Brindas")
        Profil.objects.filter(nom="Camille").update(club="AS Grézieu Tennis")
        self.assertContains(self.client.get(reverse("partenaires:joueurs")), "AS Grézieu Tennis")

    def test_telephone_controle_dans_profil(self):
        p = self.moi
        d = {"nom": p.nom, "classement": p.classement, "club": "", "jeu": p.jeu,
             "format": p.format, "creneaux": p.creneaux, "telephone": "01 23 45 67 89"}
        r = self.client.post(reverse("partenaires:profil"), d)
        self.assertContains(r, "10 chiffres commençant par 06 ou 07")
        p.refresh_from_db()
        self.assertEqual(p.telephone, "06 11 22 33 44")


def dechiffrer(corps, cle_tel, auth):
    """Ce que fait le téléphone à la réception (RFC 8291), pour vérifier le chiffrement."""
    sel, idlen = corps[:16], corps[20]
    as_public, chiffre = corps[21:21 + idlen], corps[21 + idlen:]
    ua_public = push._octets_publics(cle_tel.public_key())
    partage = cle_tel.exchange(ec.ECDH(), ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), as_public))
    h = lambda k, d: hmac.new(k, d, hashlib.sha256).digest()  # noqa: E731
    ikm = h(h(auth, partage), b"WebPush: info\x00" + ua_public + as_public + b"\x01")
    prk = h(sel, ikm)
    clair = AESGCM(h(prk, b"Content-Encoding: aes128gcm\x00\x01")[:16]).decrypt(
        h(prk, b"Content-Encoding: nonce\x00\x01")[:12], chiffre, None)
    return clair.rstrip(b"\x00")[:-1].decode()


class MessagerieTests(TestCase):
    def setUp(self):
        self.moi = joueur("Paul")
        self.lui = joueur("Camille")
        self.client.force_login(self.moi.user)
        dossier = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, dossier)
        reglage = override_settings(WEBPUSH_CLE=Path(dossier) / "cle.pem")
        reglage.enable()
        self.addCleanup(reglage.disable)
        push._cle_privee.cache_clear()
        self.addCleanup(push._cle_privee.cache_clear)
        envoi = mock.patch("partenaires.push._poster", return_value=201)
        self.webpush = envoi.start()
        self.addCleanup(envoi.stop)

    def url(self, p=None):
        return reverse("partenaires:conversation", args=[(p or self.lui).pk])

    def ecrire(self, texte="Samedi 10h ?", ajax=False):
        en_tetes = {"HTTP_X_REQUESTED_WITH": "fetch"} if ajax else {}
        return self.client.post(self.url(), {"texte": texte}, **en_tetes)

    def test_envoyer_et_lire(self):
        r = self.ecrire(ajax=True)
        self.assertEqual(r.json()["message"]["texte"], "Samedi 10h ?")
        m = Message.objects.get()
        self.assertIsNone(m.lu_le)
        # Côté destinataire : pastille, puis lu à l'ouverture
        self.client.force_login(self.lui.user)
        self.assertContains(self.client.get(reverse("partenaires:accueil")), 'id="pastille-nav">1<')
        liste = self.client.get(reverse("partenaires:messagerie"))
        self.assertContains(liste, "Samedi 10h ?")
        self.assertEqual(liste.context["conversations"][0].nb_non_lus, 1)
        page = self.client.get(reverse("partenaires:conversation", args=[self.moi.pk]))
        self.assertContains(page, "Samedi 10h ?")
        self.assertNotContains(page, "06 11 22 33 44")
        m.refresh_from_db()
        self.assertIsNotNone(m.lu_le)
        self.assertNotContains(self.client.get(reverse("partenaires:accueil")), "pastille-nav")

    def test_nouveaux_messages(self):
        self.ecrire("un")
        premier = Message.objects.get().pk
        self.ecrire("deux")
        self.client.force_login(self.lui.user)
        r = self.client.get(reverse("partenaires:nouveaux", args=[self.moi.pk]) + f"?apres={premier}")
        self.assertEqual([m["texte"] for m in r.json()["messages"]], ["deux"])
        self.assertFalse(Message.objects.filter(lu_le__isnull=True).exists())

    def test_notification_seulement_si_conversation_fermee(self):
        cle_tel, auth = self.abonner()
        self.ecrire()
        self.assertEqual(self.webpush.call_count, 1)
        endpoint, corps, entetes = self.webpush.call_args.args
        self.assertEqual(endpoint, "https://fcm.googleapis.com/fcm/send/abc")
        self.assertEqual(entetes["Content-Encoding"], "aes128gcm")
        self.assertTrue(entetes["Authorization"].startswith("vapid t="))
        self.assertEqual(json.loads(dechiffrer(corps, cle_tel, auth))["titre"], "Paul")
        # Camille a la conversation ouverte : pas de notification, la page se met à jour seule
        self.client.force_login(self.lui.user)
        self.client.get(reverse("partenaires:nouveaux", args=[self.moi.pk]))
        self.client.force_login(self.moi.user)
        self.ecrire("encore")
        self.assertEqual(self.webpush.call_count, 1)

    def abonner(self, endpoint="https://fcm.googleapis.com/fcm/send/abc"):
        """Abonnement d'un faux téléphone : renvoie sa clé privée et son secret, pour déchiffrer."""
        cle_tel, auth = ec.generate_private_key(ec.SECP256R1()), os.urandom(16)
        AbonnementPush.objects.create(profil=self.lui, endpoint=endpoint, auth=push.b64(auth),
                                      p256dh=push.b64(push._octets_publics(cle_tel.public_key())))
        return cle_tel, auth

    def test_abonnement_expire_supprime(self):
        self.abonner("https://web.push.apple.com/xyz")
        ab = AbonnementPush.objects.get()
        self.webpush.side_effect = urllib.error.HTTPError(ab.endpoint, 410, "Gone", {}, None)
        self.ecrire()
        self.assertTrue(Message.objects.exists())
        self.assertFalse(AbonnementPush.objects.filter(pk=ab.pk).exists())

    def test_erreur_reseau_ne_bloque_pas_le_message(self):
        self.abonner()
        self.webpush.side_effect = OSError("proxy")
        self.assertEqual(self.ecrire(ajax=True).status_code, 200)
        self.assertEqual(AbonnementPush.objects.count(), 1)

    def test_bloquer(self):
        # Écran de confirmation avec Annuler : rien n'est bloqué tant qu'on n'a pas confirmé
        page = self.client.get(reverse("partenaires:bloquer", args=[self.lui.pk]))
        self.assertContains(page, "Annuler")
        self.assertContains(page, f'href="{self.url()}"')
        self.assertFalse(Blocage.objects.exists())
        self.assertContains(self.client.get(reverse("partenaires:signaler", args=[self.lui.pk])), "Annuler")
        self.client.post(reverse("partenaires:bloquer", args=[self.lui.pk]))
        self.assertTrue(Blocage.objects.filter(par=self.moi, bloque=self.lui).exists())
        self.assertEqual(self.ecrire(ajax=True).status_code, 400)
        # Camille ne peut plus écrire à Paul non plus
        self.client.force_login(self.lui.user)
        r = self.client.post(self.url(self.moi), {"texte": "allo"}, HTTP_X_REQUESTED_WITH="fetch")
        self.assertEqual(r.status_code, 400)
        self.assertFalse(Message.objects.exists())
        # Débloquer
        self.client.force_login(self.moi.user)
        self.client.post(reverse("partenaires:bloquer", args=[self.lui.pk]))
        self.assertEqual(self.ecrire(ajax=True).status_code, 200)

    def test_signaler(self):
        r = self.client.post(reverse("partenaires:signaler", args=[self.lui.pk]),
                             {"motif": "messages", "details": "Insiste", "bloquer": "on"})
        self.assertRedirects(r, self.url())
        s = Signalement.objects.get()
        self.assertEqual((s.par, s.joueur, s.traite), (self.moi, self.lui, False))
        self.assertTrue(Blocage.objects.filter(par=self.moi, bloque=self.lui).exists())

    def test_pas_a_soi_meme_ni_vide_ni_rafale(self):
        self.assertRedirects(self.client.get(self.url(self.moi)), reverse("partenaires:messagerie"))
        self.assertEqual(self.ecrire("   ", ajax=True).status_code, 400)
        for i in range(20):
            self.ecrire(f"m{i}")
        self.assertEqual(self.ecrire("de trop", ajax=True).status_code, 400)
        self.assertEqual(Message.objects.count(), 20)

    def test_conversation_privee(self):
        self.ecrire("secret")
        autre = joueur("Julie")
        self.client.force_login(autre.user)
        r = self.client.get(reverse("partenaires:conversation", args=[self.moi.pk]))
        self.assertNotContains(r, "secret")
        self.assertEqual(self.client.get(reverse("partenaires:nouveaux", args=[self.moi.pk])).json(), {"messages": []})

    def test_abonnement_et_fichiers_appli(self):
        corps = {"endpoint": "https://fcm.googleapis.com/fcm/send/xyz", "keys": {"p256dh": "cle", "auth": "aut"}}
        r = self.client.post(reverse("partenaires:push_abonner"), json.dumps(corps), content_type="application/json")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(AbonnementPush.objects.get().profil, self.moi)
        self.client.post(reverse("partenaires:push_desabonner"), json.dumps({"endpoint": corps["endpoint"]}),
                         content_type="application/json")
        self.assertFalse(AbonnementPush.objects.exists())
        self.client.logout()
        self.assertEqual(self.client.get(reverse("partenaires:service_worker"))["Content-Type"], "application/javascript")
        self.assertEqual(self.client.get(reverse("partenaires:manifeste")).json()["display"], "standalone")

    def test_cle_publique_stable(self):
        cle = push.cle_publique()
        self.assertEqual(len(cle), 87)  # point P-256 non compressé, base64url sans « = »
        push._cle_privee.cache_clear()
        self.assertEqual(push.cle_publique(), cle)
        self.client.force_login(self.moi.user)
        self.assertContains(self.client.get(reverse("partenaires:profil")), cle)


@override_settings(ALLOWED_HOSTS=["fabh69.pythonanywhere.com"])
class LienInscriptionAdminTests(TestCase):
    def test_lien_complet_et_bouton_copier(self):
        from django.contrib.auth.models import User

        admin_user = User.objects.create_superuser("admin", "a@example.com", "x")
        self.client.force_login(admin_user)
        inv = Invitation.objects.create(libelle="Lien du club")
        attendu = f"/rejoindre/{inv.code}/"
        for url in ["/admin/partenaires/invitation/", f"/admin/partenaires/invitation/{inv.pk}/change/"]:
            r = self.client.get(url, HTTP_HOST="fabh69.pythonanywhere.com")
            self.assertContains(r, f'value="https://fabh69.pythonanywhere.com{attendu}"')
            self.assertContains(r, "Copier</button>")


@override_settings(ALLOWED_HOSTS=["fabh69.pythonanywhere.com"])
class LienCourtTests(TestCase):
    def test_adresse_courte_et_ancienne_adresse(self):
        inv = Invitation.objects.create(code="grezieu-2027")
        for url in ["/rejoindre/grezieu-2027/", "/partenaires/inscription/grezieu-2027/"]:
            r = self.client.get(url, HTTP_HOST="fabh69.pythonanywhere.com")
            self.assertContains(r, 'property="og:title"')
            self.assertContains(r, "https://fabh69.pythonanywhere.com/static/partenaires/icone-512.png")
        inv.active = False
        inv.save()
        self.assertEqual(self.client.get("/rejoindre/grezieu-2027/", HTTP_HOST="fabh69.pythonanywhere.com").status_code, 404)

    def test_mot_du_lien_trop_court_refuse(self):
        from django.core.exceptions import ValidationError

        with self.assertRaises(ValidationError):
            Invitation(code="ab").full_clean()


JPEG = b"\xff\xd8\xff\xe0" + b"0" * 200


class VenteMaterielTests(TestCase):
    def setUp(self):
        self.lea, self.tom = joueur("Lea"), joueur("Tom")
        self.client.force_login(self.lea.user)

    def photo(self, nom="r.jpg", contenu=JPEG):
        from django.core.files.uploadedfile import SimpleUploadedFile
        return SimpleUploadedFile(nom, contenu, content_type="image/jpeg")

    def publier(self, **kw):
        d = {"titre": "Pure Drive grip 2", "categorie": "raquette", "etat": "bon", "prix": "40", "description": "Cordée en 2025"}
        d.update(kw)
        return self.client.post(reverse("partenaires:vendre"), d)

    def test_publier_avec_photos(self):
        r = self.publier(photos=[self.photo(), self.photo("b.jpg")])
        v = Vente.objects.get()
        self.assertRedirects(r, reverse("partenaires:vente", args=[v.pk]) + "?nouvelle=1")
        self.assertEqual((v.auteur, v.prix, v.photos.count()), (self.lea, 40, 2))
        r = self.client.get(reverse("partenaires:photo_vente", args=[v.photos.first().pk]))
        self.assertEqual((r["Content-Type"], r.content), ("image/jpeg", JPEG))

    def test_photo_refusee_si_pas_une_image(self):
        r = self.publier(photos=[self.photo("x.jpg", b"<html>")])
        self.assertContains(r, "pas une photo")
        self.assertFalse(Vente.objects.exists())

    def test_trois_photos_maximum(self):
        r = self.publier(photos=[self.photo() for _ in range(4)])
        self.assertContains(r, "3 photos au maximum")

    def test_liste_et_filtres(self):
        Vente.objects.create(auteur=self.tom, titre="Sac Head", categorie="sac", prix=0)
        Vente.objects.create(auteur=self.tom, titre="Vieille raquette", categorie="raquette", prix=10, vendu=True)
        Vente.objects.create(auteur=self.tom, titre="Retirée", categorie="raquette", prix=10, retiree=True)
        r = self.client.get(reverse("partenaires:materiel"))
        self.assertContains(r, "Sac Head")
        self.assertContains(r, "À donner")
        self.assertNotContains(r, "Vieille raquette")
        self.assertNotContains(r, "Retirée")
        self.assertNotContains(self.client.get(reverse("partenaires:materiel") + "?f=raquette"), "Sac Head")
        self.assertContains(self.client.get(reverse("partenaires:materiel") + "?f=donner"), "Sac Head")

    def test_ecrire_au_vendeur_preremplit_le_message(self):
        v = Vente.objects.create(auteur=self.tom, titre="Sac Head", categorie="sac", prix=15)
        r = self.client.get(reverse("partenaires:vente", args=[v.pk]))
        self.assertContains(r, "Écrire au vendeur")
        self.assertNotContains(r, "C&#x27;est vendu")
        r = self.client.get(r.context["ecrire"])
        self.assertContains(r, "ton annonce « Sac Head » (15 €) m&#x27;intéresse")

    def test_seul_le_vendeur_modifie(self):
        v = Vente.objects.create(auteur=self.tom, titre="Sac Head", categorie="sac", prix=15)
        self.assertEqual(self.client.get(reverse("partenaires:modifier_vente", args=[v.pk])).status_code, 404)
        self.assertEqual(self.client.post(reverse("partenaires:vendu", args=[v.pk])).status_code, 404)
        self.assertEqual(self.client.post(reverse("partenaires:supprimer_vente", args=[v.pk])).status_code, 404)

    def test_modifier_retirer_photo_et_marquer_vendu(self):
        self.publier(photos=[self.photo()])
        v = Vente.objects.get()
        p = v.photos.get()
        self.client.post(reverse("partenaires:modifier_vente", args=[v.pk]), {
            "titre": "Pure Drive", "categorie": "raquette", "etat": "tres_bon", "prix": "35",
            "supprimer_photo": [str(p.pk)], "photos": [self.photo("n.jpg")]})
        v.refresh_from_db()
        self.assertEqual((v.titre, v.prix, v.photos.count()), ("Pure Drive", 35, 1))
        self.assertFalse(PhotoVente.objects.filter(pk=p.pk).exists())
        self.client.post(reverse("partenaires:vendu", args=[v.pk]))
        v.refresh_from_db()
        self.assertTrue(v.vendu)
        self.assertContains(self.client.get(reverse("partenaires:materiel") + "?f=mes"), "Vendu")

    def test_photos_reservees_aux_joueurs_connectes(self):
        v = Vente.objects.create(auteur=self.tom, titre="Sac", categorie="sac", prix=5)
        p = PhotoVente.objects.create(vente=v, donnees=JPEG)
        self.client.logout()
        self.assertEqual(self.client.get(reverse("partenaires:photo_vente", args=[p.pk])).status_code, 302)
