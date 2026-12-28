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
- **Messages** : deux joueurs s'écrivent dans l'appli (bouton « Écrire » sur la fiche
  d'un joueur ou d'une annonce) sans donner leur numéro. Pastille rouge sur l'onglet
  *Messages* pour les messages non lus. Conversation ouverte : les nouveaux messages
  arrivent seuls toutes les 8 secondes (30 s après 3 min de calme, rien quand la page
  est cachée, pour ménager l'hébergement gratuit).
- **Matériel** : onglet *Matériel* de la barre du bas. Un joueur met en vente (ou donne)
  raquette, cordage, chaussures, sac… avec jusqu'à 3 photos, un état et un prix. Les
  autres filtrent par catégorie et cliquent « Écrire au vendeur » : la messagerie s'ouvre
  avec un premier message prêt. Le vendeur marque « C'est vendu », modifie ou supprime son
  annonce, et peut la partager sur WhatsApp. Paiement et remise se règlent entre joueurs.
  Les photos sont réduites par le téléphone avant l'envoi (~200 Ko) et gardées dans la
  base : rien à régler sur PythonAnywhere. Une annonce déplacée se masque dans l'admin,
  *Annonces de matériel*, case *Retirée*.
- **Notifications** : chaque joueur les active une fois (onglet *Messages* ou *Profil*).
  Android : avec Chrome. iPhone : il faut d'abord ajouter l'appli à l'écran d'accueil
  depuis Safari, l'appli l'explique. Firefox ne marche pas (son serveur de
  notifications n'est pas joignable depuis PythonAnywhere gratuit).
- **Bloquer / signaler** : en bas de chaque conversation. Un joueur bloqué ne peut plus
  écrire (et on ne peut plus lui écrire). Les signalements arrivent dans l'admin,
  *Signalements* (vous recevez aussi une notification si vous les avez activées) ;
  cochez *Traité* une fois réglé. Le contenu des messages n'est pas affiché dans
  l'admin : il reste privé entre les deux joueurs.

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

Après `git pull`, relancez `bash deploiement/installer_pythonanywhere.sh` puis *Reload*
dans l'onglet Web. Le script installe la bibliothèque des notifications (cryptography, sans cache pip) et
crée une seule fois la clé des notifications (`.vapid-prive.pem`, hors du dépôt, à ne
pas supprimer : sinon chaque joueur doit réactiver les notifications).

Données fictives pour essayer en local : `python manage.py demo_partenaires`
(comptes `joueur1@demo.local` … `joueur7@demo.local`, mot de passe `demo-tennis-2026`).
Ne la lancez pas sur le site du club.
