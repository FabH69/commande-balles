import json
from collections import defaultdict
from datetime import date, timedelta

from django.contrib import messages
from django.contrib.auth.decorators import login_required as _login_required
from django.db.models import Count, Q, Sum
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from .forms import CordageForm, RaquetteForm, SessionForm
from .models import Cordage, Raquette, Session, heures

# Les joueurs du club se connectent par la page de « Trouver un partenaire »,
# pas par celle de l'admin.
login_required = _login_required(login_url="partenaires:connexion")

CATEGORIES = [
    ("entrainement", "Entraînement"),
    ("simple", "Match simple"),
    ("double", "Match double"),
]
MOIS = ["janv.", "févr.", "mars", "avr.", "mai", "juin", "juil.", "août", "sept.", "oct.", "nov.", "déc."]


def _minutes(qs):
    return qs.aggregate(t=Sum("duree"))["t"] or 0


def _suivant(request, defaut):
    suivant = request.POST.get("next") or request.GET.get("next")
    return suivant if suivant and suivant.startswith("/") and not suivant.startswith("//") else defaut


@login_required
def accueil(request):
    aujourdhui = date.today()
    sessions = Session.objects.filter(joueur=request.user)
    debut_semaine = aujourdhui - timedelta(days=aujourdhui.weekday())
    matchs = sessions.filter(type=Session.Type.MATCH, date__year=aujourdhui.year)
    bilan = matchs.aggregate(
        v=Count("pk", filter=Q(resultat=Session.Resultat.VICTOIRE)),
        d=Count("pk", filter=Q(resultat=Session.Resultat.DEFAITE)),
    )
    raquettes = Raquette.objects.filter(proprietaire=request.user, active=True).prefetch_related("cordages")
    return render(request, "jeu/accueil.html", {
        "semaine": heures(_minutes(sessions.filter(date__gte=debut_semaine))),
        "mois": heures(_minutes(sessions.filter(date__year=aujourdhui.year, date__month=aujourdhui.month))),
        "annee": heures(_minutes(sessions.filter(date__year=aujourdhui.year))),
        "nb_matchs": matchs.count(),
        "victoires": bilan["v"],
        "defaites": bilan["d"],
        "raquettes": raquettes,
        "dernieres": sessions.select_related("raquette")[:8],
    })


# ---------- Séances ----------

@login_required
def sessions(request):
    qs = Session.objects.filter(joueur=request.user).select_related("raquette")
    filtre = request.GET.get("type", "")
    if filtre == "entrainement":
        qs = qs.filter(type=Session.Type.ENTRAINEMENT)
    elif filtre in ("simple", "double"):
        qs = qs.filter(type=Session.Type.MATCH, format=filtre)
    elif filtre == "match":
        qs = qs.filter(type=Session.Type.MATCH)
    return render(request, "jeu/sessions.html", {
        "sessions": qs[:300],
        "filtre": filtre,
        "total": heures(_minutes(qs)),
        "nb": qs.count(),
    })


def _derniere_raquette(user):
    """Raquette à proposer pour une nouvelle séance : la dernière utilisée encore en service,
    sinon la seule raquette en service s'il n'y en a qu'une."""
    derniere = (
        Session.objects.filter(joueur=user, raquette__active=True)
        .order_by("-date", "-pk").values_list("raquette_id", flat=True).first()
    )
    if derniere:
        return derniere
    en_service = list(Raquette.objects.filter(proprietaire=user, active=True).values_list("pk", flat=True)[:2])
    return en_service[0] if len(en_service) == 1 else None


@login_required
def session_form(request, pk=None):
    session = get_object_or_404(Session, pk=pk, joueur=request.user) if pk else None
    initial = {}
    if not session:
        derniere = Session.objects.filter(joueur=request.user).first()
        if derniere:
            initial = {
                "mon_classement": derniere.mon_classement,
                "surface": derniere.surface,
                "lieu": derniere.lieu,
            }
        initial["raquette"] = _derniere_raquette(request.user)
        if request.GET.get("type") == "match":
            initial["type"] = Session.Type.MATCH
    form = SessionForm(request.POST or None, instance=session, initial=initial, user=request.user)
    if form.is_valid():
        session = form.save(commit=False)
        session.joueur = request.user
        session.save()
        messages.success(request, f"Séance du {session.date:%d/%m} enregistrée ({session.duree_lisible}).")
        return redirect(_suivant(request, "tennis:accueil"))
    return render(request, "jeu/session_form.html", {
        "form": form,
        "session": session,
        "titre": "Modifier la séance" if session else "Nouvelle séance",
    })


@login_required
@require_POST
def session_supprimer(request, pk):
    session = get_object_or_404(Session, pk=pk, joueur=request.user)
    session.delete()
    messages.success(request, "Séance supprimée.")
    return redirect("tennis:sessions")


# ---------- Raquettes et cordages ----------

@login_required
def raquettes(request):
    return render(request, "jeu/raquettes.html", {
        "raquettes": Raquette.objects.filter(proprietaire=request.user).prefetch_related("cordages"),
    })


@login_required
def raquette_form(request, pk=None):
    raquette = get_object_or_404(Raquette, pk=pk, proprietaire=request.user) if pk else None
    form = RaquetteForm(request.POST or None, instance=raquette)
    if form.is_valid():
        raquette = form.save(commit=False)
        raquette.proprietaire = request.user
        raquette.save()
        messages.success(request, f"Raquette « {raquette} » enregistrée.")
        return redirect(raquette)
    return render(request, "jeu/form.html", {
        "form": form,
        "titre": f"Modifier {raquette}" if raquette else "Nouvelle raquette",
        "retour": raquette.get_absolute_url() if raquette else "/tennis/raquettes/",
    })


@login_required
def raquette_detail(request, pk):
    raquette = get_object_or_404(Raquette, pk=pk, proprietaire=request.user)
    return render(request, "jeu/raquette_detail.html", {
        "raquette": raquette,
        "cordages": raquette.cordages.all(),
        "total": heures(raquette.minutes_total),
        "nb_sessions": raquette.sessions.count(),
    })


@login_required
def cordage_form(request, raquette_pk=None, pk=None):
    if pk:
        cordage = get_object_or_404(Cordage, pk=pk, raquette__proprietaire=request.user)
        raquette = cordage.raquette
    else:
        cordage = None
        raquette = get_object_or_404(Raquette, pk=raquette_pk, proprietaire=request.user)
    initial = {}
    if not cordage:
        precedent = raquette.cordages.first() or Cordage.objects.filter(
            raquette__proprietaire=request.user
        ).first()
        if precedent:
            initial = {f: getattr(precedent, f) for f in ("marque", "nom", "jauge", "tension_montants", "tension_travers")}
    form = CordageForm(request.POST or None, instance=cordage, initial=initial)
    if form.is_valid():
        nouveau = form.save(commit=False)
        nouveau.raquette = raquette
        if not cordage:
            # Poser un nouveau cordage termine automatiquement celui qui était en place.
            for ancien in raquette.cordages.filter(date_fin__isnull=True, date_pose__lte=nouveau.date_pose):
                ancien.date_fin = nouveau.date_pose
                ancien.motif_fin = ancien.motif_fin or Cordage.Fin.USURE
                ancien.save()
        nouveau.save()
        messages.success(request, f"Cordage {nouveau} enregistré sur {raquette}.")
        return redirect(raquette)
    return render(request, "jeu/form.html", {
        "form": form,
        "titre": f"Modifier le cordage {cordage}" if cordage else f"Nouveau cordage · {raquette}",
        "intro": None if cordage else "Le cordage actuellement en place sera noté comme remplacé à la date de pose.",
        "retour": raquette.get_absolute_url(),
    })


@login_required
@require_POST
def cordage_casse(request, pk):
    cordage = get_object_or_404(Cordage, pk=pk, raquette__proprietaire=request.user, date_fin__isnull=True)
    cordage.date_fin = date.today()
    cordage.motif_fin = Cordage.Fin.CASSE
    cordage.save()
    messages.success(
        request, f"Cordage noté cassé aujourd'hui, après {cordage.heures_jeu} de jeu en {cordage.nb_jours} jours."
    )
    return redirect(_suivant(request, cordage.raquette.get_absolute_url()))


@login_required
@require_POST
def cordage_supprimer(request, pk):
    cordage = get_object_or_404(Cordage, pk=pk, raquette__proprietaire=request.user)
    raquette = cordage.raquette
    cordage.delete()
    messages.success(request, "Cordage supprimé.")
    return redirect(raquette)


# ---------- Statistiques ----------

def _periodes(choix, aujourdhui, premiere_date):
    """Liste de (clé, libellé, début, fin) pour la période choisie, de la plus ancienne à la plus récente."""
    periodes = []
    if choix == "semaine":
        lundi = aujourdhui - timedelta(days=aujourdhui.weekday())
        for i in range(15, -1, -1):
            debut = lundi - timedelta(weeks=i)
            fin = debut + timedelta(days=6)
            periodes.append((debut, f"{debut.day} {MOIS[debut.month - 1]}", debut, fin))
    elif choix == "mois":
        a, m = aujourdhui.year, aujourdhui.month
        for i in range(11, -1, -1):
            mm, aa = m - i, a
            while mm <= 0:
                mm += 12
                aa -= 1
            debut = date(aa, mm, 1)
            fin = (date(aa + (mm == 12), mm % 12 + 1, 1)) - timedelta(days=1)
            periodes.append((debut, f"{MOIS[mm - 1]} {str(aa)[2:]}", debut, fin))
    else:
        premiere = min(premiere_date.year if premiere_date else aujourdhui.year, aujourdhui.year)
        for aa in range(max(premiere, aujourdhui.year - 9), aujourdhui.year + 1):
            periodes.append((date(aa, 1, 1), str(aa), date(aa, 1, 1), date(aa, 12, 31)))
    return periodes


@login_required
def stats(request):
    choix = request.GET.get("periode", "semaine")
    if choix not in ("semaine", "mois", "annee"):
        choix = "semaine"
    aujourdhui = date.today()
    toutes = Session.objects.filter(joueur=request.user)
    premiere = toutes.order_by("date").values_list("date", flat=True).first()
    periodes = _periodes(choix, aujourdhui, premiere)
    debut, fin = periodes[0][2], periodes[-1][3]

    cumul = defaultdict(lambda: defaultdict(int))
    for s in toutes.filter(date__gte=debut, date__lte=fin).only("date", "duree", "type", "format"):
        for cle, _lib, d, f in periodes:
            if d <= s.date <= f:
                cumul[cle][s.categorie] += s.duree
                break

    lignes = []
    for cle, lib, d, f in periodes:
        valeurs = [cumul[cle][c] for c, _ in CATEGORIES]
        lignes.append({"libelle": lib, "valeurs": [heures(v) if v else "" for v in valeurs], "total": heures(sum(valeurs))})
    donnees = {
        "labels": [p[1] for p in periodes],
        "series": [
            {"cle": c, "nom": nom, "heures": [round(cumul[p[0]][c] / 60, 2) for p in periodes]}
            for c, nom in CATEGORIES
        ],
    }
    total = sum(sum(v.values()) for v in cumul.values())
    nb_periodes = len(periodes)
    return render(request, "jeu/stats.html", {
        "choix": choix,
        "donnees": json.dumps(donnees),
        "lignes": list(reversed(lignes)),
        "categories": CATEGORIES,
        "total": heures(total),
        "moyenne": heures(total / nb_periodes if nb_periodes else 0),
        "unite": {"semaine": "semaine", "mois": "mois", "annee": "an"}[choix],
        "vide": total == 0,
    })


@login_required
def stats_cordages(request):
    cordages = list(
        Cordage.objects.filter(raquette__proprietaire=request.user).select_related("raquette")
    )
    groupes = defaultdict(list)
    for c in cordages:
        c.minutes = c.minutes_jeu
        groupes[c.nom_complet.lower()].append(c)

    resume = []
    for liste in groupes.values():
        finis = [c for c in liste if not c.en_place]
        casses = [c for c in finis if c.motif_fin == Cordage.Fin.CASSE]
        resume.append({
            "nom": liste[0].nom_complet,
            "poses": len(liste),
            "casses": len(casses),
            "moy_heures": heures(sum(c.minutes for c in finis) / len(finis)) if finis else "—",
            "moy_jours": round(sum(c.nb_jours for c in finis) / len(finis)) if finis else None,
            "max_heures": heures(max(c.minutes for c in finis)) if finis else "—",
            "tri": -len(liste),
        })
    resume.sort(key=lambda r: (r["tri"], r["nom"]))
    return render(request, "jeu/stats_cordages.html", {"resume": resume, "cordages": cordages})
