from django import forms

from .models import Cordage, Raquette, Session


class DateInput(forms.DateInput):
    input_type = "date"

    def __init__(self, **kwargs):
        super().__init__(format="%Y-%m-%d", **kwargs)


class SessionForm(forms.ModelForm):
    class Meta:
        model = Session
        fields = [
            "date", "duree", "type", "format", "raquette", "tournoi", "adversaire",
            "classement_adversaire", "partenaire", "score", "resultat", "mon_classement",
            "surface", "lieu", "notes",
        ]
        widgets = {
            "date": DateInput(),
            "duree": forms.NumberInput(attrs={"min": 5, "step": 5, "inputmode": "numeric"}),
            "type": forms.RadioSelect,
            "format": forms.RadioSelect,
            "notes": forms.Textarea(attrs={"rows": 3}),
        }

    def __init__(self, *args, user, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["raquette"].queryset = Raquette.objects.filter(proprietaire=user, active=True) | (
            Raquette.objects.filter(pk=self.instance.raquette_id) if self.instance.raquette_id else Raquette.objects.none()
        )
        self.fields["raquette"].empty_label = "— aucune / pas notée —"
        for champ in ("resultat", "surface"):
            self.fields[champ].choices = [("", "—")] + list(self.fields[champ].choices)[1:]

    def clean(self):
        donnees = super().clean()
        if donnees.get("type") != Session.Type.MATCH:
            # Les champs de match n'ont pas de sens pour un entraînement.
            for champ in ("tournoi", "classement_adversaire", "score", "resultat"):
                donnees[champ] = ""
        return donnees


class RaquetteForm(forms.ModelForm):
    class Meta:
        model = Raquette
        fields = ["marque", "modele", "surnom", "poids", "tamis", "plan_cordage", "date_achat", "active", "notes"]
        widgets = {"date_achat": DateInput(), "notes": forms.Textarea(attrs={"rows": 3})}


class CordageForm(forms.ModelForm):
    class Meta:
        model = Cordage
        fields = [
            "marque", "nom", "jauge", "tension_montants", "tension_travers", "date_pose",
            "date_fin", "motif_fin", "prix", "notes",
        ]
        widgets = {
            "date_pose": DateInput(),
            "date_fin": DateInput(),
            "jauge": forms.NumberInput(attrs={"step": "0.01", "placeholder": "1.25"}),
            "tension_montants": forms.NumberInput(attrs={"step": "0.5"}),
            "tension_travers": forms.NumberInput(attrs={"step": "0.5"}),
            "notes": forms.Textarea(attrs={"rows": 2}),
        }

    def clean(self):
        donnees = super().clean()
        pose, fin = donnees.get("date_pose"), donnees.get("date_fin")
        if pose and fin and fin < pose:
            self.add_error("date_fin", "La date de casse ne peut pas être avant la pose.")
        if fin and not donnees.get("motif_fin"):
            donnees["motif_fin"] = Cordage.Fin.CASSE
        if not fin:
            donnees["motif_fin"] = ""
        return donnees
