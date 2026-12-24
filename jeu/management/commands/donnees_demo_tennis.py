"""Crée des séances, raquettes et cordages fictifs pour essayer le suivi tennis."""

import random
from datetime import date, timedelta
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError

from jeu.models import Cordage, Raquette, Session


class Command(BaseCommand):
    help = "Ajoute des données fictives de suivi tennis à un utilisateur."

    def add_arguments(self, parser):
        parser.add_argument("utilisateur", help="Identifiant de connexion")

    def handle(self, utilisateur, **options):
        User = get_user_model()
        try:
            user = User.objects.get(username=utilisateur)
        except User.DoesNotExist:
            raise CommandError(f"Utilisateur « {utilisateur} » introuvable.")
        random.seed(4)
        aujourdhui = date.today()
        r1 = Raquette.objects.create(proprietaire=user, marque="Babolat", modele="Pure Aero", surnom="n°1",
                                     poids=300, tamis=645, plan_cordage="16x19")
        r2 = Raquette.objects.create(proprietaire=user, marque="Babolat", modele="Pure Aero", surnom="n°2",
                                     poids=300, tamis=645, plan_cordage="16x19")
        cordages = [("Babolat", "RPM Blast", Decimal("24")), ("Luxilon", "ALU Power", Decimal("23"))]
        for r in (r1, r2):
            jour = aujourdhui - timedelta(days=330)
            while jour < aujourdhui - timedelta(days=10):
                marque, nom, tension = random.choice(cordages)
                fin = jour + timedelta(days=random.randint(25, 70))
                en_place = fin >= aujourdhui
                Cordage.objects.create(
                    raquette=r, marque=marque, nom=nom, jauge=Decimal("1.25"), tension_montants=tension,
                    date_pose=jour, date_fin=None if en_place else fin,
                    motif_fin="" if en_place else random.choice(["casse", "casse", "usure"]),
                    prix=Decimal("28"),
                )
                jour = fin
        adversaires = ["Julien M.", "Karim B.", "Thomas L.", "Hugo P.", "Romain D."]
        classements = ["30/1", "30", "15/5", "15/4", "15/3", "15/2"]
        jour = aujourdhui - timedelta(days=330)
        while jour <= aujourdhui:
            if random.random() < 0.45:
                match = random.random() < 0.3
                double = random.random() < 0.3
                Session.objects.create(
                    joueur=user, date=jour, duree=random.choice([60, 90, 90, 120]),
                    type="match" if match else "entrainement", format="double" if double else "simple",
                    raquette=random.choice([r1, r1, r2]),
                    tournoi=random.choice(["TMC du club", "Championnat par équipes", "Open de Lyon"]) if match else "",
                    adversaire=random.choice(adversaires) if match else "",
                    classement_adversaire=random.choice(classements) if match else "",
                    partenaire="Paul" if double else "",
                    mon_classement="15/4",
                    score=random.choice(["6/4 6/3", "4/6 6/2 10/8", "3/6 4/6", "7/5 6/7 6/4"]) if match else "",
                    resultat=random.choice(["victoire", "defaite"]) if match else "",
                    surface=random.choice(["dur", "terre"]),
                )
            jour += timedelta(days=1)
        self.stdout.write(self.style.SUCCESS("Données de démo tennis créées."))
