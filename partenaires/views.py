import json
from datetime import timedelta
from functools import wraps
from urllib.parse import quote

from django.conf import settings
from django.contrib import messages
from django.contrib.auth import login
from django.contrib.auth.decorators import login_required
from django.db import IntegrityError, transaction
from django.db.models import Count, Prefetch, Q
from django.http import Http404, HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.template.loader import render_to_string
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET, require_POST

from . import push
from .forms import PHOTOS_MAX, AnnonceForm, InscriptionForm, ProfilForm, SignalementForm, VenteForm, lire_photos
from .models import (CLASSEMENTS, CRENEAUX, AbonnementPush, Annonce, Blocage, Conversation, Invitation, Message,
                     Participation, PhotoVente, Profil, Signalement, Vente)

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


# ---------- Messagerie ----------

MESSAGES_PAR_MINUTE = 20


def _mes_conversations(moi):
    return Conversation.objects.filter(Q(a=moi) | Q(b=moi))


def non_lus(moi):
    return Message.objects.filter(conversation__in=_mes_conversations(moi), lu_le__isnull=True).exclude(auteur=moi).count()


def _json_message(m, moi):
    return {"id": m.pk, "moi": m.auteur_id == moi.pk, "texte": m.texte,
            "heure": timezone.localtime(m.cree_le).strftime("%d/%m %H:%M")}


def _lire(conv, moi):
    """Marque comme lus les messages reçus et note que la conversation est ouverte."""
    maintenant = timezone.now()
    conv.messages.filter(lu_le__isnull=True).exclude(auteur=moi).update(lu_le=maintenant)
    Conversation.objects.filter(pk=conv.pk).update(**{conv.champ_vu(moi): maintenant})


@joueur_requis
def messagerie(request):
    moi = request.profil
    convs = (_mes_conversations(moi).filter(messages__isnull=False).distinct()
             .select_related("a", "b")
             .annotate(nb_non_lus=Count("messages", filter=Q(messages__lu_le__isnull=True) & ~Q(messages__auteur=moi))))
    bloques = set(Blocage.objects.filter(par=moi).values_list("bloque_id", flat=True))
    liste = []
    for c in convs:
        c.lui = c.autre(moi)
        c.dernier = c.messages.order_by("-pk").first()
        c.bloque = c.lui.pk in bloques
        liste.append(c)
    return render(request, "partenaires/messagerie.html", {"conversations": liste})


def _peut_ecrire(moi, lui):
    if lui.pk == moi.pk:
        return "Tu ne peux pas t'écrire à toi-même."
    if not lui.actif:
        return "Ce joueur n'est plus inscrit."
    if Blocage.objects.filter(par=moi, bloque=lui).exists():
        return f"Tu as bloqué {lui.nom}. Débloque-le pour lui écrire."
    if Blocage.objects.filter(par=lui, bloque=moi).exists():
        return "Tu ne peux plus écrire à ce joueur."
    return ""


@never_cache
@joueur_requis
def conversation(request, pk):
    moi = request.profil
    lui = get_object_or_404(Profil, pk=pk)
    if lui.pk == moi.pk:
        return redirect("partenaires:messagerie")
    ajax = request.headers.get("X-Requested-With") == "fetch"
    if request.method == "POST":
        erreur = _peut_ecrire(moi, lui)
        texte = (request.POST.get("texte") or "").strip()[:1000]
        if not erreur and not texte:
            erreur = "Le message est vide."
        if not erreur:
            il_y_a_une_minute = timezone.now() - timedelta(minutes=1)
            if Message.objects.filter(auteur=moi, cree_le__gte=il_y_a_une_minute).count() >= MESSAGES_PAR_MINUTE:
                erreur = "Doucement : attends une minute avant d'envoyer d'autres messages."
        if erreur:
            if ajax:
                return JsonResponse({"erreur": erreur}, status=400)
            messages.error(request, erreur)
            return redirect("partenaires:conversation", pk=lui.pk)
        conv = Conversation.entre(moi, lui)
        m = Message.objects.create(conversation=conv, auteur=moi, texte=texte)
        Conversation.objects.filter(pk=conv.pk).update(maj_le=m.cree_le)
        conv.refresh_from_db()
        if not conv.ouverte_par(lui):
            push.envoyer(lui, moi.nom, texte[:140], reverse("partenaires:conversation", args=[moi.pk]),
                         tag=f"conv-{conv.pk}")
        if ajax:
            return JsonResponse({"message": _json_message(m, moi)})
        return redirect("partenaires:conversation", pk=lui.pk)

    conv = Conversation.entre(moi, lui, creer=False)
    fil = []
    if conv:
        _lire(conv, moi)
        fil = list(conv.messages.all())
    return render(request, "partenaires/conversation.html", {
        "lui": lui, "fil": fil, "dernier_id": fil[-1].pk if fil else 0,
        "interdit": _peut_ecrire(moi, lui),
        "je_bloque": Blocage.objects.filter(par=moi, bloque=lui).exists(),
        "texte_initial": (request.GET.get("texte") or "")[:1000],
    })


@never_cache
@require_GET
@joueur_requis
def nouveaux(request, pk):
    """Appelé toutes les quelques secondes par la page ouverte : messages arrivés depuis `apres`."""
    moi = request.profil
    lui = get_object_or_404(Profil, pk=pk)
    conv = Conversation.entre(moi, lui, creer=False)
    if conv is None:
        return JsonResponse({"messages": []})
    try:
        apres = int(request.GET.get("apres", 0))
    except ValueError:
        apres = 0
    arrives = list(conv.messages.filter(pk__gt=apres))
    _lire(conv, moi)
    return JsonResponse({"messages": [_json_message(m, moi) for m in arrives]})


@joueur_requis
def bloquer(request, pk):
    """GET : écran de confirmation (Bloquer / Annuler). POST : bloque, ou débloque s'il l'était."""
    moi = request.profil
    lui = get_object_or_404(Profil, pk=pk)
    if lui.pk == moi.pk:
        return redirect("partenaires:messagerie")
    existant = Blocage.objects.filter(par=moi, bloque=lui)
    if request.method != "POST":
        if existant.exists():
            return redirect("partenaires:conversation", pk=lui.pk)
        return render(request, "partenaires/bloquer.html", {"lui": lui})
    if existant.exists():
        existant.delete()
        messages.info(request, f"{lui.nom} est débloqué.")
    else:
        Blocage.objects.create(par=moi, bloque=lui)
        messages.info(request, f"{lui.nom} est bloqué : plus aucun message entre vous.")
    return redirect("partenaires:conversation", pk=lui.pk)


@joueur_requis
def signaler(request, pk):
    moi = request.profil
    lui = get_object_or_404(Profil, pk=pk)
    if lui.pk == moi.pk:
        return redirect("partenaires:messagerie")
    form = SignalementForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        s = form.save(commit=False)
        s.par, s.joueur = moi, lui
        s.save()
        if form.cleaned_data.get("bloquer"):
            Blocage.objects.get_or_create(par=moi, bloque=lui)
        for staff in Profil.objects.filter(user__is_staff=True, actif=True).exclude(pk=moi.pk):
            push.envoyer(staff, "Nouveau signalement", f"{lui.nom} signalé par {moi.nom}",
                         "/admin/partenaires/signalement/", tag="signalement")
        messages.success(request, "Merci. Le club va regarder ton signalement, ton nom n'est pas transmis au joueur.")
        return redirect("partenaires:conversation", pk=lui.pk)
    return render(request, "partenaires/signaler.html", {"form": form, "lui": lui})


# ---------- Notifications sur le téléphone ----------

def _json(request):
    try:
        return json.loads(request.body or b"{}")
    except ValueError:
        return {}


@require_POST
@joueur_requis
def push_abonner(request):
    d = _json(request)
    endpoint, cles = d.get("endpoint", ""), d.get("keys") or {}
    if not endpoint.startswith("https://") or not cles.get("p256dh") or not cles.get("auth"):
        return JsonResponse({"erreur": "Abonnement incomplet."}, status=400)
    AbonnementPush.objects.update_or_create(endpoint=endpoint, defaults={
        "profil": request.profil, "p256dh": cles["p256dh"][:200], "auth": cles["auth"][:100],
        "appareil": request.headers.get("User-Agent", "")[:200]})
    return JsonResponse({"ok": True})


@require_POST
@joueur_requis
def push_desabonner(request):
    AbonnementPush.objects.filter(profil=request.profil, endpoint=_json(request).get("endpoint", "")).delete()
    return JsonResponse({"ok": True})


@require_POST
@joueur_requis
def push_essai(request):
    n = push.envoyer(request.profil, "Partenaire club", "Les notifications marchent sur ce téléphone 🎾",
                     reverse("partenaires:messagerie"), tag="essai")
    return JsonResponse({"envoyes": n})


@require_GET
def service_worker(request):
    r = HttpResponse(render_to_string("partenaires/sw.js"), content_type="application/javascript")
    r["Cache-Control"] = "no-cache"
    return r


@require_GET
def manifeste(request):
    return JsonResponse({
        "name": "Partenaire club", "short_name": "Partenaire",
        "start_url": reverse("partenaires:accueil"), "scope": reverse("partenaires:accueil"),
        "display": "standalone", "background_color": "#ffffff", "theme_color": "#2a3b7f", "lang": "fr",
        "icons": [{"src": f"/{settings.STATIC_URL.strip('/')}/partenaires/icone-{t}.png", "sizes": f"{t}x{t}",
                   "type": "image/png", "purpose": "any maskable"} for t in (192, 512)],
    }, content_type="application/manifest+json")


# ---------- Vente de matériel ----------

def _ventes():
    return Vente.objects.filter(retiree=False).select_related("auteur").prefetch_related(
        Prefetch("photos", queryset=PhotoVente.objects.only("pk", "vente_id")))


@joueur_requis
def materiel(request):
    moi = request.profil
    filtre = request.GET.get("f", "tout")
    ventes = _ventes()
    if filtre == "mes":
        ventes = ventes.filter(auteur=moi)
    else:
        ventes = ventes.filter(vendu=False, auteur__actif=True)
        if filtre in Vente.Categorie.values:
            ventes = ventes.filter(categorie=filtre)
        elif filtre == "donner":
            ventes = ventes.filter(prix=0)
    filtres = [("tout", "Tout"), *Vente.Categorie.choices, ("donner", "À donner"), ("mes", "Mes ventes")]
    return render(request, "partenaires/materiel.html", {"ventes": ventes, "filtre": filtre, "filtres": filtres})


def _partage_vente(request, v):
    texte = (
        f"🎾 À vendre au club : {v.titre}\n"
        f"{v.prix_affiche} · {v.get_etat_display()}"
        + (f"\n{v.description[:200]}" if v.description else "")
        + f"\n\nIntéressé ? 👉 {request.build_absolute_uri(reverse('partenaires:vente', args=[v.pk]))}"
    )
    return {"texte": texte, "lien": "https://wa.me/?text=" + quote(texte)}


@joueur_requis
def vente(request, pk):
    v = get_object_or_404(_ventes(), pk=pk)
    moi = request.profil
    if v.auteur_id != moi.pk and not v.auteur.actif:
        raise Http404
    question = f"Bonjour, ton annonce « {v.titre} » ({v.prix_affiche}) m'intéresse. Elle est toujours disponible ?"
    return render(request, "partenaires/vente.html", {
        "v": v, "photos": v.photos.all(), "partage": _partage_vente(request, v),
        "ecrire": reverse("partenaires:conversation", args=[v.auteur_id]) + "?texte=" + quote(question),
    })


def _enregistrer_vente(request, v=None):
    moi = request.profil
    form = VenteForm(request.POST or None, instance=v)
    erreur_photos = ""
    if request.method == "POST":
        a_supprimer = set(request.POST.getlist("supprimer_photo")) if v else set()
        restantes = [p for p in v.photos.all() if str(p.pk) not in a_supprimer] if v else []
        photos, erreur_photos = lire_photos(request.FILES.getlist("photos"), deja=len(restantes))
        if form.is_valid() and not erreur_photos:
            with transaction.atomic():
                nouvelle = form.save(commit=False)
                if v is None:
                    nouvelle.auteur = moi
                nouvelle.save()
                if v:
                    nouvelle.photos.filter(pk__in=[p for p in a_supprimer if p.isdigit()]).delete()
                PhotoVente.objects.bulk_create([PhotoVente(vente=nouvelle, donnees=o, type_mime=m) for o, m in photos])
            if v is None:
                messages.success(request, "Annonce publiée. Partage-la dans le groupe WhatsApp du club.")
                return redirect(reverse("partenaires:vente", args=[nouvelle.pk]) + "?nouvelle=1")
            messages.success(request, "Annonce modifiée.")
            return redirect("partenaires:vente", pk=nouvelle.pk)
    return render(request, "partenaires/vendre.html", {
        "form": form, "v": v, "photos": v.photos.all() if v else [], "erreur_photos": erreur_photos,
        "photos_max": PHOTOS_MAX,
    })


@joueur_requis
def vendre(request):
    return _enregistrer_vente(request)


@joueur_requis
def modifier_vente(request, pk):
    return _enregistrer_vente(request, get_object_or_404(Vente, pk=pk, auteur=request.profil, retiree=False))


@require_POST
@joueur_requis
def vendu(request, pk):
    v = get_object_or_404(Vente, pk=pk, auteur=request.profil, retiree=False)
    v.vendu = not v.vendu
    v.save(update_fields=["vendu"])
    messages.info(request, "Bravo, c'est vendu ! L'annonce n'apparaît plus dans la liste." if v.vendu
                  else "L'annonce est de nouveau en vente.")
    return redirect("partenaires:vente", pk=pk)


@require_POST
@joueur_requis
def supprimer_vente(request, pk):
    get_object_or_404(Vente, pk=pk, auteur=request.profil).delete()
    messages.info(request, "Annonce supprimée.")
    return redirect(reverse("partenaires:materiel") + "?f=mes")


@require_GET
@joueur_requis
def photo_vente(request, pk):
    p = get_object_or_404(PhotoVente, pk=pk, vente__retiree=False)
    r = HttpResponse(bytes(p.donnees), content_type=p.type_mime)
    r["Cache-Control"] = "private, max-age=2592000, immutable"  # une photo ne change jamais
    r["X-Content-Type-Options"] = "nosniff"
    return r
