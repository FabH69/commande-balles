"""Suivi du temps de jeu, des raquettes et des cordages.

Chaque utilisateur connecté ne voit que ses propres données : on peut donc
ouvrir un compte à d'autres joueurs du club.
"""

from datetime import date

from django.conf import settings
from django.db import models
from django.db.models import Sum
from django.urls import reverse

CLASSEMENTS_FFT = [
    ("", "—"),
    ("NC", "NC"),
    ("40", "40"), ("30/5", "30/5"), ("30/4", "30/4"), ("30/3", "30/3"),
    ("30/2", "30/2"), ("30/1", "30/1"), ("30", "30"),
    ("15/5", "15/5"), ("15/4", "15/4"), ("15/3", "15/3"), ("15/2", "15/2"),
    ("15/1", "15/1"), ("15", "15"),
    ("5/6", "5/6"), ("4/6", "4/6"), ("3/6", "3/6"), ("2/6", "2/6"),
    ("1/6", "1/6"), ("0", "0"),
    ("-2/6", "-2/6"), ("-4/6", "-4/6"), ("-15", "-15"),
    ("N", "Numéroté / Top"),
]


def heures(minutes):
    """Affiche 95 minutes sous la forme « 1 h 35 »."""
    minutes = int(minutes or 0)
    h, m = divmod(minutes, 60)
    if not h:
        return f"{m} min"
    return f"{h} h {m:02d}" if m else f"{h} h"


class Raquette(models.Model):
    proprietaire = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="raquettes"
    )
    marque = models.CharField(max_length=60, help_text="Ex. Babolat, Wilson, Head")
    modele = models.CharField("modèle", max_length=100, help_text="Ex. Pure Aero 2023")
    surnom = models.CharField(
        max_length=40, blank=True, help_text="Pour les distinguer si vous avez plusieurs fois la même (ex. « n°1 »)"
    )
    poids = models.PositiveIntegerField("poids (g)", null=True, blank=True)
    tamis = models.PositiveIntegerField("tamis (cm²)", null=True, blank=True)
    plan_cordage = models.CharField("plan de cordage", max_length=10, blank=True, help_text="Ex. 16x19")
    date_achat = models.DateField("date d'achat", null=True, blank=True)
    active = models.BooleanField("en service", default=True)
    notes = models.TextField(blank=True)

    class Meta:
        ordering = ["-active", "marque", "modele", "surnom"]

    def __str__(self):
        nom = f"{self.marque} {self.modele}"
        return f"{nom} ({self.surnom})" if self.surnom else nom

    def get_absolute_url(self):
        return reverse("tennis:raquette_detail", args=[self.pk])

    @property
    def cordage_actuel(self):
        return self.cordages.filter(date_fin__isnull=True).order_by("-date_pose", "-pk").first()

    @property
    def minutes_total(self):
        return self.sessions.aggregate(t=Sum("duree"))["t"] or 0


class Cordage(models.Model):
    """Un cordage posé sur une raquette, de sa pose à sa casse (ou son remplacement)."""

    class Fin(models.TextChoices):
        CASSE = "casse", "Cassé"
        USURE = "usure", "Recordé (usé)"
        AUTRE = "autre", "Autre"

    raquette = models.ForeignKey(Raquette, on_delete=models.CASCADE, related_name="cordages")
    marque = models.CharField(max_length=60, blank=True, help_text="Ex. Luxilon, Babolat")
    nom = models.CharField("cordage", max_length=100, help_text="Ex. ALU Power, RPM Blast")
    jauge = models.DecimalField("jauge (mm)", max_digits=4, decimal_places=2, null=True, blank=True)
    tension_montants = models.DecimalField("tension montants (kg)", max_digits=4, decimal_places=1)
    tension_travers = models.DecimalField(
        "tension travers (kg)", max_digits=4, decimal_places=1, null=True, blank=True,
        help_text="À laisser vide si identique aux montants",
    )
    date_pose = models.DateField("date de pose", default=date.today)
    date_fin = models.DateField("date de casse / dépose", null=True, blank=True)
    motif_fin = models.CharField("motif", max_length=10, choices=Fin.choices, blank=True)
    prix = models.DecimalField("prix (€)", max_digits=6, decimal_places=2, null=True, blank=True)
    notes = models.TextField(blank=True)

    class Meta:
        ordering = ["-date_pose", "-pk"]

    def __str__(self):
        return f"{self.nom_complet} {self.tension}"

    @property
    def nom_complet(self):
        return f"{self.marque} {self.nom}".strip()

    @property
    def tension(self):
        def kg(v):
            texte = f"{v:f}"
            if "." in texte:
                texte = texte.rstrip("0").rstrip(".")
            return texte.replace(".", ",")

        t = kg(self.tension_montants)
        if self.tension_travers and self.tension_travers != self.tension_montants:
            t += f"/{kg(self.tension_travers)}"
        return t + " kg"

    @property
    def en_place(self):
        return self.date_fin is None

    def suivant(self):
        return (
            Cordage.objects.filter(raquette=self.raquette, date_pose__gt=self.date_pose).order_by("date_pose", "pk").first()
            or Cordage.objects.filter(raquette=self.raquette, date_pose=self.date_pose, pk__gt=self.pk).order_by("pk").first()
        )

    def sessions(self):
        """Séances jouées avec cette raquette pendant que ce cordage était posé.

        Une séance appartient au dernier cordage posé à sa date. Si le cordage a été
        remplacé, on s'arrête à la pose du suivant ; s'il a été retiré sans
        remplacement, on s'arrête à la date de fin.
        """
        qs = Session.objects.filter(raquette=self.raquette, date__gte=self.date_pose)
        suivant = self.suivant()
        if suivant:
            if suivant.date_pose == self.date_pose:
                return qs.none()
            qs = qs.filter(date__lt=suivant.date_pose)
        if self.date_fin:
            qs = qs.filter(date__lte=self.date_fin)
        return qs

    @property
    def minutes_jeu(self):
        return self.sessions().aggregate(t=Sum("duree"))["t"] or 0

    @property
    def heures_jeu(self):
        return heures(self.minutes_jeu)

    @property
    def nb_jours(self):
        return ((self.date_fin or date.today()) - self.date_pose).days


class Session(models.Model):
    class Type(models.TextChoices):
        ENTRAINEMENT = "entrainement", "Entraînement"
        MATCH = "match", "Match"

    class Format(models.TextChoices):
        SIMPLE = "simple", "Simple"
        DOUBLE = "double", "Double"

    class Resultat(models.TextChoices):
        VICTOIRE = "victoire", "Victoire"
        DEFAITE = "defaite", "Défaite"
        ABANDON = "abandon", "Abandon / non terminé"

    class Surface(models.TextChoices):
        DUR = "dur", "Dur"
        TERRE = "terre", "Terre battue"
        SYNTHETIQUE = "synthetique", "Gazon synthétique"
        MOQUETTE = "moquette", "Moquette / indoor"
        GAZON = "gazon", "Gazon"

    joueur = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="sessions_tennis")
    date = models.DateField(default=date.today)
    duree = models.PositiveIntegerField("durée (minutes)", help_text="Ex. 90 pour 1 h 30")
    type = models.CharField(max_length=15, choices=Type.choices, default=Type.ENTRAINEMENT)
    format = models.CharField(max_length=10, choices=Format.choices, default=Format.SIMPLE)
    raquette = models.ForeignKey(
        Raquette, on_delete=models.SET_NULL, null=True, blank=True, related_name="sessions"
    )
    tournoi = models.CharField(
        "tournoi / compétition", max_length=150, blank=True, help_text="Ex. TMC du club, championnat par équipes"
    )
    adversaire = models.CharField(max_length=150, blank=True, help_text="En double : les deux adversaires")
    classement_adversaire = models.CharField(
        "classement adversaire", max_length=5, choices=CLASSEMENTS_FFT, blank=True
    )
    partenaire = models.CharField(max_length=100, blank=True, help_text="En double")
    mon_classement = models.CharField(
        "mon classement", max_length=5, choices=CLASSEMENTS_FFT, blank=True
    )
    score = models.CharField(max_length=60, blank=True, help_text="Ex. 6/4 3/6 10/7")
    resultat = models.CharField("résultat", max_length=10, choices=Resultat.choices, blank=True)
    surface = models.CharField(max_length=15, choices=Surface.choices, blank=True)
    lieu = models.CharField(max_length=100, blank=True)
    notes = models.TextField(blank=True)

    class Meta:
        ordering = ["-date", "-pk"]
        verbose_name = "séance"

    def __str__(self):
        return f"{self.date:%d/%m/%Y} · {self.libelle_type} · {heures(self.duree)}"

    def get_absolute_url(self):
        return reverse("tennis:session_modifier", args=[self.pk])

    @property
    def est_match(self):
        return self.type == self.Type.MATCH

    @property
    def categorie(self):
        """Clé utilisée pour les graphiques : entrainement, simple ou double."""
        if self.type == self.Type.MATCH:
            return self.format or self.Format.SIMPLE
        return "entrainement"

    @property
    def libelle_type(self):
        if self.est_match:
            return f"Match {self.get_format_display().lower()}"
        return f"Entraînement {self.get_format_display().lower()}" if self.format == self.Format.DOUBLE else "Entraînement"

    @property
    def duree_lisible(self):
        return heures(self.duree)
