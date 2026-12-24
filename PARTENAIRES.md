# Trouver un partenaire (joueurs du club)

Appli `partenaires`, à l'adresse **/partenaires/** du site. Les joueurs du club y
publient des annonces de parties et y trouvent des partenaires de leur niveau.

- **Annonces** : jour, heure, simple ou double, match ou entraînement, fourchette de
  classement. « Je suis partant » prend la place (1 en simple, 3 en double).
- **Joueurs** : ceux proches de ton classement (± 3 échelons), triés selon les créneaux
  habituels en commun ; filtre par créneau.
- **Partage WhatsApp** : chaque annonce a un message prêt et un bouton qui ouvre
  WhatsApp ; le joueur choisit le groupe du club et envoie. Le lien du message mène à
  l'annonce.
- **Téléphone** : visible seulement entre l'auteur et les partants d'une même partie.

## Ouvrir les inscriptions

1. Dans l'admin (`/admin/`), section *Trouver un partenaire* → **Liens d'inscription**
   → *Ajouter*. Enregistrez : le lien s'affiche, du type
   `https://VOTRE_SITE/partenaires/inscription/AbC123xyz/`.
2. Donnez ce lien aux joueurs (groupe WhatsApp du club, affichage au club…).
   Pour fermer les inscriptions, décochez *Active*.
3. Chaque joueur crée son compte (e-mail + mot de passe), coche « 18 ans ou plus » et
   remplit son profil. Il se reconnecte ensuite sur `/partenaires/connexion/`.

## Qui voit quoi

- Les comptes des joueurs n'ont pas le statut « équipe » : ils ne voient **que**
  `/partenaires/` et `/tennis/`. Les commandes de balles, les commissions et l'admin
  les renvoient vers les annonces. Dans le suivi tennis, chaque compte ne voit que ses
  propres séances et raquettes : vos données restent privées.
- Votre compte (« équipe » / superutilisateur) garde tout. La première fois que vous
  ouvrez `/partenaires/`, remplissez votre profil joueur.
- Pour retirer un joueur : admin → *Joueurs* → décochez *Actif* (ou supprimez son
  compte dans *Utilisateurs*).

## Mise à jour du site

Après `git pull`, comme d'habitude : `python manage.py migrate` puis
`python manage.py collectstatic --noinput`, et *Reload* dans l'onglet Web.

Données fictives pour essayer en local : `python manage.py demo_partenaires`
(comptes `joueur1@demo.local` … `joueur7@demo.local`, mot de passe `demo-tennis-2026`).
Ne la lancez pas sur le site du club.
