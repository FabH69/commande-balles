from datetime import time, timedelta

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from .models import Annonce, Invitation, Participation, Profil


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

    def test_lien_inconnu_ou_ferme(self):
        inv = Invitation.objects.create(active=False)
        self.assertEqual(self.client.get(reverse("partenaires:inscription", args=[inv.code])).status_code, 404)
        self.assertEqual(self.client.get(reverse("partenaires:inscription", args=["nimporte"])).status_code, 404)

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
