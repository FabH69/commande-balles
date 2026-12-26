#!/bin/bash
# Installe ou met à jour l'appli Balles seule sur PythonAnywhere. Depuis une console Bash :
#     bash ~/commande-balles/deploiement/installer_pythonanywhere.sh
# Si le fichier ~/balles-export.json existe et que la base est vide, ses données sont reprises une seule fois
# (le fichier est ensuite renommé). Une base qui contient des données n'est jamais écrasée.
set -e
PYTHON="${PYTHON:-python3.12}"
APPLI="$HOME/commande-balles"
VENV="$HOME/.virtualenvs/balles"
DOMAINE="$(echo "$USER" | tr 'A-Z' 'a-z').pythonanywhere.com"
WSGI="/var/www/$(echo "$DOMAINE" | tr '.' '_')_wsgi.py"
SECRET="$HOME/.commande-balles-secret"
EXPORT="$HOME/balles-export.json"

cd "$APPLI"
echo "1/4 Bibliothèques…"
[ -d "$VENV" ] || $PYTHON -m venv "$VENV"
# --no-cache-dir : le compte gratuit a peu de place disque (le cache de pip le remplit vite).
"$VENV/bin/pip" install -q --no-cache-dir -r requirements.txt

[ -f "$SECRET" ] || "$VENV/bin/python" -c "import secrets; print(secrets.token_urlsafe(50))" > "$SECRET"
chmod 600 "$SECRET"
export DJANGO_SECRET_KEY="$(cat "$SECRET")" DJANGO_DEBUG=0 DJANGO_ALLOWED_HOSTS="$DOMAINE"

echo "2/4 Base de données…"
"$VENV/bin/python" manage.py migrate -v0
"$VENV/bin/python" manage.py collectstatic --noinput -v0
# Clé des notifications sur le téléphone : créée une seule fois (fichier .vapid-prive.pem, hors du dépôt).
"$VENV/bin/python" manage.py shell -c "from partenaires.push import cle_publique; cle_publique()"
VIDE=$("$VENV/bin/python" manage.py shell -c "from commandes.models import Joueur, Commande; print(int(not Joueur.objects.exists() and not Commande.objects.exists()))")
if [ -f "$EXPORT" ] && [ "$VIDE" = "1" ]; then
  "$VENV/bin/python" manage.py loaddata "$EXPORT"
  # Renommé après la reprise : un nouveau lancement du script ne le recharge jamais.
  mv "$EXPORT" "$EXPORT.importe-$(date +%Y%m%d-%H%M%S)"
elif [ -f "$EXPORT" ]; then
  echo "    $EXPORT ignoré : la base contient déjà des données (elles ne sont pas écrasées)."
fi
"$VENV/bin/python" manage.py shell -c "from commandes.models import *; print(f'    {Joueur.objects.count()} joueurs, {Article.objects.count()} articles, {Commande.objects.count()} commandes, {Ligne.objects.count()} lignes')"

echo "3/4 Configuration du site $DOMAINE…"
if [ ! -f "$WSGI" ]; then
  echo "ERREUR : pas d'appli web. Onglet Web > Add a new web app > Manual configuration > Python 3.12, puis relancez."
  exit 1
fi
cat > "$WSGI" <<WSGI_EOF
import os, sys
sys.path.insert(0, "$APPLI")
os.environ["DJANGO_SETTINGS_MODULE"] = "config.settings"
os.environ["DJANGO_SECRET_KEY"] = open("$SECRET").read().strip()
os.environ["DJANGO_DEBUG"] = "0"
os.environ["DJANGO_ALLOWED_HOSTS"] = "$DOMAINE"
from django.core.wsgi import get_wsgi_application
application = get_wsgi_application()
WSGI_EOF
touch "$WSGI"

echo "4/4 Compte de connexion"
if "$VENV/bin/python" manage.py shell -c "from django.contrib.auth.models import User; exit(0 if User.objects.filter(is_superuser=True).exists() else 1)"; then
  echo "    Un compte existe déjà."
else
  echo "    Choisissez votre mot de passe (il ne s'affiche pas pendant la saisie) :"
  "$VENV/bin/python" manage.py createsuperuser --username fabien --email ""
fi
echo
echo "Terminé. Dans l'onglet Web, vérifiez Virtualenv = $VENV et Static files /static/ = $APPLI/staticfiles, cliquez Reload,"
echo "puis ouvrez https://$DOMAINE/balles/"
