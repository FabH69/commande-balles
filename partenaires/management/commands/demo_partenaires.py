from datetime import time, timedelta

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand
from django.utils import timezone

from partenaires.models import Annonce, Invitation, Participation, Profil, Vente

JOUEURS = [
    ("Camille R.", "30/1", "simple", "match", ["Mer soir", "Sam matin"]),
    ("Thomas B.", "15/4", "les_deux", "match", ["Mar soir", "Jeu soir", "Sam aprem"]),
    ("Sophie L.", "30/2", "double", "entrainement", ["Lun soir", "Mer midi", "Dim matin"]),
    ("Karim D.", "15/2", "simple", "match", ["Sam matin", "Dim matin"]),
    ("Julie M.", "30", "les_deux", "les_deux", ["Mer soir", "Ven soir", "Sam matin"]),
    ("Antoine G.", "30/4", "simple", "entrainement", ["Lun soir", "Jeu soir"]),
    ("Nadia K.", "30/3", "les_deux", "entrainement", ["Mer midi", "Mer soir"]),
]


class Command(BaseCommand):
    help = "Crée des joueurs et des annonces fictifs (exemple@demo.local, mot de passe : demo-tennis-2026)."

    def handle(self, *args, **opts):
        User = get_user_model()
        ajd = timezone.localdate()
        profils = []
        for i, (nom, cl, jeu, fmt, cr) in enumerate(JOUEURS, 1):
            email = f"joueur{i}@demo.local"
            user, cree = User.objects.get_or_create(username=email, defaults={"email": email})
            if cree:
                user.set_password("demo-tennis-2026")
                user.save()
            p, _ = Profil.objects.update_or_create(user=user, defaults={
                "nom": nom, "classement": cl, "jeu": jeu, "format": fmt, "creneaux": cr,
                "telephone": f"06 00 00 00 {i:02d}",
            })
            profils.append(p)
        Annonce.objects.filter(auteur__in=profils).delete()
        exemples = [
            (0, 2, time(19, 30), "simple", "match", "30/2", "15/5", "Court 3 réservé, j'apporte les balles.", []),
            (2, 3, time(10, 0), "double", "entrainement", "30/4", "30", "Double tranquille, il manque 2 joueurs.", [6]),
            (1, 1, time(18, 30), "simple", "match", "15/5", "15/2", "Match de préparation avant les interclubs.", []),
            (5, 4, time(20, 0), "simple", "entrainement", "40", "30/2", "Travail du service et de la relance.", []),
        ]
        for auteur, j, h, jeu, fmt, mn, mx, note, partants in exemples:
            a = Annonce.objects.create(auteur=profils[auteur], date=ajd + timedelta(days=j), heure=h,
                                       jeu=jeu, format=fmt, niveau_min=mn, niveau_max=mx, note=note)
            for k in partants:
                Participation.objects.create(annonce=a, joueur=profils[k])
        Vente.objects.filter(auteur__in=profils).delete()
        for auteur, titre, cat, etat, prix, desc in [
            (1, "Babolat Pure Drive 2021, grip 2", "raquette", "tres_bon", 70, "300 g, cordée en RPM Blast en novembre."),
            (3, "Chaussures Asics Gel-Resolution, 43", "chaussures", "bon", 35, "Semelle terre battue, portées une saison."),
            (4, "Sac thermobag 6 raquettes", "sac", "bon", 0, "À donner, la fermeture d'une poche est un peu dure."),
            (6, "Bobine de cordage Luxilon 1,25 (reste ~100 m)", "cordage", "neuf", 45, ""),
        ]:
            Vente.objects.create(auteur=profils[auteur], titre=titre, categorie=cat, etat=etat, prix=prix, description=desc)
        inv = Invitation.objects.filter(active=True).first() or Invitation.objects.create(libelle="Lien de démo")
        self.stdout.write(self.style.SUCCESS(
            f"{len(profils)} joueurs et {len(exemples)} annonces d'exemple créés.\n"
            f"Lien d'inscription : /partenaires/inscription/{inv.code}/"
        ))
