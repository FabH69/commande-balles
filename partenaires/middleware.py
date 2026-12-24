from django.shortcuts import redirect

# Chemins ouverts aux joueurs du club qui ne sont pas « staff ».
# /tennis/ : chaque compte n'y voit que ses propres séances et raquettes.
OUVERTS = ("/partenaires/", "/tennis/", "/static/")


class AccesJoueursMiddleware:
    """Les joueurs du club ne voient que « Trouver un partenaire ».

    Un compte connecté sans le statut « équipe » (is_staff) est renvoyé vers
    /partenaires/ s'il tente d'ouvrir Balles, ses commandes, ses commissions ou
    l'admin. Le suivi tennis reste ouvert : les données y sont propres à chaque compte.
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        user = getattr(request, "user", None)
        if user is not None and user.is_authenticated and not user.is_staff:
            if not request.path.startswith(OUVERTS):
                return redirect("partenaires:accueil")
        return self.get_response(request)
