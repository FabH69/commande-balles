# Mise en ligne sur PythonAnywhere

Tout se fait avec le script `deploiement/installer_pythonanywhere.sh`, depuis une console **Bash** :

    cd ~
    git clone https://github.com/FabH69/commande-balles.git
    bash ~/commande-balles/deploiement/installer_pythonanywhere.sh

Le script installe les bibliothèques, prépare la base, écrit le fichier WSGI et crée le compte `fabien`.
Si un fichier `~/balles-export.json` (export des données) est présent et que la base est vide, il est repris.

Prérequis : une appli web dans l'onglet **Web** (*Manual configuration*, Python 3.12), avec
- *Virtualenv* : `/home/<login>/.virtualenvs/balles`
- *Static files* : URL `/static/` → `/home/<login>/commande-balles/staticfiles`

L'appli répond sur `https://<login>.pythonanywhere.com/balles/`.

## Mettre à jour

    cd ~/commande-balles && git pull && bash deploiement/installer_pythonanywhere.sh

## Sauvegarde

Les données sont dans `~/commande-balles/db.sqlite3`. Export lisible :
`~/.virtualenvs/balles/bin/python ~/commande-balles/manage.py dumpdata commandes --indent 2 > ~/balles-sauvegarde.json`
