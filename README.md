# Pretendo LAN

Serveur **Pretendo Network** auto-hébergé pour **Wii U** et **3DS**, pensé pour le **réseau local** (LAN). **Mario Kart 8** et **Splatoon** ont été la priorité et fonctionnent tout deux "out of the box" sans Internet une fois le serveur installé et configuré.

Le projet s'appuie sur [MatthewL246/pretendo-docker](https://github.com/MatthewL246/pretendo-docker) (archivé) et y ajoute ce qui manquait en matière de stabilité et d'administration :

| | |
|---|---|
| 🏁 **Mario Kart 8** | Serveur Python basé sur les sources utilisés par Pretendo [Newtendo](https://github.com/Newtendo-Network/nex_mario_kart_8), configuré et fonctionnel dès la fin de l'installation. |
| 📦 **Autonome** | Code des serveurs dans le dépôt, images de base figées par leur empreinte pour les sources qui n'ont plus de mise à jour |
| 🔒 **Stabilité** | Images et dépendances figées, sous-réseaux Docker fixés, rotation des logs, plafond mémoire pour mitmproxy |
| 📶 **Hors ligne** | DNS local pour les consoles, test de connexion de la Wii U et liens des mails servis en local. La création de PNID est prévue pour fonctionner sans Internet (images de Mii de repli). Test NAT des consoles servi en local, sur une seconde IP du serveur (sans elle, il passe par les serveurs publics de Pretendo et demande Internet) |
| 🌐 **Site web** | Inscription d'un PNID, compte et Mii depuis un PC, sur `http://IP:8888`, sans réglage sur le PC ou depuis une WiiU |
| 🎮 **Wii U non modifiées** | SSSL configuré automatiquement : rien à installer sur la console |
| 🖥️ **Administration web** | Services, connexions des consoles, logs, comptes, mails, certificats, clés SpotPass, DHCP, rotation de Splatoon, communautés Miiverse... qui n'existait pas à l'origine dans le dépôt de MatthewL246 |
| 💬 **Communautés Miiverse** *(expérimental)* | Création de la communauté d'un jeu depuis l'interface web, à partir d'une liste préremplie des jeux en ligne populaires de la Wii U et de la 3DS, ou en saisissant les Title ID d'un autre jeu. **Fonction expérimentale, à tester plus largement avec les jeux** : communautés validées sur console pour Mario Kart 8, Splatoon, Star Fox Zero, Mario Party 10, Rayman Legends et Resident Evil: Revelations |
| 🏝️ **Place Wara Wara** | La place du menu Wii U montre les communautés Miiverse des jeux, avec leurs icônes (lues sur une Wii U : `pretendo icones`), les dessins et les Mii des joueurs |
| 🦑 **Splatoon** | Rotation des stages fabriquée sur le serveur (créneaux de 2 h, renouvelée chaque nuit, changeable à la main) et fichier Splatfest, sans contenu de Nintendo : le mode en ligne s'ouvre. Place centrale peuplée par les messages Miiverse des joueurs |
| 💾 **Pérennité** | Sauvegarde nocturne automatique, restauration et migration de machine en une commande |
| 🔄 **Mises à jour** | Brique par brique, avec sauvegarde préalable et retour arrière automatique |
| 🧩 **Extensible** | Chaque serveur de jeu est un module (`games/<jeu>/`) |

> ⚠️ Projet communautaire non affilié à Nintendo ni à Pretendo Network. Aucune clé ou donnée Nintendo n'est distribuée : les clés optionnelles (SpotPass) doivent être extraites d'une console WiiU et ne concerne que certaines fonctionnalité spécifiques. Les fichiers SpotPass de Splatoon livrés (`splatoon/`) sont fabriqués par le projet : ils ne contiennent rien de Nintendo, et leur version chiffrée ne révèle pas les clés.

## Démarrage rapide

**Prérequis** : une machine sous **Debian 13**, en x86-64 avec AVX ou en ARM64. Prévoir 4 Go de RAM, **50 Go de disque** (64 conseillés : l'installation occupe environ 30 Go, cache de construction compris, puis 20 Go doivent rester libres pour chaque mise à jour) et une IP fixe sur le réseau local (une réservation DHCP dans la box suffit). Sur un réseau isolé, le serveur peut distribuer lui-même les adresses aux consoles ([DHCP des consoles](docs/09-dhcp.md)).

```bash
sudo apt install -y git
sudo git clone https://github.com/Dr-Wily/pretendo-LAN.git /opt/pretendo-lan
cd /opt/pretendo-lan
sudo ./install-all.sh
```

Le script d'installation vous posera quelques questions : choix de l'IP du serveur, IP d'une Wii U (facultatif, hérité du projet Pretendo-Docker de MatthewL246) et activation de SSSL. `install-all.sh` installe ensuite Docker et les autres prérequis, puis le noyau du serveur lui même. Si Docker et les prérequis sont déjà installés, `sudo ./install-server-only.sh` installe simplement le serveur (prérequis : [docs/01-installation.md](docs/01-installation.md#prérequis-dinstall-server-onlysh)). Comptez **20 à 60 minutes** pour une première installation.

Le code des serveurs Pretendo est dans ce dépôt (`sources/`, voir [sources/README.md](sources/README.md)) : l'installation ne dépend pas de la disponibilité de leurs dépôts GitHub. Le serveur Mario Kart 8, que sa licence (pas de licence déclarée en fait) ne permet pas de copier ici, est téléchargé depuis ses copies sur le GitHub du projet.

Il reste ensuite à :
1. ouvrir l'interface d'admin sur **http://IP-du-serveur:8090** (utilisateur `admin`, mot de passe : `sudo cat /opt/pretendo/admin-password.txt`) ;
2. configurer les consoles (voir ci-dessous) ;
3. créer un PNID, depuis la console ou depuis un navigateur sur **http://IP-du-serveur:8888/account/register**.

## Connecter une console

| Console | Méthode | Réglages sur la console | Guide |
|---|---|---|---|
| Wii U **non modifiée** (firmware 5.5.5+) | SSSL | DNS primaire et secondaire = IP du serveur | [docs/02-wiiu.md](docs/02-wiiu.md#méthode-b--wii-u-non-modifiée-sssl) |
| Wii U avec **Aroma** | Inkay | Plugin Inkay + DNS | [docs/02-wiiu.md](docs/02-wiiu.md#méthode-a--wii-u-avec-aroma--inkay-recommandée) |
| 3DS avec **Luma3DS** | Nimbus | Proxy + fichiers Nimbus | [docs/03-3ds.md](docs/03-3ds.md) |

## Documentation

1. [Installation du serveur](docs/01-installation.md)
2. [Connecter une Wii U](docs/02-wiiu.md)
3. [Connecter une 3DS](docs/03-3ds.md)
4. [Administration (interface web et commande `pretendo`)](docs/04-administration.md)
5. [Maintenance : sauvegardes, mises à jour, migration](docs/05-maintenance.md)
6. [Dépannage](docs/06-depannage.md)
7. [Architecture et choix techniques](docs/07-architecture.md)
8. [Ajouter un serveur de jeu](docs/08-ajouter-un-jeu.md)
9. [DHCP des consoles](docs/09-dhcp.md)

## Fonctionnalités testée :

| Fonction | Wii U + Inkay | Wii U SSSL | 3DS (Nimbus) |
|---|---|---|---|
| Création de PNID, comptes | ✅ | ✅ | non essayé (fourni par Pretendo) |
| Création de PNID par le site web (`:8888`) | ✅ testé, y compris hors ligne | ✅ | non essayé |
| Images des Mii | ✅ (avec Internet ; silhouette de repli hors ligne, `pretendo mii-refresh` ensuite) | ✅ | non essayé |
| Liste d'amis | ✅ | ✅ | non essayé (fourni par Pretendo) |
| Mario Kart 8 en ligne | ✅ testé | ✅ attendu | – |
| Tournois de Mario Kart 8 | ✅ attendu | ✅ testé (création, recherche, classement) | – |
| Splatoon : mode en ligne, rotation des stages (SpotPass), place centrale | ✅ attendu | ✅ testé (Wii U européennes : rotation annoncée, salon entre deux consoles, joueurs sur la place après un message Miiverse) | – |
| Minecraft, Wii U Chat | ✅ testés (voir [Jeux testés](#jeux-testés)) | ✅ testés | – |
| Super Mario Maker, Pikmin 3 | non essayé (serveurs fournis par Pretendo, installés) | non essayé | – |
| Super Mario 3D World, Pokkén Tournament, Resident Evil: Revelations (serveurs ajoutés en 1.11.0) | non essayé | ✅ testé pour 3D World (Miiverse) et Resident Evil (mode réseau, Miiverse) ; Pokkén : combat en ligne et classement | – |
| FAST Racing NEO (serveur ajouté en 1.14.0) | ✅ testé | ✅ testé (course entre deux consoles) | – |
| Appli Miiverse (Juxtaposition) | ✅ testé (messages publiés ; demande l'Inkay de ce serveur) | ❌ (navigateur intégré) | non essayé (partiel chez Pretendo) |
| Place Wara Wara du menu Wii U | ✅ attendu | ✅ testé (icônes des communautés, dessins, commentaires des Mii) | – |
| Communautés Miiverse des jeux (onglet *Communautés*, expérimental) | ✅ attendu | ✅ testé pour MK8, Splatoon, Star Fox Zero, Mario Party 10, Rayman Legends, Resident Evil: Revelations et Super Mario 3D World ; les autres jeux de la liste sont à essayer | non essayé |
| Paramètres de l'identifiant sur la console (pays, région…) | ✅ attendu | ❌ erreur 120-1819 (navigateur intégré) : onglet *Comptes* de l'admin | – |
| SpotPass | Splatoon (rotation, Splatfest) ; autres jeux : contenu à fournir | idem | contenu à fournir |
| Mises à jour des jeux, gardées sur le serveur et servies sans Internet | non essayé | ✅ testé avec Splatoon (deux consoles en même temps) | ❌ |
| eShop | ❌ (non fourni par Pretendo) | ❌ | ❌ |

## Jeux testés

Essais faits sur console avec ce projet (Wii U européennes, la plupart en SSSL). « Non essayé » ne veut pas dire que le jeu ne marche pas : seulement que personne ne l'a encore vérifié ici (sur certains aspects les tests prennent plus de temps que la création de l'infra du serveur lui même, seul les jeux les plus susceptibles d'être joués en LAN ont été testés, mais libre à vous de remonter vos propres constatations ici).

**Jeux avec leur serveur en ligne**

| Jeu | Serveur | Ce qui a été essayé | Résultat |
|---|---|---|---|
| Mario Kart 8 | Newtendo (intégré) | Courses en ligne entre consoles, y compris sans Internet ; tournois (création, recherche, classement) ; communauté Miiverse | ✅ |
| Splatoon | Pretendo | Mode en ligne, salon entre deux consoles, rotation des stages annoncée, place centrale peuplée par les messages Miiverse | ✅ |
| Super Mario 3D World | Pretendo (ajouté en 1.11.0) | Connexion ; fonctions Miiverse débloquées en avançant dans le jeu, texte et dessin publiés | ✅ (les fantômes Mii ne sont plus gérés par le serveur) |
| Pokkén Tournament | Pretendo (ajouté en 1.11.0) | Combat en ligne entre deux consoles, inscription au classement après plusieurs matchs | ✅ (aucune fonction Miiverse vue dans le jeu) |
| Resident Evil: Revelations | Protarium (ajouté en 1.11.0) | Mode réseau, messages des créatures et funèbres, messages des autres comptes affichés | ✅ |
| FAST Racing NEO | Protarium (ajouté en 1.14.0) | Courses en ligne entre deux consoles (version disque), avec et sans les coupes Iridium et Carbon | ✅ (version eShop et classements non essayés) |
| Wii U Chat | Pretendo | Appels vidéo entre deux consoles, raccrocher et annuler des deux côtés | ✅ |
| Minecraft: Wii U Edition | Pretendo, version corrigée par le projet ([Dr-Wily/Minecraft-wiiu-server](https://github.com/Dr-Wily/Minecraft-wiiu-server)) | Monde d'un ami rejoint depuis la liste d'amis (« Jouer avec moi ») ; partie publique de mini-jeu rejointe par un joueur qui n'est pas ami | ✅ (pas de chat vocal) |
| Super Mario Maker, Pikmin 3 | Pretendo | – | non essayé |

**Jeux sans serveur en ligne : publication Miiverse depuis le jeu**

La communauté du jeu se crée dans l'onglet *Communautés* de l'interface web ; sans elle, l'envoi échoue (erreur 115-2004).

| Jeu | Ce qui a été essayé | Résultat |
|---|---|---|
| Star Fox Zero | Menu Miiverse du mode entraînement | ✅ |
| Mario Party 10 | Studio photo : photo et texte | ✅ |
| Rayman Legends | Menu du bouton + | ✅ |
| Nintendo Land | Aucune demande Miiverse du jeu pendant l'essai | ❔ |

**Icônes de la liste d'amis** : vérifiées avec Rayman Legends, Just Dance 2014, Wii Karaoke U, Wooden Sen'SeY, Lovefilm et des jeux Virtual Console. Nintendo ne fournit pas celle de Fast Racing Neo ni celle de la chaîne Homebrew : elles restent des « ? ».

**3DS** : aucun jeu essayé pour l'instant.

## Crédits

- [Pretendo Network](https://github.com/PretendoNetwork) pour tous les serveurs et outils.
- [MatthewL246/pretendo-docker](https://github.com/MatthewL246/pretendo-docker), la base Docker sur laquelle repose ce projet.
- [Newtendo-Network/nex_mario_kart_8](https://github.com/Newtendo-Network/nex_mario_kart_8) pour le serveur Mario Kart 8.
- [Takabrycheri](https://github.com/Takabrycheri) pour le travail d'intégration de MK8 (PR #248 de pretendo-docker).
- [Pigsty](https://github.com/pgsty/minio) pour le fork communautaire de MinIO.

Licence : [AGPL-3.0](LICENSE), comme pretendo-docker et les serveurs Pretendo.
