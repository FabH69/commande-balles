from django import forms
from django.contrib.auth import get_user_model
from django.contrib.auth.forms import AuthenticationForm
from django.contrib.auth.password_validation import validate_password
from django.utils import timezone

from .models import CRENEAUX, Annonce, Profil, Signalement, rang


def normaliser_telephone(valeur):
    """Portable français : 10 chiffres commençant par 06 ou 07. Espaces, points, tirets et +33 acceptés."""
    chiffres = "".join(c for c in valeur if c.isdigit())
    if valeur.strip().startswith("+33") or (chiffres.startswith("33") and len(chiffres) == 11):
        chiffres = "0" + chiffres[2:]
    if len(chiffres) != 10 or chiffres[:2] not in ("06", "07"):
        raise forms.ValidationError("Saisis un portable à 10 chiffres commençant par 06 ou 07 (ex. 06 12 34 56 78).")
    return " ".join(chiffres[i:i + 2] for i in range(0, 10, 2))


class ProfilForm(forms.ModelForm):
    creneaux = forms.MultipleChoiceField(
        label="Mes créneaux habituels", required=False,
        choices=[(c, c) for c in CRENEAUX], widget=forms.CheckboxSelectMultiple,
    )

    class Meta:
        model = Profil
        fields = ["nom", "classement", "club", "jeu", "format", "creneaux", "telephone"]
        widgets = {
            "jeu": forms.RadioSelect, "format": forms.RadioSelect,
            "club": forms.TextInput(attrs={"placeholder": "AS Grézieu Tennis", "autocomplete": "off"}),
            "telephone": forms.TextInput(attrs={"type": "tel", "autocomplete": "tel", "placeholder": "06 00 00 00 00"}),
        }
        help_texts = {"classement": "Saisi par toi : mets ton classement FFT actuel."}

    def clean_telephone(self):
        return normaliser_telephone(self.cleaned_data["telephone"])


class InscriptionForm(ProfilForm):
    email = forms.EmailField(label="E-mail", help_text="Sert d'identifiant pour te connecter.")
    mot_de_passe = forms.CharField(label="Mot de passe", widget=forms.PasswordInput(attrs={"autocomplete": "new-password"}))
    majeur = forms.BooleanField(label="J'ai 18 ans ou plus")
    accord = forms.BooleanField(label="J'accepte que mon prénom, mon classement, mon club et mes créneaux soient visibles des membres du club")

    class Meta(ProfilForm.Meta):
        fields = ["email", "mot_de_passe", *ProfilForm.Meta.fields]

    def clean_email(self):
        email = self.cleaned_data["email"].lower().strip()
        if get_user_model().objects.filter(username__iexact=email).exists():
            raise forms.ValidationError("Un compte existe déjà avec cet e-mail. Connecte-toi.")
        return email

    def clean_mot_de_passe(self):
        mdp = self.cleaned_data["mot_de_passe"]
        validate_password(mdp)
        return mdp

    def save(self, commit=True):
        email = self.cleaned_data["email"]
        user = get_user_model().objects.create_user(username=email, email=email, password=self.cleaned_data["mot_de_passe"])
        profil = super().save(commit=False)
        profil.user = user
        profil.save()
        return profil


class AnnonceForm(forms.ModelForm):
    class Meta:
        model = Annonce
        fields = ["date", "heure", "jeu", "format", "niveau_min", "niveau_max", "note"]
        widgets = {
            "date": forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"),
            "heure": forms.TimeInput(attrs={"type": "time", "step": 900}, format="%H:%M"),
            "jeu": forms.RadioSelect, "format": forms.RadioSelect,
            "note": forms.TextInput(attrs={"placeholder": "Court réservé, j'apporte les balles…"}),
        }

    def clean_date(self):
        d = self.cleaned_data["date"]
        if d < timezone.localdate():
            raise forms.ValidationError("Choisis une date à venir.")
        return d

    def clean(self):
        cd = super().clean()
        a, b = cd.get("niveau_min"), cd.get("niveau_max")
        if a and b and rang(a) > rang(b):
            cd["niveau_min"], cd["niveau_max"] = b, a
        return cd


class ConnexionForm(AuthenticationForm):
    """Connexion par e-mail (insensible à la casse) ou par identifiant."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["username"].label = "E-mail"
        self.fields["username"].widget.attrs.update({"autocomplete": "email", "inputmode": "email"})

    def clean_username(self):
        u = self.cleaned_data.get("username", "").strip()
        return u.lower() if "@" in u else u


class SignalementForm(forms.ModelForm):
    bloquer = forms.BooleanField(label="Bloquer aussi ce joueur (il ne pourra plus m'écrire)", required=False, initial=True)

    class Meta:
        model = Signalement
        fields = ["motif", "details"]
        widgets = {"motif": forms.RadioSelect, "details": forms.Textarea(attrs={"rows": 4})}
        labels = {"motif": "Pourquoi ?", "details": "Ce qui s'est passé (facultatif)"}
        help_texts = {"details": "Seuls les responsables du club le lisent."}
