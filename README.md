# Commandes groupées de balles de tennis

Petit site pour gérer les commandes groupées de balles :

- **Joueurs** : nom, téléphone, e-mail, club.
- **Commandes** : prix de la boîte, % de commission, date limite, lieu de remise.
- **Qui prend combien** : on ajoute les joueurs à la commande avec leur nombre de boîtes ;
  le site calcule le total de boîtes à commander, le montant et la commission.
- **Suivi** : payé / prévenu / remis pour chaque joueur.
- **Messages « balles arrivées »** : quand la commande passe en « Reçue », la page
  *Prévenir les joueurs* prépare un message personnalisé pour chacun (boutons WhatsApp,
  SMS, e-mail) et un récapitulatif à coller dans le groupe WhatsApp.

## Suivi tennis (`/tennis/`)

Une deuxième appli, indépendante des commandes, pour suivre son propre jeu :

- **Séances** : date, durée, entraînement ou match, simple ou double, raquette utilisée.
  Pour un match : tournoi, adversaire et son classement FFT, partenaire, score, résultat,
  mon classement du moment.
- **Raquettes** : marque, modèle, poids, tamis, plan de cordage.
- **Cordages** : nom, jauge, tension (montants/travers), date de pose, date de casse.
  Le temps de jeu d'un cordage est calculé à partir des séances jouées avec la raquette.
  Bouton « Cassé aujourd'hui » ; poser un nouveau cordage clôt l'ancien.
- **Stats** : graphique des heures de jeu par semaine, mois ou année (entraînement /
  match simple / match double) et durée de vie moyenne de chaque cordage.

Chaque compte ne voit que ses propres données. Données d'essai :
`python manage.py donnees_demo_tennis <identifiant>`.

## Lancer en local

```
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python manage.py migrate
.venv/bin/python manage.py createsuperuser
.venv/bin/python manage.py demo_balles    # facultatif : données fictives
.venv/bin/python manage.py runserver
```

Puis ouvrir http://127.0.0.1:8000/balles/ et se connecter avec le compte créé.

Mise en ligne sur PythonAnywhere : voir [DEPLOIEMENT.md](DEPLOIEMENT.md).
