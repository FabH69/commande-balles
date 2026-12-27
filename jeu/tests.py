from datetime import date, timedelta
from decimal import Decimal

from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse

from .models import Cordage, Raquette, Session, heures


class SuiviTennisTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user("fabien", password="motdepasse")
        self.client.force_login(self.user)
        self.raq = Raquette.objects.create(proprietaire=self.user, marque="Babolat", modele="Pure Aero")
        self.j = date.today() - timedelta(days=30)

    def seance(self, jours, duree=90, **kw):
        return Session.objects.create(joueur=self.user, date=self.j + timedelta(days=jours), duree=duree,
                                      raquette=self.raq, **kw)

    def test_heures(self):
        self.assertEqual(heures(95), "1 h 35")
        self.assertEqual(heures(120), "2 h")
        self.assertEqual(heures(45), "45 min")

    def test_temps_de_jeu_par_cordage(self):
        c1 = Cordage.objects.create(raquette=self.raq, nom="RPM Blast", tension_montants=Decimal("24"), date_pose=self.j)
        self.seance(1)
        self.seance(5, 60)
        # Nouveau cordage par le formulaire : l'ancien est clos automatiquement.
        r = self.client.post(reverse("tennis:cordage_creer", args=[self.raq.pk]), {
            "nom": "ALU Power", "tension_montants": "23", "date_pose": (self.j + timedelta(days=10)).isoformat(),
        })
        self.assertRedirects(r, self.raq.get_absolute_url())
        c1.refresh_from_db()
        self.assertEqual(c1.date_fin, self.j + timedelta(days=10))
        self.seance(12, 120)
        c2 = self.raq.cordage_actuel
        self.assertEqual(c2.nom, "ALU Power")
        self.assertEqual(c1.minutes_jeu, 150)
        self.assertEqual(c2.minutes_jeu, 120)

    def test_casse(self):
        c = Cordage.objects.create(raquette=self.raq, nom="RPM", tension_montants=Decimal("24"), date_pose=self.j)
        self.client.post(reverse("tennis:cordage_casse", args=[c.pk]))
        c.refresh_from_db()
        self.assertEqual(c.date_fin, date.today())
        self.assertEqual(c.motif_fin, "casse")
        self.assertIsNone(self.raq.cordage_actuel)
        r = self.client.get(reverse("tennis:stats_cordages"))
        self.assertContains(r, "RPM")

    def test_saisie_match(self):
        r = self.client.post(reverse("tennis:session_creer"), {
            "date": date.today().isoformat(), "duree": "90", "type": "match", "format": "double",
            "raquette": self.raq.pk, "tournoi": "TMC", "adversaire": "Karim / Hugo",
            "classement_adversaire": "15/4", "partenaire": "Paul", "score": "6/4 6/3", "resultat": "victoire",
        })
        self.assertRedirects(r, reverse("tennis:accueil"))
        s = Session.objects.get()
        self.assertEqual(s.categorie, "double")
        self.assertEqual(s.libelle_type, "Match double")

    def test_entrainement_ignore_champs_match(self):
        self.client.post(reverse("tennis:session_creer"), {
            "date": date.today().isoformat(), "duree": "60", "type": "entrainement", "format": "simple",
            "score": "6/0", "resultat": "victoire",
        })
        s = Session.objects.get()
        self.assertEqual((s.score, s.resultat), ("", ""))

    def test_stats_et_pages(self):
        self.seance(29, 90)
        self.seance(29, 60, type="match", format="simple")
        for periode in ("semaine", "mois", "annee"):
            r = self.client.get(reverse("tennis:stats"), {"periode": periode})
            self.assertEqual(r.status_code, 200)
        self.assertContains(r, "2 h 30")
        for nom in ("accueil", "sessions", "raquettes", "session_creer"):
            self.assertEqual(self.client.get(reverse(f"tennis:{nom}")).status_code, 200)

    def test_donnees_privees(self):
        autre = User.objects.create_user("autre", password="x")
        raq = Raquette.objects.create(proprietaire=autre, marque="Head", modele="Speed")
        s = Session.objects.create(joueur=autre, date=date.today(), duree=60)
        self.assertEqual(self.client.get(raq.get_absolute_url()).status_code, 404)
        self.assertEqual(self.client.get(s.get_absolute_url()).status_code, 404)
        r = self.client.get(reverse("tennis:session_creer"))
        self.assertNotContains(r, "Head Speed")

    def test_affichage_tension(self):
        c = Cordage(raquette=self.raq, nom="X", tension_montants=Decimal("20.0"), tension_travers=Decimal("19.5"))
        self.assertEqual(c.tension, "20/19,5 kg")

    def test_derniere_raquette_proposee(self):
        url = reverse("tennis:session_creer")
        # Une seule raquette en service : proposée d'office.
        self.assertEqual(self.client.get(url).context["form"].initial["raquette"], self.raq.pk)
        autre = Raquette.objects.create(proprietaire=self.user, marque="Head", modele="Speed")
        self.assertIsNone(self.client.get(url).context["form"].initial["raquette"])
        Session.objects.create(joueur=self.user, date=self.j, duree=60, raquette=autre)
        # La dernière séance n'a pas de raquette notée : on prend la dernière utilisée.
        Session.objects.create(joueur=self.user, date=self.j + timedelta(days=2), duree=60)
        self.assertEqual(self.client.get(url).context["form"].initial["raquette"], autre.pk)
        self.seance(3)
        self.assertEqual(self.client.get(url).context["form"].initial["raquette"], self.raq.pk)
