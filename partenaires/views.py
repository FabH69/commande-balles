from datetime import timedelta
from functools import wraps
from urllib.parse import quote

from django.contrib import messages
from django.contrib.auth import login
from django.contrib.auth.decorators import login_required
from django.db import IntegrityError, transaction
from django.db.models import Prefetch, Q
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST

from .forms import AnnonceForm, InscriptionForm, ProfilForm
from .models import CLASSEMENTS, CRENEAUX, Annonce, Invitation, Participation, Profil

CONNEXION = "partenaires:connexion"


def joueur_requis(vue):
    """Connecté et avec un profil joueur (sinon on le fait remplir)."""
    @login_required(login_url=CONNEXION)
    @wraps(vue)
    def enveloppe(request, *args, **kwargs):
        profil = Profil.objects.filter(user=request.user).first()
        if profil is None:
            messages.info(request, "Remplis d'abord ton profil joueur.")
            return redirect("partenaires:profil")
        request.profil = profil
        return vue(request, *args, **kwargs)
    return enveloppe


def _annonces():
    return Annonce.objects.select_related("auteur").prefetch_related(
        Prefetch("participations", queryset=Participation.objects.select_related("joueur"))
    )


def _a_venir(qs):
    maintenant = timezone.localtime()
    return qs.filter(Q(date__gt=maintenant.date()) | Q(date=maintenant.date(), heure__gte=maintenant.time()))


# ---------- Annonces ----------

@joueur_requis
def accueil(request):
    filtre = request.GET.get("f", "toutes")
    moi = request.profil
    annonces = _a_venir(_annonces().filter(annulee=False))
    if filtre == "mes":
        annonces = annonces.filter(Q(auteur=moi) | Q(participations__joueur=moi)).distinct()
    annonces = list(annonces)
    if filtre == "niveau":
        annonces = [a for a in annonces if a.pour_niveau(moi) and not a.pourvue and a.auteur_id != moi.pk]
    return render(request, "partenaires/accueil.html", {
        "annonces": annonces, "filtre": filtre,
        "filtres": [("toutes", "Toutes"), ("niveau", "À mon niveau"), ("mes", "Mes parties")],
    })


@joueur_requis
def annonce(request, pk):
    a = get_object_or_404(_annonces(), pk=pk)
    return render(request, "partenaires/annonce.html", {"a": a, "partage": _partage(request, a)})


def _partage(request, a):
    qui = "un joueur" if a.places_libres <= 1 else f"{a.places_libres} joueurs"
    jour = a.date.strftime("%d/%m")
    texte = (
        f"🎾 Le {jour} à {a.heure:%Hh%M}\n"
        f"{a.auteur.nom} cherche {qui} pour un {a.get_jeu_display().lower()} ({a.get_format_display().lower()})\n"
        f"Niveau : {a.niveau_min} à {a.niveau_max}"
        + (f"\n{a.note}" if a.note else "")
        + f"\n\nPartant ? 👉 {request.build_absolute_uri(reverse('partenaires:annonce', args=[a.pk]))}"
    )
    return {"texte": texte, "lien": "https://wa.me/?text=" + quote(texte)}


@joueur_requis
def publier(request):
    moi = request.profil
    if request.method == "POST":
        form = AnnonceForm(request.POST)
        if form.is_valid():
            a = form.save(commit=False)
            a.auteur = moi
            a.save()
            messages.success(request, "Annonce publiée. Partage-la dans le groupe WhatsApp du club.")
            return redirect(reverse("partenaires:annonce", args=[a.pk]) + "?nouvelle=1")
    else:
        lo, hi = max(0, moi.rang - 2), min(len(CLASSEMENTS) - 1, moi.rang + 2)
        initial = {
            "date": timezone.localdate() + timedelta(days=2), "heure": "19:00",
            "jeu": "double" if moi.jeu == "double" else "simple",
            "format": "entrainement" if moi.format == "entrainement" else "match",
            "niveau_min": CLASSEMENTS[lo], "niveau_max": CLASSEMENTS[hi],
        }
        pour = Profil.objects.filter(pk=request.GET.get("pour") or 0, actif=True).first()
        if pour:
            initial["note"] = f"Proposée à {pour.nom}, mais d'autres peuvent répondre"
        form = AnnonceForm(initial=initial)
    return render(request, "partenaires/publier.html", {"form": form})


@require_POST
@joueur_requis
def partant(request, pk):
    moi = request.profil
    with transaction.atomic():
        a = get_object_or_404(Annonce.objects.select_for_update(), pk=pk)
        if a.annulee or a.passee:
            messages.error(request, "Cette annonce n'est plus d'actualité.")
        elif a.auteur_id == moi.pk:
            messages.error(request, "C'est ton annonce.")
        elif a.participations.count() >= a.places:
            messages.error(request, "Trop tard, l'annonce vient d'être pourvue.")
        else:
            try:
                Participation.objects.create(annonce=a, joueur=moi)
                messages.success(request, "C'est calé ! Le numéro de ton partenaire est affiché ci-dessous.")
            except IntegrityError:
                pass
    return redirect("partenaires:annonce", pk=pk)


@require_POST
@joueur_requis
def desister(request, pk):
    Participation.objects.filter(annonce_id=pk, joueur=request.profil).delete()
    messages.info(request, "Tu t'es désisté, la place est de nouveau libre.")
    return redirect("partenaires:annonce", pk=pk)


@require_POST
@joueur_requis
def annuler(request, pk):
    a = get_object_or_404(Annonce, pk=pk, auteur=request.profil)
    a.annulee = True
    a.save(update_fields=["annulee"])
    messages.info(request, "Annonce annulée.")
    return redirect("partenaires:accueil")


# ---------- Joueurs ----------

@joueur_requis
def joueurs(request):
    moi = request.profil
    proche = request.GET.get("tous") != "1"
    choisis = [c for c in request.GET.getlist("c") if c in CRENEAUX]
    liste = []
    for j in Profil.objects.filter(actif=True).exclude(pk=moi.pk):
        ecart = abs(j.rang - moi.rang)
        if proche and ecart > 3:
            continue
        if choisis and not set(j.creneaux) & set(choisis):
            continue
        j.communs = [c for c in j.creneaux if c in moi.creneaux]
        j.ecart = ecart
        liste.append(j)
    liste.sort(key=lambda j: (-len(j.communs), j.ecart, j.nom))

    def url(tous=None, c=None):
        t = (not proche) if tous is None else tous
        cs = list(choisis)
        if c:
            cs = [x for x in cs if x != c] if c in cs else cs + [c]
        params = (["tous=1"] if t else []) + [f"c={quote(x)}" for x in cs]
        return "?" + "&".join(params) if params else "?"

    return render(request, "partenaires/joueurs.html", {
        "joueurs": liste, "proche": proche, "url_proche": url(tous=proche),
        "creneaux": [(c, c in choisis, url(c=c)) for c in CRENEAUX],
    })


# ---------- Profil et comptes ----------

@login_required(login_url=CONNEXION)
def profil(request):
    p = Profil.objects.filter(user=request.user).first()
    form = ProfilForm(request.POST or None, instance=p)
    if request.method == "POST" and form.is_valid():
        nouveau = form.save(commit=False)
        nouveau.user = request.user
        nouveau.save()
        messages.success(request, "Profil enregistré.")
        return redirect("partenaires:accueil" if p is None else "partenaires:profil")
    return render(request, "partenaires/profil.html", {"form": form, "nouveau": p is None})


def inscription(request, code):
    invitation = get_object_or_404(Invitation, code=code, active=True)
    if request.user.is_authenticated:
        return redirect("partenaires:accueil")
    form = InscriptionForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        profil = form.save()
        login(request, profil.user, backend="django.contrib.auth.backends.ModelBackend")
        messages.success(request, f"Bienvenue {profil.nom} ! Regarde qui joue cette semaine.")
        return redirect("partenaires:accueil")
    return render(request, "partenaires/inscription.html", {"form": form, "invitation": invitation})
