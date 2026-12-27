import secrets
from datetime import datetime

from django.conf import settings
from django.core.validators import RegexValidator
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
    code = models.CharField(
        "mot du lien",
        max_length=40,
        unique=True,
        default=nouveau_code,
        validators=[
            RegexValidator(
                r"^[A-Za-z0-9_-]{4,}$",
                "Au moins 4 caractères : lettres sans accent, chiffres, tirets.",
            )
        ],
        help_text="Fin de l'adresse du lien. Vous pouvez mettre un mot à vous (ex. grezieu-2027). "
        "Attention : un mot facile à deviner permet à n'importe qui de s'inscrire.",
    )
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
    club = models.CharField("club où je suis licencié(e)", max_length=80, blank=True,
                            help_text="Visible par les autres joueurs. Par exemple : AS Grézieu Tennis.")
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


# ---------- Messagerie entre joueurs ----------

class Conversation(models.Model):
    """Fil de messages entre deux joueurs. `a` a toujours le plus petit identifiant."""

    a = models.ForeignKey(Profil, on_delete=models.CASCADE, related_name="+")
    b = models.ForeignKey(Profil, on_delete=models.CASCADE, related_name="+")
    maj_le = models.DateTimeField(default=timezone.now, db_index=True)
    # Dernière fois que chacun avait la conversation ouverte (pour ne pas notifier pour rien).
    vu_par_a = models.DateTimeField(null=True, blank=True)
    vu_par_b = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-maj_le"]
        constraints = [models.UniqueConstraint(fields=["a", "b"], name="une_conversation_par_paire")]

    def __str__(self):
        return f"{self.a.nom} ↔ {self.b.nom}"

    @classmethod
    def entre(cls, p1, p2, creer=True):
        a, b = sorted([p1, p2], key=lambda p: p.pk)
        if creer:
            return cls.objects.get_or_create(a=a, b=b)[0]
        return cls.objects.filter(a=a, b=b).first()

    def autre(self, profil):
        return self.b if profil.pk == self.a_id else self.a

    def champ_vu(self, profil):
        return "vu_par_a" if profil.pk == self.a_id else "vu_par_b"

    def ouverte_par(self, profil, secondes=25):
        vu = getattr(self, self.champ_vu(profil))
        return vu is not None and (timezone.now() - vu).total_seconds() < secondes


class Message(models.Model):
    conversation = models.ForeignKey(Conversation, on_delete=models.CASCADE, related_name="messages")
    auteur = models.ForeignKey(Profil, on_delete=models.CASCADE, related_name="messages_envoyes")
    texte = models.TextField(max_length=1000)
    cree_le = models.DateTimeField(auto_now_add=True)
    lu_le = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["pk"]
        indexes = [models.Index(fields=["conversation", "lu_le"])]

    def __str__(self):
        return f"{self.auteur.nom} : {self.texte[:40]}"


class Blocage(models.Model):
    """`par` ne veut plus recevoir de messages de `bloque` (et ne peut plus lui écrire)."""

    par = models.ForeignKey(Profil, on_delete=models.CASCADE, related_name="blocages")
    bloque = models.ForeignKey(Profil, on_delete=models.CASCADE, related_name="+", verbose_name="joueur bloqué")
    cree_le = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["par", "bloque"], name="un_blocage_par_paire")]

    @staticmethod
    def entre(p1, p2):
        return Blocage.objects.filter(models.Q(par=p1, bloque=p2) | models.Q(par=p2, bloque=p1)).exists()


class Signalement(models.Model):
    class Motif(models.TextChoices):
        MESSAGES = "messages", "Messages déplacés ou insistants"
        COMPORTEMENT = "comportement", "Comportement sur le terrain"
        FAUX = "faux", "Faux profil"
        AUTRE = "autre", "Autre"

    par = models.ForeignKey(Profil, on_delete=models.CASCADE, related_name="signalements_faits")
    joueur = models.ForeignKey(Profil, on_delete=models.CASCADE, related_name="signalements")
    motif = models.CharField(max_length=15, choices=Motif.choices, default=Motif.MESSAGES)
    details = models.TextField("détails", max_length=1000, blank=True)
    traite = models.BooleanField("traité", default=False)
    cree_le = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["traite", "-cree_le"]

    def __str__(self):
        return f"{self.joueur.nom} signalé par {self.par.nom}"


class AbonnementPush(models.Model):
    """Un téléphone (ou navigateur) qui a accepté les notifications."""

    profil = models.ForeignKey(Profil, on_delete=models.CASCADE, related_name="abonnements_push")
    endpoint = models.URLField(max_length=1000, unique=True)
    p256dh = models.CharField(max_length=200)
    auth = models.CharField(max_length=100)
    appareil = models.CharField(max_length=200, blank=True)
    cree_le = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "abonnement aux notifications"
        verbose_name_plural = "abonnements aux notifications"

    def __str__(self):
        return f"{self.profil.nom} · {self.appareil[:40]}"


# ---------- Annonces de vente de matériel ----------

class Vente(models.Model):
    """Matériel de tennis qu'un joueur vend (ou donne) aux autres membres."""

    class Categorie(models.TextChoices):
        RAQUETTE = "raquette", "Raquette"
        CORDAGE = "cordage", "Cordage, grips"
        CHAUSSURES = "chaussures", "Chaussures"
        VETEMENTS = "vetements", "Vêtements"
        SAC = "sac", "Sac"
        BALLES = "balles", "Balles"
        AUTRE = "autre", "Autre"

    class Etat(models.TextChoices):
        NEUF = "neuf", "Neuf"
        TRES_BON = "tres_bon", "Très bon état"
        BON = "bon", "Bon état"
        USE = "use", "Usé"

    auteur = models.ForeignKey(Profil, on_delete=models.CASCADE, related_name="ventes", verbose_name="vendeur")
    titre = models.CharField("quoi", max_length=80, help_text="Par exemple : Babolat Pure Drive 2021, grip 2.")
    categorie = models.CharField("catégorie", max_length=12, choices=Categorie.choices, default=Categorie.RAQUETTE)
    etat = models.CharField("état", max_length=10, choices=Etat.choices, default=Etat.BON)
    prix = models.PositiveIntegerField("prix (€)", help_text="Mets 0 pour le donner.")
    description = models.TextField(max_length=1000, blank=True,
                                   help_text="Taille, poids, cordage, nombre de parties… Le paiement et la remise se règlent entre vous.")
    vendu = models.BooleanField(default=False)
    retiree = models.BooleanField("retirée", default=False, help_text="Cochez pour masquer l'annonce (contenu déplacé…).")
    cree_le = models.DateTimeField("publiée le", auto_now_add=True)

    class Meta:
        ordering = ["vendu", "-cree_le"]
        verbose_name = "annonce de matériel"
        verbose_name_plural = "annonces de matériel"

    def __str__(self):
        return f"{self.titre} · {self.prix_affiche}"

    @property
    def prix_affiche(self):
        return "À donner" if self.prix == 0 else f"{self.prix} €"

    @property
    def premiere_photo(self):
        photos = list(self.photos.all())
        return photos[0] if photos else None


class PhotoVente(models.Model):
    """Photo gardée dans la base (pas de dossier « media » à configurer sur l'hébergement)."""

    vente = models.ForeignKey(Vente, on_delete=models.CASCADE, related_name="photos")
    donnees = models.BinaryField()
    type_mime = models.CharField(max_length=20, default="image/jpeg")
    cree_le = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["pk"]
        verbose_name = "photo"
