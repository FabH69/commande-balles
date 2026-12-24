import secrets
from datetime import datetime

from django.conf import settings
from django.db import models
from django.utils import timezone

# Échelle FFT, du plus faible au plus fort (on s'arrête à 0 pour un club).
CLASSEMENTS = [
    "NC", "40", "30/5", "30/4", "30/3", "30/2", "30/1", "30",
    "15/5", "15/4", "15/3", "15/2", "15/1", "15",
    "5/6", "4/6", "3/6", "2/6", "1/6", "0",
]
CHOIX_CLASSEMENT = [(c, c) for c in CLASSEMENTS]

CRENEAUX = [
    "Lun soir", "Mar soir", "Mer midi", "Mer soir", "Jeu soir",
    "Ven soir", "Sam matin", "Sam aprem", "Dim matin", "Dim aprem",
]


def rang(classement):
    try:
        return CLASSEMENTS.index(classement)
    except ValueError:
        return 0


def nouveau_code():
    return secrets.token_urlsafe(9)


class Invitation(models.Model):
    """Lien d'inscription donné par le club. Sans lien valide, pas d'inscription."""

    libelle = models.CharField("libellé", max_length=80, default="Lien du club")
    code = models.CharField(max_length=40, unique=True, default=nouveau_code)
    active = models.BooleanField(default=True, help_text="Décochez pour fermer les inscriptions par ce lien.")
    cree_le = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "lien d'inscription"
        verbose_name_plural = "liens d'inscription"

    def __str__(self):
        return f"{self.libelle} ({'actif' if self.active else 'fermé'})"


class Profil(models.Model):
    class Jeu(models.TextChoices):
        SIMPLE = "simple", "Simple"
        DOUBLE = "double", "Double"
        LES_DEUX = "les_deux", "Simple et double"

    class Format(models.TextChoices):
        MATCH = "match", "Match"
        ENTRAINEMENT = "entrainement", "Entraînement"
        LES_DEUX = "les_deux", "Match ou entraînement"

    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="profil_partenaire")
    nom = models.CharField("prénom et initiale", max_length=40, help_text="Par exemple : Camille R.")
    classement = models.CharField(max_length=5, choices=CHOIX_CLASSEMENT, default="NC")
    jeu = models.CharField("je joue en", max_length=10, choices=Jeu.choices, default=Jeu.LES_DEUX)
    format = models.CharField("je cherche", max_length=15, choices=Format.choices, default=Format.LES_DEUX)
    creneaux = models.JSONField("créneaux habituels", default=list, blank=True)
    telephone = models.CharField("téléphone", max_length=20, help_text="Visible seulement par les joueurs avec qui une partie est calée.")
    actif = models.BooleanField(default=True, help_text="Décochez pour masquer ce joueur (départ du club…).")
    cree_le = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["nom"]
        verbose_name = "joueur"

    def __str__(self):
        return f"{self.nom} ({self.classement})"

    @property
    def rang(self):
        return rang(self.classement)

    @property
    def initiale(self):
        return (self.nom[:1] or "?").upper()

    @property
    def tel_lien(self):
        return "".join(c for c in self.telephone if c.isdigit() or c == "+")


class Annonce(models.Model):
    auteur = models.ForeignKey(Profil, on_delete=models.CASCADE, related_name="annonces")
    date = models.DateField()
    heure = models.TimeField()
    jeu = models.CharField(max_length=10, choices=[("simple", "Simple"), ("double", "Double")], default="simple")
    format = models.CharField(max_length=15, choices=[("match", "Match"), ("entrainement", "Entraînement")], default="match")
    niveau_min = models.CharField("niveau de", max_length=5, choices=CHOIX_CLASSEMENT)
    niveau_max = models.CharField("à", max_length=5, choices=CHOIX_CLASSEMENT)
    note = models.CharField("un mot", max_length=140, blank=True)
    annulee = models.BooleanField("annulée", default=False)
    cree_le = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["date", "heure"]

    def __str__(self):
        return f"{self.auteur.nom} · {self.date:%d/%m} {self.heure:%H:%M}"

    @property
    def places(self):
        return 3 if self.jeu == "double" else 1

    @property
    def nb_partants(self):
        return len(self.participations.all())

    @property
    def places_libres(self):
        return max(0, self.places - self.nb_partants)

    @property
    def pourvue(self):
        return self.places_libres == 0

    @property
    def passee(self):
        debut = timezone.make_aware(datetime.combine(self.date, self.heure))
        return debut < timezone.now()

    def contient(self, profil):
        return any(p.joueur_id == profil.pk for p in self.participations.all())

    def pour_niveau(self, profil):
        return rang(self.niveau_min) <= profil.rang <= rang(self.niveau_max)


class Participation(models.Model):
    annonce = models.ForeignKey(Annonce, on_delete=models.CASCADE, related_name="participations")
    joueur = models.ForeignKey(Profil, on_delete=models.CASCADE, related_name="participations")
    cree_le = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["cree_le"]
        constraints = [models.UniqueConstraint(fields=["annonce", "joueur"], name="un_joueur_une_fois")]
