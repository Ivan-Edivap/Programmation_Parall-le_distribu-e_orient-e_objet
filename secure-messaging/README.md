# Chat Securise

Application de messagerie distribuee en Python avec architecture client-serveur, interface Tkinter, chiffrement des echanges applicatifs et persistance SQLite.

## Fonctionnalites implementees

- Connexion avec pseudonyme.
- Serveur TCP sur le port `8888`.
- Gestion de plusieurs clients avec `threading`.
- Messages publics diffuses a tous les utilisateurs connectes.
- Messages prives routes vers le destinataire.
- Liste des utilisateurs connectes dans l'interface.
- Historique des 50 derniers messages publics a la connexion.
- Recuperation d'historique public/prive cote serveur via messages `get_history`.
- Stockage des utilisateurs, messages publics, messages prives et horodatages dans SQLite.
- Chiffrement Fernet des messages JSON apres le handshake.

## Technologies

- Python 3.10 ou superieur.
- `socket`
- `threading`
- `tkinter`
- `sqlite3`
- `cryptography` avec Fernet.

## Installation

```bash
python -m venv venv
venv\Scripts\activate
pip install -r requirements.txt
```

## Utilisation

Lancer le serveur dans un premier terminal :

```bash
python server.py
```

Lancer un ou plusieurs clients dans d'autres terminaux :

```bash
python client.py
```

Au demarrage du client, entrer un pseudonyme. Les commandes disponibles dans l'interface sont :

- `/aide` : afficher l'aide.
- `/users` : demander la liste des utilisateurs connectes.
- `/history` : afficher l'historique public.
- `/history @nom [limite]` : afficher l'historique prive avec un utilisateur.
- `/private @nom` : passer en mode message prive avec un utilisateur connecte.
- `/cancel` : annuler le mode prive.
- `@nom message` : envoyer un message prive ponctuel.
- `/clear` : effacer l'affichage local du chat.

## Protocole de communication

1. Le client ouvre une connexion TCP vers `127.0.0.1:8888`.
2. Le client envoie son pseudonyme en UTF-8.
3. Le serveur genere une cle Fernet propre a cette connexion.
4. Le serveur envoie la longueur de la cle sur 10 caracteres, puis la cle.
5. Le client repond `ACK`.
6. Tous les messages applicatifs suivants sont des objets JSON chiffres avec Fernet, precedes par une longueur sur 10 caracteres.

Types de messages principaux :

- `public` : message public.
- `private` : message prive.
- `private_confirm` : confirmation d'envoi prive.
- `get_history` : demande d'historique.
- `history` / `history_response` : reponse d'historique.
- `get_users` / `user_list` : liste des utilisateurs connectes.
- `system` / `error` : messages systeme.

## Chiffrement

L'application utilise Fernet via la bibliotheque `cryptography`. Fernet combine AES en mode CBC avec HMAC-SHA256 pour assurer confidentialite et integrite des donnees chiffrees.

Ce qui est chiffre :

- les messages JSON applicatifs apres le handshake ;
- le contenu des messages publics et prives pendant leur transport entre client et serveur.

Gestion des cles :

- le serveur genere une cle Fernet par connexion client ;
- le client utilise cette cle pour chiffrer et dechiffrer les messages de la session.

Limites :

- le pseudonyme initial et la cle Fernet sont transmis en clair pendant le handshake ;
- ce n'est donc pas un vrai chiffrement de bout en bout ;
- le serveur peut lire les messages pour les router et les sauvegarder ;
- pour une version plus securisee, il faudrait ajouter TLS ou un echange de cles authentifie.

## Base de donnees

La base SQLite est creee automatiquement au demarrage dans `chat_app.db`.

Table `users` :

- `id`
- `username`
- `created_at`
- `last_active`

Table `messages` :

- `id`
- `sender_id`
- `recipient_id`
- `content`
- `is_public`
- `timestamp`

## Structure du projet

```text
.
├── client.py
├── server.py
├── database.py
├── encryption.py
├── config.py
├── requirements.txt
├── README.md
├── .gitignore
```

## Captures d'ecran



## Auteur

APEKU EDYOTRE Patrick.

## Limites connues

- Le handshake n'est pas protege par TLS.
- Les messages prives envoyes a un utilisateur hors ligne sont stockes, mais aucune notification n'est envoyee a sa prochaine connexion.
