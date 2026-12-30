# Journal des modifications

## 1.14.0 (30/12/2026)

**FAST Racing NEO**
- Nouveau serveur de jeu ([Protarium-Network/fast-racing-neo-nex](https://github.com/Protarium-Network/fast-racing-neo-nex) @ `ac0a91c8`), ports UDP 6020-6021 : courses en ligne et classements. Correctif : les comptes et la liste d'amis sont ceux de ce serveur. Les classements sont compris dans les sauvegardes. Essayé le 30/12/2026 entre deux Wii U européennes, version disque. Les versions eShop et disque utilisent le même serveur ; leur rencontre n'a pas encore été essayée.

**Installation**
- Le résumé affiché avant l'installation cite tous les jeux en ligne installés, y compris ceux fournis par Pretendo (Splatoon, Minecraft…).
- Installation neuve essayée le 30/12/2026 : FAST Racing NEO, Splatoon, Mario Kart 8, appli Miiverse et envoi d'Inkay. La mise à jour depuis la 1.13.0 n'a pas encore été essayée.

## 1.13.0 (29/12/2026)

**Mise à jour depuis une version précédente**
- `sudo pretendo upgrade`, avec 20 Go libres au moins. Une sauvegarde est faite avant, et la version précédente est remise si l'installation échoue. Installation neuve essayée le 28/12/2026, mise à jour depuis la 1.12.1 essayée le 29/12/2026.
- Wii U avec Aroma : mettez d'abord Aroma à jour, puis envoyez le nouvel Inkay depuis l'onglet **Inkay**.

**Mises à jour des jeux Wii U, servies par ce serveur**
- Une mise à jour demandée par une console est prise chez Nintendo une seule fois, gardée dans `/opt/pretendo/mises-a-jour/`, puis servie d'ici, **même sans Internet**. Plus besoin de remettre le DNS de Nintendo pour les jeux qui refusent de démarrer sans leur mise à jour (Splatoon, Call of Duty: Ghosts…).
- Nouveau service `maj` : il répond à la place de Nintendo quand la console s'identifie. Il n'annonce jamais de mise à jour du système.
- Nouvelle commande `sudo pretendo maj` : mises à jour gardées, téléchargement à l'avance (`maj precharger`), effacement (`maj vider`), reprise de tous les fichiers (`maj retelecharger`). Voir `docs/04-administration.md`.
- Nouvel onglet **Mises à jour des jeux** dans l'interface web : liste des mises à jour gardées (version, taille, état, premier téléchargement, nombre de fois servie, dernière demande), effacement, retéléchargement, téléchargement à l'avance avec le pourcentage (il continue sur le serveur si on quitte la page), jeux qui refusent de démarrer sans leur mise à jour.
- Protection du disque : sous 5 Go libres (`MAJ_MIN_FREE_GB`), plus de nouvelle mise à jour téléchargée.
- Essayé le 28/12/2026 sur deux Wii U européennes en SSSL : Splatoon (en même temps, serveur coupé de Nintendo) et Mario Kart 8 (seconde console servie sans Nintendo), puis Mario Kart 8 avec Aroma et Inkay actif.

**Fonctionnement sans Internet**
- **Défaut corrigé** : sans Internet, le relais `tagaya` (vérification des versions) répondait 502 au lieu de resservir sa dernière réponse, parce que nginx échoue sur le DNS avant de consulter son cache. Constaté pendant une soirée hors ligne le 11/12/2026.
- DNS public de secours : 8.8.8.8 remplace 9.9.9.9, qui refusait de répondre depuis certains réseaux (`UPSTREAM_DNS`, relais nginx).

**Wii U sans proxy**
- Appli Miiverse des consoles avec l'Inkay de ce serveur : `nginx-sssl` présente un certificat signé par le CA d'Inkay aux noms que l'appli est seule à utiliser (`portal.olv`, `mii.olv`, `cdn`). Les autres noms gardent le certificat SSSL, dont les Wii U non modifiées ont besoin. Essayé le 28/12/2026 : l'appli s'ouvre, publie et affiche les images des communautés, sans proxy.
- **Inkay 3.1.0** (code du 26/08/2026) remplace la version de novembre 2024. Il a maintenant deux fichiers, un module et un plugin, et demande un Aroma d'avril 2026 ou plus récent. Essayé le 28/12/2026 sur une Wii U européenne : message de démarrage, appli Miiverse, Splatoon et Mario Kart 8 en ligne (tournoi rejoint par une console sans Aroma).
- Nouvelle commande `sudo pretendo inkay [status|compiler|envoyer IP]`. L'envoi vérifie la version d'Aroma, relit chaque fichier et remet les anciens en cas d'échec. Inkay est recompilé quand son code ou ses réglages changent.
- Nouvel onglet **Inkay** dans l'interface web : nom du réseau et message affichés au démarrage de la Wii U, langue, nom du plugin ; domaine et certificat remplis d'après le serveur et verrouillés ; compilation, zip pour la carte SD, envoi à une ou plusieurs consoles. Les outils de compilation sont gardés (environ 2,6 Go) : recompiler ne demande plus Internet.
- **Défaut corrigé** : l'appli Miiverse affichait « ? » à la place des icônes et des bandeaux des communautés. Ces images sont maintenant fabriquées par le serveur, à partir des icônes des jeux.
- Onglet *Connexions* : les dernières requêtes HTTP viennent des services web, plus seulement du proxy.

**Mot de passe oublié**
- Onglet **Comptes** : bouton **Mot de passe** pour chaque compte. Il propose un mot de passe facile à taper sur la console, ou accepte le vôtre ; l'ancien ne fonctionne plus. Essayé le 29/12/2026 sur une Wii U européenne.

**Splatoon, serveurs sans clés BOSS**
- Rotation des stages livrée renouvelée, du 29/12/2026 au 19/01/2027 : la précédente était terminée depuis le 02/12/2026, et les stages ne changeaient plus. Essayée le 29/12/2026 sur une Wii U européenne : stages annoncés, salon rejoint.
- Une mise à jour de Pretendo LAN publie désormais la rotation livrée si elle est plus récente que celle en service. Une rotation générée avec vos clés n'est jamais remplacée.

**Installation**
- Les avertissements de git en jaune (« dépôt git embarqué ajouté », « You've added another git repository… ») ne s'affichent plus au début de l'installation. Ils étaient sans conséquence.
- **Défaut corrigé** : sur un serveur neuf, la maintenance de nuit était signalée en échec tant qu'aucune sauvegarde manuelle n'existait. La sauvegarde, elle, était complète.

**Documentation**
- Wii U avec Inkay : plus de proxy à régler sur la console, le DNS suffit. Le proxy (port 8080) reste disponible pour observer le trafic (`docs/06-depannage.md`).
- Pages, interface web, commande `pretendo` et installateur passés au vouvoiement.
- README, tableau « Ce qui fonctionne » : colonne 3DS passée en « non essayé » (aucun essai fait sur 3DS avec Pretendo LAN ; les fonctions viennent de Pretendo).

## 1.12.2 (27/11/2026)

**Documentation**
- README, tableau « Ce qui fonctionne » : Super Mario Maker et Pikmin 3, jamais essayés sur console, ne sont plus présentés comme fonctionnels (« non essayé ») ; Minecraft et Wii U Chat restent indiqués comme testés.
- Documentation seulement : rien à mettre à jour sur un serveur (`sudo pretendo upgrade` reste possible, sans effet sur les services).

## 1.12.1 (27/11/2026)

**Splatoon : comptes passés par un autre serveur**
- Nouvelle commande `sudo pretendo rotation republish` : republie la rotation et le Splatfest (mêmes fichiers) sous de nouveaux DataId. Un compte qui a joué sur un autre serveur Pretendo LAN ayant publié plus récemment garde les fichiers de ce serveur (la console prend, pour chaque compte, le plus grand DataId) : pas d'annonce, retour sur la place en entrant dans un salon. `rotation apply` ne suffisait pas : il garde les numéros quand les fichiers n'ont pas changé. Essayé le 27/11/2026 : deux comptes réparés.

**Installation sur une machine neuve (défauts de la 1.12.0)**
- **Défaut corrigé** : sur une machine neuve, l'installation de la 1.12.0 échouait pendant `setup.sh` d'upstream (« env file … juxtaposition.local.env not found »). L'étape qui écrit les adresses Miiverse données aux consoles (« endpoints ») démarrait le conteneur `miiverse-api`, qui a besoin de `environment/juxtaposition.local.env`, créé seulement après `setup.sh`. Une mise à jour n'était pas touchée (le fichier existe déjà). Ces adresses sont maintenant écrites directement dans MongoDB (`config/miiverse-endpoints.sh`), avec les mêmes trois documents qu'upstream.
- **Défaut corrigé** : relancée après un échec pendant `setup.sh`, l'installation prenait l'essai inachevé pour une installation ancienne et sautait la fin de `setup.sh` : le mot de passe de PostgreSQL restait faux (Pokkén, RE Revelations, Super Mario Maker et `miiverse-api` refusés). Un témoin est maintenant posé au début de `setup.sh`.
- Essayé le 27/11/2026 sur une VM Debian 13 vierge (48 Go) : installation complète en 26 minutes, 30 services démarrés, sondes OK.

**Place disque des mises à jour**
- **Défaut corrigé** : une mise à jour construit les nouvelles images à côté des anciennes, avec leur cache. Sur un disque de 28 Go, le disque s'est rempli pendant le passage de la 1.11.0 à la 1.12.0 : MongoDB s'est arrêté 16 fois (« Failed to write … diagnostic data »), puis est reparti sans perte. Le cache de construction pouvait occuper 15 Go quelle que soit la taille du disque, et sa réduction en fin d'installation (`builder prune --reserved-space 8GB`) ne libérait rien avec Docker 29.
- **Place demandée** : 50 Go de disque au moins, **64 conseillés** (README, `docs/01-installation.md`). Mesure du 27/11/2026 sur une machine vierge : l'installation occupe 28 Go (système 1,5 Go, images 11 Go, cache de construction 20 Go) ; une mise à jour demande **20 Go libres** (mesure du 26/11/2026 : reconstruire 15 images sur 20 sans cache prend déjà 13,2 Go de plus).
- `pretendo upgrade` vérifie la place **avant de rien changer** (réglage `BUILD_SPACE_GB` de `versions.env`) : il retire les images inutilisées, puis refuse de commencer s'il manque encore de la place, en indiquant la taille du cache de construction.
- L'installateur retire les images inutilisées avant et après la construction, et avertit s'il reste moins de 20 Go libres.
- **Cache de construction gardé** : il rend les mises à jour rapides. Sa limite est réglée dans `daemon.json` (quart du disque, 15 Go au plus, 20 Go libres ; les réglages précédents 8, 15 et 2 Go sont remplacés, un réglage choisi à la main est gardé), mais Docker 29.10 ne l'applique pas : le cache atteint environ 20 Go. Il n'est jamais vidé d'office ; pour récupérer la place : `sudo docker builder prune -af` (la mise à jour suivante reconstruit tout).
- Essayé sur la VM de test : refus de `pretendo upgrade` sans rien changer (dépôt, sauvegarde) ; réglages du cache pour un disque neuf, pour l'ancien réglage et pour un réglage à la main. Installation complète essayée le 27/11/2026 sur une VM vierge de 48 Go : réussie, 18 Go libres à la fin (l'installateur avertit qu'une mise à jour en demande 20).

**Mise à jour depuis la 1.12.0**
- `sudo pretendo upgrade` vérifie d'abord qu'il reste 20 Go libres. Aucun serveur ne change de version.
- Les réglages du cache de construction des versions précédentes (8, 15 et 2 Go) sont remplacés dans `/etc/docker/daemon.json` : **Docker redémarre**, et tous les services avec lui. Les consoles n'ont rien à faire.

**Essai d'ensemble**
- Installation neuve le 27/11/2026 sur une VM Debian 13 vierge de 48 Go (Docker compris), depuis la 1.12.0 publiée et ces changements : 30 services, sondes OK. Sur console : Splatoon (annonce, salons), Minecraft (partie publique rejointe), Mario Kart 8 (tournoi créé et rejoint), Pokkén, Resident Evil: Revelations (message, partie), comptes créés sur le site et depuis une console.

## 1.12.0 (26/11/2026)

**Serveur de comptes : version récente**
- `account` passe de `19187019` (23/09/2024) à `867d2d4c` (branche `master`, 08/09/2026) : **la version en production chez Pretendo**. Nouveautés de Pretendo :
  - **modification du profil depuis la Wii U** (pays, région, fuseau, langue, sexe), avec une console Aroma + Inkay : en SSSL, le navigateur de la console refuse cette page (erreur 120-1819), comme Miiverse ;
  - **API gRPC v2**, exigée par les versions récentes du serveur d'amis, de Splatoon et du site web ;
  - modification de l'e-mail et du mot de passe.
- **Règle adoptée : versions en production uniquement.** La branche de développement (`dev`) a d'abord été essayée. Son nouveau contrôle du Mii, absent de la production, refusait toute inscription depuis une console (erreur 102-2402). Des correctifs posés sur une branche qui change ne seraient pas durables. Les briques suivent désormais la version en production de Pretendo (`sources/SOURCES.tsv`).
- **Correctifs Pretendo LAN gardés**, car les défauts sont toujours présents chez Pretendo. Ils ont été réécrits pour la nouvelle version :
  - dates mal formatées (8 endroits) ;
  - mails par SMTP (Mailpit) au lieu d'Amazon SES ;
  - pas de vérification MX du domaine de l'e-mail (hors ligne) ;
  - réponse à une inscription vide (sinon la console attend jusqu'à l'expiration) ;
  - 10 essais d'inscription par minute au lieu d'un ;
  - mail de confirmation en échec non bloquant ;
  - images de Mii sans Internet ;
  - changement de pays sur la page de réglages de la Wii U ;
  - textes d'accord modifiables ;
  - jeton de service de 30 jours (24 h chez Pretendo, une heure auparavant).
- **Diagnostic** : la raison d'un refus d'inscription (champ et message renvoyés à la console, jamais les valeurs saisies) est notée dans le journal du serveur de comptes.
- **Correctifs abandonnés**, désormais faits par Pretendo ou remplacés :
  - lien de confirmation de l'e-mail : Pretendo l'envoie maintenant vers le site web, à `/account/verify-email` ;
  - prise en charge de Cemu ;
  - accès « test » forcé pour le serveur d'amis de la 3DS ;
  - texte de licence de pretendo-docker, fusionné dans `textes-inscription` ;
  - remplacement d'Amazon SES de pretendo-docker, réécrit en `courriel-smtp`.
- **Nouveaux réglages**, ajoutés par l'installateur, aussi sur une installation existante :
  - clé `PN_ACT_CONFIG_UIDHMAC_KEY`, générée pour chaque serveur. Elle n'est pas lue par la version en production, mais elle est préparée pour les suivantes ;
  - stockage MinIO (compartiment, région, adressage par chemin) ;
  - **noms servis**. Le serveur de comptes récent répond 404 à un nom qu'il ne connaît pas. Les noms de Nintendo qu'emploient les consoles en SSSL (`account.nintendo.net`, `conntest.nintendowifi.net`…) sont donc déclarés.
- **Sondes** (`pretendo check`, surveillance) : le test de connexion, le compte (HTTP et SSSL) et le proxy d'Inkay exigent maintenant une réponse 2xx. Un 404 passait jusqu'ici pour un succès : c'est ainsi que le défaut des noms servis avait échappé aux sondes.
- Retour arrière : `pretendo rollback account` ne revient pas à l'ancienne version, car ses correctifs ont changé. Il faut réinstaller la version précédente de Pretendo LAN, puis restaurer la sauvegarde `avant-account`.

**Site web : version récente**
- `website` passe de `81bf66ff` (ancien site) à `fba914c0` (branche `master`, 10/11/2026) : **la version en production chez Pretendo**, entièrement réécrite (Nuxt, Node 24). Nouveautés de Pretendo :
  - page de confirmation de l'e-mail, `/account/verify-email`, où mène le lien des mails du serveur de comptes récent ;
  - éditeur de Mii renouvelé, en français selon la langue du navigateur ;
  - routes de modification de l'e-mail et du mot de passe.
- **Réglages** par variables `PN_WEBSITE_*`, écrites par l'installateur dans `compose.override.yml` : adresse du portail (`http://IP:8888`, suivie par `pretendo change-ip`), CDN local sous `/cdn`, Redis, gRPC de l'API du serveur de comptes. Sa clé est copiée depuis `environment/account.local.env` dans `environment/website.local.env`. Stripe, Discord, GitHub et hCaptcha ne sont pas réglés : le site les désactive lui-même.
- **Correctifs de pretendo-docker abandonnés** (7, écrits pour l'ancien site) :
  - désactivation de Stripe, de Discord et de GitHub : faite par le site ;
  - téléchargement des fichiers pour Cemu : inutile ici ;
  - niveau d'accès 4, cosmétique ;
  - bandeau d'avertissement, remplacé par le nôtre.
- **Correctifs Pretendo LAN** :
  - bandeau « serveur local non officiel », en français et en anglais ;
  - limite de débit : juste après un démarrage du site, la première requête limitée (la connexion, par exemple) était refusée par « Too many requests », car Redis n'était pas encore connecté. Une limite en mémoire prend le relais. Le défaut est présent chez Pretendo.
- **Portail** : il transmet l'IP du visiteur, sinon toutes les limites de débit seraient communes à tous les visiteurs. La sonde du portail exige une réponse 2xx.
- Validé dans un navigateur le 22/11/2026 : inscription, connexion, page du compte, éditeur de Mii (aperçu par Mii Studio, avec Internet sur le PC), lien de confirmation d'un mail récent.
- Retour arrière : `pretendo rollback website` ne revient pas à l'ancien site, car ses correctifs et ses réglages ont changé. Il faut réinstaller la version précédente de Pretendo LAN, puis restaurer la sauvegarde `avant-website`.

**Serveur d'amis : version récente**
- `friends` passe de `3377ef25` à `fd976851` (branche `dev`, 05/10/2026). **Exception à la règle des versions en production**, accordée le 22/11/2026 : le serveur de comptes en production ne chiffre plus le jeton de connexion NEX, il le fait vérifier par gRPC (`ExchangeNEXTokenForUserData`). La branche `master` de friends (27/01/2026) déchiffrait encore ce jeton elle-même et refusait toute console (« Invalid padding size »). Seule la branche `dev` emploie la vérification par gRPC.
- Nouveautés de Pretendo : vérification des jetons auprès du serveur de comptes, mot de passe Kerberos tiré au hasard à chaque démarrage, nouvel algorithme du pidHMAC des 3DS, données d'amis et de Mii par gRPC, demandes d'amis corrigées, bibliothèques NEX récentes (nex-go 2.3.1).
- **Réglages renommés** `PN_FRIENDS_CONFIG_*` par Pretendo. L'installateur les recopie depuis les noms qu'écrit pretendo-docker, aussi sur une installation existante. L'adresse du serveur suit `pretendo change-ip`. Nouvelle clé pidHMAC : la même que la clé uidhmac du serveur de comptes.
- **Correctifs Pretendo LAN gardés**, réécrits pour la nouvelle version, car les défauts sont toujours présents chez Pretendo :
  - attente de PostgreSQL au démarrage ;
  - course au démarrage entre les serveurs d'authentification et sécurisé ;
  - trois corrections de nex-go (minuteur à la reconnexion, délai de renvoi nul sur un réseau local, fin de session lors d'un changement d'utilisateur) ;
  - présence enregistrée en ligne dès la connexion ;
  - présence des joueurs pour l'interface d'administration.
- **Nouveau correctif** : la clé de déchiffrement des Mii des 3DS, une clé de Nintendo, est facultative. Sans elle, le serveur s'arrêtait au démarrage, alors que son message annonce seulement que les Mii des 3DS ne pourront pas être déchiffrés. Pretendo LAN ne la fournit pas.
- **Correctif abandonné** : le débogueur Delve de pretendo-docker. Le serveur était déjà lancé sans lui depuis la 1.2.1, et le programme est maintenant compilé avec les optimisations.
- Les serveurs de jeux en service ne vérifient pas le jeton NEX (bibliothèques plus anciennes) : ils fonctionnent avec le nouveau serveur de comptes. À revoir lors de leur mise à jour.
- Validé sur console le 22/11/2026 : demande d'ami entre deux comptes, statut en ligne et changement d'utilisateur, statut « en jeu », présence dans l'onglet *Comptes*. Le Mii d'un nouvel ami s'affiche maintenant tout de suite, au lieu d'un point d'interrogation.
- Retour arrière : comme pour le serveur de comptes, réinstaller la version précédente de Pretendo LAN, puis restaurer la sauvegarde `avant-friends`.

**Serveur de jeu Splatoon : version récente**
- `splatoon` passe de `8e52c671` (10/11/2024) à `6e39e723` (branche `master`, 14/10/2026) : **la version en production chez Pretendo**. Essayée le 20/11/2026, elle refusait toute connexion faute de l'API gRPC v2 dans l'ancien serveur de comptes (`GetNEXPassword`) ; le serveur de comptes en production l'a.
- Nouveautés de Pretendo : comptes vérifiés par gRPC v2, mot de passe Kerberos tiré au hasard, bibliothèques NEX récentes (nex-go 2.3.2), allègement de la base du matchmaking, correctif de mot de passe. La recherche de la partie d'un ami (`GetPlayingSession`) n'est plus remplacée par un bouchon qui répondait « aucune partie ».
- **Réglages** : gRPC du serveur d'amis (`PN_SPLATOON_FRIENDS_GRPC_*`), ajoutés par l'installateur, aussi sur une installation existante.
- **Nouveau correctif Pretendo LAN** : les trois corrections de nex-go du serveur d'amis (minuteur à la reconnexion, délai de renvoi nul sur un réseau local, fin de session signalée lors d'une reconnexion depuis la même adresse). Ce serveur n'en avait aucune.
- **Correctif abandonné** : le débogueur Delve de pretendo-docker (trop ancien pour Go 1.25, et le serveur est lancé sans lui).

**Miiverse : nouveau dépôt juxtaposition**
- **Défaut corrigé** : depuis le serveur de comptes en production, le serveur Miiverse refusait tous les jetons de service des consoles (« wrong final block length ») : plus de messages Miiverse, place de Splatoon vide. Le serveur de comptes signe maintenant ses jetons au lieu de les chiffrer, et l'ancien Miiverse ne savait que les déchiffrer.
- `miiverse-api` (`28ef8081`) et `juxtaposition-ui` (`6009dfde`) sont **abandonnés par Pretendo depuis avril 2025**. Ils sont remplacés par le dépôt **`PretendoNetwork/juxtaposition`**, branche `master` (`7f1ba67d`, 26/10/2026), la version en production. Un même dépôt construit les deux services (`miiverse-api.Dockerfile`, `juxtaposition-ui.Dockerfile`) ; `pretendo update miiverse-api` reconstruit les deux.
- Choisi plutôt qu'un fork de l'ancien code : il fonctionne hors ligne avec les services déjà présents (MongoDB, PostgreSQL, Redis, MinIO, gRPC des serveurs de comptes et d'amis), il est maintenu par Pretendo, et il ne demande que deux petits correctifs.
- **Données** : les profils, réglages, abonnements et notifications passent dans une base PostgreSQL `miiverse` ; messages et communautés restent dans MongoDB. Les migrations de la base sont appliquées à chaque démarrage de l'API. La reprise des profils de l'ancien Miiverse se fait une fois, par les scripts de Pretendo (`sudo pretendo miiverse-pg`, lancé par l'installateur ; Internet requis pour npm). Ces scripts datent d'avant trois colonnes obligatoires (`notify_*`) : une valeur par défaut leur est donnée le temps de la reprise.
- **Réglages** `PN_MIIVERSE_API_*` et `PN_JUXTAPOSITION_UI_*`, écrits par l'installateur. Les secrets (`environment/juxtaposition.local.env`) sont recopiés des réglages de l'ancien Miiverse et du serveur de comptes ; une clé gRPC entre l'API et l'interface est tirée au hasard.
- **Correctifs Pretendo LAN gardés**, réécrits, car les défauts sont toujours présents chez Pretendo :
  - profil Miiverse créé automatiquement à la première requête d'un jeu. Sinon, il ne l'est qu'à l'ouverture de l'application Miiverse, impossible en SSSL ;
  - sujets : plantage sans communauté, et recherche sans fin avec peu de communautés.
- **Correctifs abandonnés** : numéro de communauté tiré au hasard (fait par Pretendo), et les deux correctifs de pretendo-docker pour l'ancienne interface.

**Resident Evil: Revelations : jeton NEX vérifié par gRPC**
- **Défaut corrigé** : depuis le serveur de comptes en production, le mode réseau de Resident Evil: Revelations échouait (erreur 106-0807, « Invalid padding size » dans le journal du serveur). Le module de Protarium déchiffre le jeton NEX en AES ; le serveur de comptes ne le chiffre plus.
- Nouveau correctif `games/resident-evil-revelations/patches/jeton-grpc.patch` : le jeton est vérifié par l'API gRPC v2 du serveur de comptes (`ExchangeNEXTokenForUserData`), comme le font les serveurs récents de Pretendo. Le déchiffrement AES reste utilisé avec un serveur de comptes ancien. Bibliothèques ajoutées : `PretendoNetwork/grpc/go` (API v2), `google.golang.org/grpc` 1.78.
- Les autres serveurs de jeux ne vérifient pas le jeton (bibliothèques NEX plus anciennes), ou le font déjà par gRPC (serveur d'amis, Splatoon).

**Serveur Minecraft : version récente, parties publiques**
- **Désormais construit depuis notre fork [Dr-Wily/Minecraft-wiiu-server](https://github.com/Dr-Wily/Minecraft-wiiu-server)** (`e647782`, AGPL v3 comme l'original) : les corrections sont dans le code, plus dans `patches/minecraft-wiiu/`. Validé sur console le 24/11/2026 : monde rejoint par un ami, mini-jeu public rejoint par un compte non ami.
- **Défaut corrigé dans le fork** : pour rendre une partie publique, Minecraft demande de modifier l'attribut numéroté à partir de 1 ; la bibliothèque de Pretendo le compte à partir de 0 et écrivait la case suivante. Les mini-jeux publics restaient « entre amis » et introuvables. Le fork accepte aussi les parties publiques par défaut, et journalise les recherches et créations de parties.
- **Défaut corrigé** : une partie créée sur une console n'était jamais trouvée par les autres (« aucune partie joignable ») : le serveur `minecraft-wiiu` (`8a30e472`) remplaçait la recherche de partie (`BrowseMatchmakeSession`) par une réponse toujours vide.
- `minecraft-wiiu` passe à `f2e35ee3` (branche `main`, 01/09/2026, la version de Pretendo) : jetons vérifiés par gRPC, matchmaking dans PostgreSQL (base `minecraft_wiiu`, créée par `pretendo`), contrôle des amis et des amis d'amis, bibliothèques NEX récentes.
- **Réglage** `PN_MINECRAFT_ALLOW_PUBLIC_MATCHMAKING=1` : chez Pretendo, les parties publiques sont refusées par prudence envers les inconnus (la recherche reste vide) ; sur un réseau local, les joueurs se connaissent. Aussi : gRPC du serveur d'amis, adresse de la base (`minecraft-wiiu.local.env`).
- Correctif Pretendo LAN : les trois corrections de nex-go. Correctif Delve de pretendo-docker abandonné.

**Miiverse : place Wara Wara du menu Wii U**
- **Défaut corrigé** : la place restait vide. Le serveur exigeait 10 communautés ayant reçu des messages récents, jamais atteint sur un serveur local : il répondait 404 (« Not enough communities exist for topics request »). La liste est maintenant complétée par les autres communautés Wii U ; 404 seulement s'il n'en existe aucune. Le classement était aussi coupé avant d'être trié (communautés gardées au hasard).
- **Dates des réponses Miiverse** (expiration de la place, date des messages) mal formées chez Pretendo : « HH:MM:SS » de moment (mois, fractions de seconde), par exemple « 20:11:88 ». Corrigé (`patches/juxtaposition/format-expiration.patch`).
- **Communautés** : Zelda Breath of the Wild, Call of Duty: Ghosts, Just Dance 2014 et Monster Hunter 3 Ultimate ajoutées ; Minecraft, Nintendo Land, Wind Waker HD, Rayman Legends et Mario Party 10 créées d'office (`miiverse/communautes.txt`).
- **Icônes des communautés** (nouvelle commande `pretendo icones`) : sans icône, la place affichait des points d'interrogation. Les icônes viennent des jeux eux-mêmes : chaque titre installé sur une Wii U, jeu ou mise à jour d'un jeu sur disque, garde la sienne en clair (`meta/iconTex.tga`), sans clé. `pretendo icones ftp IP` les lit par FTPiiU (lecture seule), `import` ajoute des fichiers, `apply` les pose sur les communautés au format de Miiverse (TGA 128×128 32 bits compressé zlib, en base64). Gardées dans `config/icones-titres/` (sauvegardes) et reposées à chaque démarrage sur les communautés qui n'en ont pas. La lecture par FTP prend aussi les sauvegardes, le **cache d'icônes du menu Wii U** (`BaristaIconDataBase.dat` : titres effacés, jeux sur disque, logiciels de l'eShop) et, en dernier recours, les icônes de la place reçue par la console ; une source secondaire ne remplace jamais l'icône d'un titre installé. Sur la console témoin : 90 icônes, les 15 communautés ont la leur (Star Fox Zero et Call of Duty: Ghosts venaient du cache du menu).

**Retour arrière d'une brique (`pretendo rollback`)**
- **Défaut corrigé** : `rollback` réappliquait les correctifs du moment à l'ancienne version. Après un `pretendo upgrade` qui les avait changés, ils ne s'appliquaient plus et le retour échouait ; il était pourtant enregistré comme fait, et la version précédente oubliée.
- `update` garde maintenant une copie des correctifs qui vont avec la version qu'il remplace (`.rollback/<brique>.correctifs/`), et `rollback` réapplique ceux-là.
- Si le retour échoue, rien n'est enregistré : la brique est reconstruite dans la version en service, et la version précédente reste proposée.
- Essayé sur la VM de test avec Minecraft et un correctif d'essai : retour réussi avec la copie alors que le correctif du dépôt ne s'appliquait plus ; échec volontaire sans rien enregistrer, service resté en marche dans sa version.

**Documentation**
- Place Wara Wara : choix des communautés affichées, icônes (`pretendo icones`), dépannage (04, 06).
- Miiverse : nouveau dépôt juxtaposition et ses bases (07) ; communautés créées au démarrage ou par l'onglet *Communautés*, plus par le script d'upstream (02).
- Minecraft : jeux testés (README), mondes et parties publiques (06), dépôt du projet (05, 07).
- Mises à jour : retour arrière, Miiverse et Minecraft (05) ; défauts d'upstream corrigés et Delve (07).

**Restauration**
- `pretendo restore` sans `--with-config` garde la configuration de ce serveur. Restaurer les données d'un autre serveur cassait trois choses, constaté le 20/11/2026 :
  - le mot de passe PostgreSQL était remplacé par celui de l'autre serveur : les serveurs d'amis et de jeux étaient refusés ;
  - les entrées des serveurs dans la base de comptes gardaient l'IP de l'autre serveur ;
  - elles gardaient aussi ses clés AES : Miiverse répondait « bad decrypt » et le serveur d'amis ne fonctionnait plus.

  Les entrées des serveurs et le mot de passe de ce serveur sont désormais remis après la restauration.
- Rétention : les 3 dernières sauvegardes `…-avant-restauration` sont gardées à part. Avant, une série de mises à jour (10 sauvegardes manuelles) pouvait effacer les données d'avant une restauration.

**Splatoon : images du Splatfest**
- **Défaut corrigé** : la tâche SpotPass `optdat2` ne livrait que `Festival.byaml`. Splatoon y attend aussi les deux images du Splatfest, `HapTexture.bfres` (t-shirts des équipes) et `PanelTexture.bfres` (panneau d'annonce). Sans elles, aucune erreur n'apparaît, mais la console n'annonce pas les stages, ne montre pas les joueurs Miiverse sur la place, et le lobby renvoie sur la place.
- **Pourquoi le défaut est resté caché** : les consoles avaient reçu ces images lors d'un essai du 11/11/2026, et une console garde ce qu'elle a reçu par SpotPass. Le défaut n'est apparu qu'avec des profils neufs ou après l'effacement des données de Splatoon.
- **D'où viennent les images** : ce sont des fichiers de Nintendo, hors du dépôt. Ils sont gardés sur le serveur, dans `config/splatoon/festival/` (compris dans les sauvegardes). Trois sources :
  - à l'installation, l'historique public du serveur SpotPass de Pretendo (`PretendoNetwork/BOSS` @ `8d2bed98`, fichiers chiffrés vérifiés par MD5, servis même sans les clés BOSS) ;
  - à défaut, l'onglet *Splatoon* (nouvelle carte *Images du Splatfest*) : import d'un fichier en clair ou chiffré ;
  - ou import depuis une Wii U qui les a déjà reçues, par FTPiiU, avec les clés BOSS.
- **Fabriquer nos propres images**, sans fichier de Nintendo (nouveau module `tools/splatfest_images.py`, carte *Fabriquer nos propres images du Splatfest*) :
  - à partir des couleurs et des noms des deux équipes et d'un titre, ou d'images fournies en PNG ou JPEG aux tailles exactes (panneau 960×540, t-shirts 512×512) ;
  - conversion au format de la Wii U : BFRES, BC1 sRGB, 10 niveaux, tuilage GX2. Le générateur réécrit octet pour octet les fichiers acceptés par la console ;
  - les clés BOSS Wii U sont nécessaires pour les chiffrer, ainsi que `python3-pil` et `fonts-dejavu-core` (ajoutés à `install-all.sh`, facultatifs pour `install-server-only.sh`). Sans eux, la fabrication est bloquée et l'interface dit ce qui manque ;
  - aperçus des images en service dans l'onglet.
- **Images livrées par défaut** (`splatoon/HapTexture.bfres`, `PanelTexture.bfres` et leurs `.boss`) :
  - fabriquées par Pretendo LAN, sans contenu de Nintendo, déjà chiffrées ;
  - mises en service quand l'historique de Pretendo n'est pas disponible : Splatoon fonctionne alors sans Internet ni clés BOSS ;
  - bouton *Revenir aux images livrées avec Pretendo LAN* ;
  - validées sur console le 21/11/2026 avec un profil neuf : annonce, place, salon.
- Une réinstallation ou une mise à jour garde les images en service (`images fetch` ne les remplace qu'avec `--force`).
- **Commandes** : `pretendo rotation images [status|fetch|default|import|ftp|make]`.
- **Contrôle** : l'onglet, `pretendo rotation status`, `pretendo rotation apply` et `pretendo doctor` signalent les images manquantes.
- Validé sur console le 21/11/2026 (Wii U européenne, profil neuf) : images de l'historique de Pretendo, puis images fabriquées. Dans les deux cas : annonce, place peuplée, salon rejoint, aucun blocage. Import par FTP depuis une Wii U essayé.
- Documentation : `docs/04-administration.md` (*Images du Splatfest*), `docs/06-depannage.md`, `splatoon/README.md`.

**Mise à jour depuis la 1.11.0**
- `sudo pretendo upgrade`, avec Internet : la reprise des profils Miiverse dans PostgreSQL utilise les scripts de Pretendo, dont les dépendances viennent de npm. La sauvegarde faite avant la mise à jour permet de revenir en arrière.
- Six serveurs changent de version (comptes, site, amis, Splatoon, Miiverse, Minecraft). Ensuite, éteignez complètement chaque console puis rallumez-la, pour qu'elle reprenne de nouveaux jetons.

**Essai d'ensemble**
- Installé le 24/11/2026 sur le serveur réel par l'installateur complet, en mise à jour : code 0 du premier coup, toutes les sondes OK, données gardées (classements de Pokkén, messages Miiverse).
- Validé ensuite sur console, Wii U européennes en SSSL : site web (inscription, connexion, Mii), liste d'amis et présence, Mario Kart 8 et ses tournois, Splatoon (salon, place centrale), Wii U Chat, Resident Evil: Revelations (mode réseau, messages funèbres), classement de Pokkén Tournament, Minecraft (monde d'un ami, partie publique de mini-jeu), place Wara Wara (icônes, dessins, commentaires).
- Pas encore essayés avec cette version : `pretendo upgrade` depuis la 1.11.0 publiée et l'installation sur une machine vierge (prévus juste après la publication), la 3DS, le site web sans Internet.

## 1.11.0 (16/11/2026)

**Serveurs de jeux ajoutés**
- **Super Mario 3D World** ([PretendoNetwork/super-mario-3d-world-secure](https://github.com/PretendoNetwork/super-mario-3d-world-secure) @ `135b0084`), ports UDP 6014-6015 : connexion au mode en ligne seulement (la version actuelle ne gère plus les fantômes Mii). Sans lui, le jeu grise ses fonctions Miiverse. Validé sur console le 15/11/2026 : connexion, fonctions Miiverse débloquées en avançant dans le jeu, texte et dessin publiés.
- **Pokkén Tournament** ([PretendoNetwork/pokken-tournament](https://github.com/PretendoNetwork/pokken-tournament) @ `a07a965d`), ports UDP 6018-6019 : matchmaking, classements, stockage en ligne (bucket MinIO `pokken-tournament`). Correctifs : MinIO du LAN en HTTP ; **classements** : le serveur d'origine ne les gardait pas (scores oubliés, classement toujours vide, données du joueur refusées, d'où l'erreur à l'inscription au classement). Ils sont désormais enregistrés dans PostgreSQL (`ranking.patch` : meilleur score par joueur et catégorie, tri et rangs, filtre de groupe, données du joueur jointes). Validé sur console le 15/11/2026 : combat en ligne entre deux consoles, inscription au classement après plusieurs matchs (scores enregistrés et classés). Aucune fonction Miiverse vue dans le jeu.
- **Resident Evil: Revelations** ([Protarium-Network/resident-evil-revelations-nex](https://github.com/Protarium-Network/resident-evil-revelations-nex) @ `40ab1b25`), ports UDP 6016-6017 : connexion et matchmaking du mode Raid. Correctif : mots de passe NEX et jetons du serveur de comptes Pretendo, au lieu de son mode local ou de son secret propre. Depuis sa mise à jour, le jeu demande aussi un jeton du service RESIDENT EVIL.NET pour le mode réseau et Miiverse (sinon erreur 102-2482) : le module déclare ce service au serveur de comptes (nouvelle option `GAME_SERVICE_CLIENT_ID` des modules). Le jeu cherche aussi à joindre `rerevfr.capcom.co.jp`, serveur de Capcom qui ne répond plus (essai du 15/11/2026, depuis Internet) ; il fonctionne sans réponse. Validé sur console le 15/11/2026 : mode réseau, messages des créatures et funèbres, messages des autres comptes affichés sur l'écran du jeu.
- Leur code est copié dans `sources/` (licence AGPL-3.0), figé sur un commit (`sources/EXTRAS.tsv`) : nouvelle option `GAME_SOURCE` des modules `games/`, qui prend le code du dépôt au lieu de le télécharger ; correctifs du module dans `games/<jeu>/patches/`. Chaque module crée la communauté Miiverse de son jeu.

**Icônes des jeux dans la liste d'amis**
- Pour un jeu qui n'est pas installé sur la console, la liste d'amis affichait souvent un « ? » à la place de son icône. La console la télécharge sur `idbe-wup.cdn.nintendo.net` (Wii U) ou `idbe-ctr.cdn.nintendo.net` (3DS), dont le certificat est signé par « Nintendo Class 2 CA - G3 », un autre CA que celui du SSSL : la Wii U refusait le certificat SSSL (alerte « unknown ca »).
- L'installateur récupère ce CA dans la chaîne de `wup-o2fgs.cdn.nintendo.net` (retenu seulement avec la bonne empreinte SHA-256), lui applique la même modification SSSL et `nginx-sssl` le présente aux seules connexions qui demandent ces noms (SNI). Il est facultatif : sans Internet à l'installation, un avertissement est affiché et le reste fonctionne.
- Les icônes sont gardées **pour toujours** dans `/opt/pretendo/icones/` : une icône présente est servie sans interroger Nintendo ; sinon elle est demandée à Nintendo une seule fois, puis enregistrée (seulement les réponses complètes : une erreur n'enregistre ni n'écrase rien). Hors ligne, et après la fermeture du serveur de Nintendo, les icônes déjà vues restent affichées. Elles font partie des sauvegardes (`pretendo backup`) et restent sur le serveur (contenu Nintendo, pas dans le dépôt).
- Les icônes que Nintendo ne fournit pas sont notées dans `/opt/pretendo/icones/manquantes.log` (date, Wii U ou 3DS, adresse demandée, code, console), pour un futur onglet de l'interface web. La console demande d'abord `<jeu>-<version>.idbe` puis `<jeu>.idbe` : un jeu n'est sans icône que si les deux échouent.
- `nginx-sssl` utilise désormais `config/nginx-sssl-lan.conf` (celle d'upstream, plus le nom demandé noté dans le journal, `sni=…`) et les blocs de `config/nginx-sssl.d/`.
- Validé sur console le 16/11/2026, deux Wii U européennes en SSSL : icônes de Rayman Legends, Just Dance 2014, Wii Karaoke U, Wooden Sen'SeY, Lovefilm et de jeux Virtual Console, affichées chez l'ami qui n'a pas le jeu. Nintendo n'a pas toutes les icônes : il répond 403 pour Fast Racing Neo et pour la chaîne Homebrew, qui gardent leur « ? ». 3DS non essayée (elle n'utilise pas le SSSL).

**Communautés Miiverse**
- Nouvelle catégorie « serveur annexe » : jeux dont la publication Miiverse demande d'abord un autre serveur (Super Mario 3D World, Pokkén Tournament, Resident Evil: Revelations depuis sa mise à jour). Onglet *Communautés* : serveur requis et présence sur ce serveur. Dernier champ de `miiverse/communautes.txt`. Avec leur serveur, Super Mario 3D World et Resident Evil: Revelations passent à « validé » ; Pokkén Tournament reste « serveur annexe » (publication Miiverse pas encore essayée).
- Le nom d'un service peut contenir des espaces (« RESIDENT EVIL.NET ») : l'onglet l'affichait coupé au premier mot.

**Documentation**
- README : nouvelle section *Jeux testés* (jeux essayés sur console, ce qui a été essayé, résultat).
- Installation : `sudo git clone` (sans `sudo`, un utilisateur ordinaire ne peut pas écrire dans `/opt`).

**Installation**
- Le certificat « Nintendo CA - G3 » du SSSL n'était plus trouvé sur une machine neuve : `account.nintendo.net` a cessé de l'envoyer dans sa chaîne (constaté le 16/11/2026), et l'installation s'arrêtait (« CA Nintendo G3 introuvable »). Les versions déjà publiées ont le même défaut. L'installateur essaie désormais plusieurs serveurs de Nintendo (`mii-secure.account`, `discovery.olv`, `nppl.app`, `ecs.c.shop`) et ne retient le certificat qu'avec la bonne empreinte.
- Sur une machine neuve, la construction des images échouait (« failed to get build context nex-protocols-common-go ») : la bibliothèque de Wii U Chat n'était copiée qu'après la construction. Défaut présent depuis la 1.8.0, masqué sur les machines déjà installées. Elle est maintenant copiée avant.
- Au premier démarrage, Pokkén Tournament et Resident Evil: Revelations s'arrêtaient et redémarraient en boucle (7 fois, environ 15 s) tant que leur base PostgreSQL n'existait pas, et `pretendo doctor` les signalait. Les bases des jeux sont désormais créées avant leur démarrage (nouvelle commande `pretendo game-databases`, aussi appelée par `register-games`).

**Essai d'ensemble**
- Installateur complet relancé le 16/11/2026 sur la VM de test (mise à jour d'une 1.10.0) : code 0, tous les services en marche ; ensuite, sur console, Resident Evil: Revelations, Pokkén Tournament et les icônes fonctionnent.
- Première installation sur une machine Debian 13 neuve le 16/11/2026, selon la documentation (`install-all.sh --yes`) : elle a révélé les trois défauts d'installation corrigés ci-dessus. Ensuite : code 0, `pretendo doctor` sans plantage et toutes les sondes OK, certificats SSSL et des icônes créés, icône servie. Après un redémarrage de la machine, tout repart. Pas d'essai sur console avec cette machine.

## 1.10.0 (13/11/2026)

**Communautés Miiverse (expérimental)**
- Nouvel onglet *Communautés* de l'interface web : créer la communauté Miiverse d'un jeu, à partir d'une liste préremplie des jeux en ligne populaires (Wii U : Mario Kart 8, Splatoon, Super Smash Bros. for Wii U, Super Mario Maker, Super Mario 3D World, New Super Mario Bros. U, Pikmin 3, Xenoblade Chronicles X, Minecraft: Wii U Edition, Nintendo Land, Hyrule Warriors, Pokkén Tournament, The Wind Waker HD, Rayman Legends, Mario Party 10, Star Fox Zero, Resident Evil: Revelations ; 3DS : Mario Kart 7, Super Smash Bros. for Nintendo 3DS, Animal Crossing: New Leaf, Pokémon X et Y, Rubis Oméga et Saphir Alpha, Soleil et Lune, Ultra-Soleil et Ultra-Lune, Monster Hunter 4 Ultimate, Kid Icarus: Uprising), ou en saisissant les Title ID d'un autre jeu. Nom et description personnalisables, ajout de Title ID, suppression d'une communauté vide. Les sous-communautés créées par les jeux (tournois de MK8) sont affichées en lecture seule.
- Liste des jeux dans `miiverse/communautes.txt` (numéro fixe, console, Title ID par région, état). Title ID relevés dans les listes publiques de WiiUBrew et de 3dsdb. La communauté Splatoon de la 1.9.2 en fait partie (créée à chaque démarrage, comme celle de MK8).
- Validé sur console le 13/11/2026 sur la VM de test, Wii U européenne en SSSL : **Star Fox Zero** (menu Miiverse du mode entraînement), **Mario Party 10** (Studio photo : photo et texte), **Rayman Legends** (menu du bouton +) et **Resident Evil: Revelations** (texte et dessin). Avant la création de la communauté, l'envoi échoue (erreur 115-2004, refus du serveur) ; après, le même envoi passe et le message apparaît dans l'onglet.
- Super Mario 3D World lit sa communauté mais garde ses fonctions Miiverse grisées : il demande aussi un serveur de jeu, absent (erreur 1021), cause probable non confirmée. Nintendo Land n'a pas accédé à Miiverse pendant l'essai.
- **Fonction expérimentale, à tester plus largement avec les jeux** : communautés validées sur console pour Mario Kart 8, Splatoon, Star Fox Zero, Mario Party 10, Rayman Legends et Resident Evil: Revelations ; les autres jeux et le Miiverse de la 3DS restent à essayer.

**Surveillance**
- PostgreSQL journalisait « FATAL: role "root" does not exist » chaque minute : la surveillance testait la base sans préciser d'utilisateur. Elle se présente désormais avec celui de la base. Message sans conséquence, mais qui ressemblait à un plantage dans les logs.

**Documentation**
- Dépannage : erreur 115-2004 en publiant depuis un jeu (communauté manquante) ; fonctions Miiverse grisées (Super Mario 3D World) ; la publication depuis les jeux fonctionne en SSSL.

**Comptes**
- Onglet *Comptes*, **Détails** : changement du niveau d'accès d'un compte (0 joueur, 3 développeur), avec ses effets décrits (badge officiel sur Miiverse, administration web de Juxtaposition, serveurs test et dev). Changement vérifié dans la base ; effets du niveau 3 non essayés sur console.

## 1.9.2 (12/11/2026)

**Splatoon : place centrale**
- La place centrale restait vide : elle montre les Inklings des joueurs qui ont posté un message Miiverse depuis Splatoon, que le jeu demande au serveur Miiverse dans la communauté de son titre (`/v1/communities/0/posts`, clé `Warawara_03`). Aucune communauté Splatoon n'existait : le serveur répondait 404. Elle est désormais créée à chaque démarrage si elle manque (`pretendo register-games`), pour les versions européenne, américaine et japonaise, avec un numéro qui ne peut pas tomber sur ceux des tournois de Mario Kart 8.
- Validé sur consoles le 12/11/2026 sur la VM de test, deux Wii U européennes en SSSL : un message posté depuis la place de chaque console, et chaque joueur apparaît sur la place de l'autre au lancement suivant du jeu. La publication depuis le jeu fonctionne en SSSL.

**Documentation**
- Dépannage : deux amis qui ne se voient pas en ligne avec deux serveurs sur le réseau (une console passée de l'un à l'autre sans être éteinte reste sur le premier serveur d'amis) ; place centrale de Splatoon vide.

## 1.9.1 (12/11/2026)

**Installation**
- Une nouvelle exécution de l'installation affichait « le correctif nex-go-minuteurs.patch ne s'applique plus sur repos/friends », sans effet réel : le correctif suivant du serveur d'amis (`reconnexion-meme-adresse.patch`, 1.8.2) retouche une ligne ajoutée par celui-ci, qui ne se reconnaissait donc plus comme appliqué. L'installation cherche désormais la partie de la série de correctifs déjà appliquée en la retirant en entier, du dernier au premier, sur une copie du code, puis applique la suite.
- Vérifié le 12/11/2026 sur la VM de test : les quatre séries de correctifs reconnues comme appliquées (comptes 7, amis 6, Miiverse 3, Wii U Chat 2) ; sur un code neuf du serveur d'amis, rien, les 3 premiers puis les 6 correctifs reconnus, même résultat qu'à l'installation ; installation relancée sans l'avertissement.

## 1.9.0 (12/11/2026)

**Splatoon : mode en ligne et rotation des stages** (`docs/04-administration.md`)
- Splatoon refusait le mode en ligne (erreur 104-0265) : il télécharge d'abord par SpotPass la rotation des stages (`VSSetting.byaml`, tâche `schdat2`) et le fichier Splatfest (`Festival.byaml`, tâche `optdat2`), et le serveur BOSS n'avait rien à servir. Ces deux fichiers sont désormais fabriqués par Pretendo LAN, sans contenu de Nintendo, et servis par BOSS depuis `config/boss-cdn` (monté dans son conteneur).
- Rotation fabriquée par [splatoon-Rotationator-python](https://github.com/Dr-Wily/splatoon-Rotationator-python) (`sources/splatoon-rotation`, `sources/EXTRAS.tsv`), portage en Python de Rotationator, avec les mêmes règles de tirage. Créneaux de 2 h par défaut (1 ou 4 h au choix), 256 créneaux au plus.
- **Avec les clés BOSS Wii U** : rotation neuve, générée et chiffrée sur le serveur, prolongée chaque nuit à 5 h sans changer les créneaux déjà annoncés. **Sans clés** : rotation livrée, déjà chiffrée (`splatoon/`), figée à la fin de son planning. Fichier Splatfest livré dans les deux cas : un Splatfest terminé en 2016, rien n'est annoncé ni joué.
- Onglet *Splatoon* de l'interface web : rotation en service, 12 prochains créneaux, **nouvelle rotation dès maintenant** (durée des créneaux, stages et mode du premier créneau), régions servies. Commande `pretendo rotation`. Rotation et fichiers servis inclus dans la sauvegarde.
- Régions : Europe, États-Unis et Japon servies, avec les mêmes fichiers. Seule l'Europe a été essayée sur console.
- Mise au point sur la VM de test, 11 et 12/11/2026, avec des Wii U européennes : rotation de 2 h annoncée par le jeu et changement de créneau à l'heure prévue, salon rejoint entre deux consoles, fichier Splatfest accepté sans les deux images de la tâche d'origine. Un premier fichier Splatfest, raccourci, a été refusé (retour au hall) et une sauvegarde a ensuite été effacée par le jeu : le fichier livré garde la structure d'un fichier de 2016, et ses octets sont figés par un test.
- Validé sur consoles le 12/11/2026 sur la VM de test, version installée, deux Wii U européennes : rotation générée sur le serveur annoncée par le jeu, salon commun ; nouvelle rotation publiée depuis l'onglet *Splatoon*, prise en compte au relancement du jeu. Vérifié dans les journaux : chaque console télécharge la rotation et le fichier Splatfest, puis la nouvelle rotation sous un numéro plus grand.
- Une console qui n'a pas relancé le jeu garde l'ancienne rotation, et peut rejoindre un salon avec une console qui a la nouvelle.

## 1.8.2 (11/11/2026)

**Liste d'amis**
- Après un changement d'utilisateur sur une Wii U, l'ancien compte pouvait rester affiché « en ligne » pour ses amis jusqu'au redémarrage du serveur d'amis. La console se reconnecte souvent depuis la même adresse sans fermer sa session, et nex-go réutilisait alors la connexion sans signaler la fin de l'ancienne. Elle est désormais signalée comme une déconnexion (`patches/friends/reconnexion-meme-adresse.patch`).
- Effet visible : une console qui se reconnecte avec le même compte sans s'être déconnectée est brièvement annoncée hors ligne, puis en ligne.
- Validé sur consoles le 11/11/2026 sur la VM de test : cinq changements d'utilisateur, dont quatre sans déconnexion de la console, liste d'amis correcte sur les deux consoles à chaque fois. Capture réseau à l'appui : avant le correctif, ces mêmes cas laissaient l'ancien compte en ligne.

## 1.8.1 (11/11/2026)

**Documentation**
- Installation (`docs/01-installation.md`) et README : le serveur Mario Kart 8 et deux de ses bibliothèques sont téléchargés depuis leurs copies sur le GitHub du projet ; la bibliothèque de Wii U Chat est dans le dépôt ; sur un réseau isolé, installation avec Internet et IP fixe dans Debian, puis DHCP fourni par le serveur.
- README et connexion des Wii U (`docs/02-wiiu.md`) : le test NAT est servi en local avec une seconde IP ; ils disaient encore qu'il passait toujours par les serveurs publics de Pretendo.
- Aucun changement de code : un serveur en 1.8.0 n'a rien à réinstaller.

## 1.8.0 (10/11/2026)

**DHCP des consoles** (`docs/09-dhcp.md`)
- Sur un réseau sans autre DHCP, le serveur distribue les adresses et son DNS : rien à régler sur les consoles. dnsmasq en conteneur (`dhcp`, profil compose, réseau de la machine, DNS désactivé), désactivé par défaut.
- Onglet *DHCP* de l'interface web : sous-réseau, masque, plage (150 adresses par défaut, en évitant l'IP du serveur et celle du test NAT), passerelle, durée du bail, activation. L'activation est refusée si un autre DHCP répond sur le réseau.
- Réservation permanente par adresse MAC à la première connexion (toutes les machines, ou Wii U et 3DS seulement : préfixes MAC de Nintendo du registre IEEE), modifiable et supprimable dans l'onglet. Commande `pretendo dhcp`. Réglages, réservations et baux sauvegardés.
- Testé le 06/11/2026 sur la VM de test, dans un réseau virtuel isolé (3 machines fictives) : baux, réservation automatique, mode Nintendo, même IP après effacement des baux, modification et suppression d'une réservation, détection d'un autre DHCP, activation et arrêt par `pretendo dhcp`, API de l'onglet. Validé sur consoles le 06/11/2026 sur le serveur, réseau isolé sans Internet, avec plusieurs consoles : distribution des adresses, réservations, onglet de l'interface web.

**Wii U Chat** (`patches/wiiu-chat-secure/appels.patch`)
- La console qui raccrochait ou annulait un appel se figeait : la réponse du serveur à la fermeture de l'appel avait le numéro de protocole et celui de méthode inversés, et la console l'attendait sans fin. Le serveur n'expulse plus non plus l'appelant à la fin d'un appel.
- Après le premier appel, l'appelé n'était souvent plus prévenu : le serveur garde les anciennes connexions de chaque console et en choisissait une au hasard. Il utilise désormais la dernière.
- Un seul appel en cours par console dans la base, effacé à la fin de l'appel. Chaque appel est noté dans le journal (appelé prévenu directement ou par le serveur d'amis, fermeture).
- Validé sur consoles le 08/11/2026 sur la VM de test avec deux Wii U et quatre comptes : appel vers une console au menu HOME ou dans Wii U Chat, appel accepté puis raccroché d'un côté ou de l'autre, appel annulé, Wii U Chat fermé et rouvert, changements de compte. Aucun gel. Journal vérifié : 19 appels, aucune erreur.

**Démarrage**
- Au démarrage de la machine, certains serveurs (amis, Splatoon, Pikmin 3) démarraient avant leur base de données et restaient à moitié lancés. Le serveur d'amis attend désormais PostgreSQL. Après un démarrage de la machine, `pretendo start` relance les serveurs dans l'ordre une fois les bases et le serveur de comptes prêts. Les serveurs coupés de leur base sont repérés et relancés, au démarrage et par la surveillance (commande `pretendo db-race-fix`).
- Vérifié le 07/11/2026 par de vrais redémarrages de la VM de test et du serveur : tous les services propres, toutes les sondes OK, prêt en une minute environ.
- La vérification de la connexion à Internet ne donne plus de faux échec quand le DNS de la machine est le serveur lui-même.

**Code externe**
- La construction de Wii U Chat téléchargeait sur GitHub sa bibliothèque nex-protocols-common-go, par une étiquette qui peut être déplacée ou supprimée. Elle est désormais dans le dépôt (`sources/nex-protocols-common-go`, version 1.0.22, `sources/EXTRAS.tsv`).
- Le serveur Mario Kart 8 et ses sous-modules nex_protocols_common_py et grpc_py sont téléchargés depuis leurs copies sur le GitHub du projet (`Dr-Wily/…`), toujours à la même version : ils restent disponibles si les dépôts d'origine disparaissent. Celui de nex_protocols_common_py a déjà changé de nom. grpc-protobufs, sous-module de grpc_py marqué « Deprecated » par Pretendo, n'est plus téléchargé : il ne sert qu'à refabriquer le code Python déjà enregistré dans grpc_py (option `GAME_SKIP_SUBMODULES`).
- Vérifié le 08/11/2026 sur la VM de test : Wii U Chat construit depuis la copie du dépôt donne exactement le même programme qu'avant (empreinte identique). Module MK8 téléchargé de zéro avec les dépôts d'origine (Newtendo, EpicUsername12, Pretendo Network) rendus injoignables : téléchargement complet depuis les copies du projet. Sans les copies, le même essai échoue. Installation relancée sans erreur, toutes les sondes OK.
- Vérifié le 10/11/2026 sur la VM de test : sans grpc-protobufs (ni le dépôt d'origine ni sa copie joignables), le module MK8 se télécharge, se construit et démarre ; depuis son conteneur, appels réels au serveur de comptes (mot de passe NEX) et au serveur d'amis (liste d'amis) réussis.
- Paquets Python du serveur Mario Kart 8 : seuls 8 sur 28 étaient figés, leurs dépendances prenaient la dernière version publiée au moment de la construction. Les 28 sont désormais figés avec l'empreinte de chacun de leurs fichiers (`games/mario-kart-8/requirements.txt`) : pip refuse tout autre fichier. Les paquets livrés en sources sont construits avec les outils de l'image de base, figée.
- Vérifié le 10/11/2026 sur la VM de test : construction de MK8 sans cache (90 s), paquets de l'image identiques à la liste figée, serveur démarré, appels réels aux serveurs de comptes et d'amis réussis, toutes les sondes OK. Reste téléchargé sans version figée : `build-essential` (dépôts Debian), nécessaire pour compiler netifaces.

**Divers**
- `pretendo rollback` n'affiche plus de sortie git inutile.

**Non testé** : installation sur une Debian neuve sans Docker, 3DS, Wii U avec Inkay sur le DHCP du serveur.

## 1.7.0 (06/11/2026)

**Testé sur la VM de test les 05 et 06/11/2026** : passage d'une 1.6.0 à la 1.7.0, installation neuve par `install-all.sh` sur une machine vidée (Docker déjà installé), relance sans reconstruction, restauration d'une sauvegarde avec sa configuration (moi) ; 2 Wii U en SSSL (utilisateur) : connexions, inscription en 4 langues, tournois de Mario Kart 8 créés, rejoints et joués par 3 comptes sans le message « nombre de courses terminé ». Non testé : Debian sans Docker préinstallé, questions de l'installateur (lancé avec `--yes`), `pretendo update` d'une brique copiée dans `sources/`, redémarrage de la machine, installation depuis un clone GitHub, 3DS, Wii U avec Inkay. Pas encore déployée sur le serveur de référence.

**Code des serveurs dans le dépôt**
- Le code de pretendo-docker et de ses 16 sous-modules est copié dans `sources/` (44 Mo), avec ses versions dans `sources/SOURCES.tsv`. L'installation ne clone plus rien depuis GitHub, sauf le serveur Mario Kart 8, faute de licence. Une installation ne dépend plus de la disponibilité de ces dépôts : pretendo-docker est archivé depuis mai 2025.
- `tools/sources.sh` met ce code à jour depuis les dépôts d'origine (vérifier, mettre à jour une brique, contrôler que les correctifs s'appliquent). `pretendo update` continue de télécharger une brique chez son auteur ; la version choisie est alors gardée par l'installation.
- Une installation existante passe au code de `sources/` : les briques dont le code diffère sont remplacées, puis les correctifs réappliqués et les images reconstruites.
- Contenu SpotPass de Nintendo du serveur BOSS (`cdn/content`, `cdn/tasksheet`) retiré : il n'était pas copié dans l'image du serveur.
- L'image du proxy mitmproxy reste celle construite par l'auteur de pretendo-docker, mais figée par son empreinte (`IMG_MITMPROXY`) au lieu de l'étiquette `:local`. Son code est dans `sources/`, mais elle ne se reconstruit plus : sa base est une Debian 11, dont les dépôts sont archivés.

**Images de base figées**
- Les images de base des `Dockerfile` (`node:20-alpine`, `golang:1.22-alpine3.20`, `alpine:3.20`, `ubuntu:24.04`, `mitmproxy/mitmproxy:10.4.2`, `devkitppc:20240505`, `python:3.11.18-slim`) sont figées par leur empreinte (`BASE_IMAGES` dans `versions.env`) : une même étiquette désigne une autre image au fil des mois.

**Tournois de Mario Kart 8 : « nombre de courses terminé » dans un tournoi neuf**
- Miiverse numérotait les communautés en les comptant, et Mario Kart 8 calcule le code d'un tournoi d'après ce numéro. Chaque serveur, ou une base remise à zéro, redonnait donc les mêmes codes. Une console garde l'avancement d'un tournoi sous son code : un compte qui avait joué un tournoi de même code, même sur un autre serveur, ne pouvait pas entrer dans le nouveau. Constaté le 05/11/2026 : tournoi de la VM de test au code d'un tournoi du serveur de référence.
- Le numéro est maintenant tiré au hasard parmi 400 000, et vérifié libre (`patches/miiverse-api/numero-de-communaute.patch`). Les tournois déjà créés gardent leur code : en cas de doute, les recréer.
- Dépannage : un tournoi vu « fermé » alors que l'horloge de la console est dans sa plage. La plage s'affiche dans le fuseau du compte, l'horloge reste celle de la console (`docs/06-depannage.md`).

**Cache de construction**
- Docker ne gardait qu'environ 10 % du disque en cache de construction (2,8 Go sur 28 Go), moins qu'une construction complète : chaque relance de l'installation reconstruisait toutes les images en retéléchargeant leurs dépendances (13 minutes, Internet requis). De plus, l'installation elle-même vidait ce cache à 3 Go en fin de parcours : elle en garde désormais 8, de quoi tout reconstruire sans rien retélécharger (une construction complète en occupe environ 6). Le cache garde désormais au moins 8 Go et au plus 15 Go, en laissant 2 Go libres (`builder.gc` dans `/etc/docker/daemon.json`, Docker 28 ou plus ; un réglage existant est gardé, et l'ancien fichier est remis si Docker refuse le nouveau).

**Deux installateurs**
- `install-all.sh` : installe les prérequis (Docker et ses plugins, Python 3, git, outils réseau), puis le serveur. Pour une machine neuve.
- `install-server-only.sh` : installe et active le serveur seul. Il vérifie les prérequis et s'arrête avec la liste de ce qui manque. Il remplace `install.sh`.
- Les prérequis et leurs versions sont décrits dans `docs/01-installation.md`.

## 1.6.0 (05/11/2026)

**Testé sur la VM de test le 05/11/2026, 2 Wii U en SSSL (utilisateur)** : titres, textes et boutons personnalisés, 3 et 4 langues dont le russe et le japonais, aucune console figée. Non testé : 3DS. Déployée sur le serveur de référence le 05/11/2026.

**Version validée**
- Contrôle sur le serveur de référence le 05/11/2026 (utilisateur) : connexion des comptes `test04` et `test05`, créés sur la VM de test puis migrés.

**Textes de l'inscription sur la console**
- Les deux pages affichées à la création d'un compte (accord de services, puis confidentialité) se modifient dans l'onglet *Comptes* de l'interface web : titres, textes et boutons, pour chacune des trois langues proposées.
- Le serveur de comptes relit le fichier `config/accords/accords-inscription.json` à chaque demande : pas de redémarrage. Sans fichier, ce sont les textes d'origine (`patches/account/textes-inscription.patch`).
- Langues : de 1 à **4**, au choix parmi English, Español, Français, Deutsch, Italiano, Nederlands, Português, Русский et 日本語. La Wii U affiche le choix dans une fenêtre de 4 boutons ; avec 5 langues, elle se fige avant de l'afficher, sans message. Testé sur Wii U le 05/11/2026 : 5 langues figent, 4 langues (dont Русский) et 3 langues (dont Русский et 日本語) s'affichent ; la taille de la réponse n'est pas en cause (3 langues passent avec 4 223 octets). Le serveur de comptes n'envoie jamais plus de 4 langues.
- Le dossier `config/accords/` fait partie de la sauvegarde.
- Testé sur une Wii U le 05/11/2026 (utilisateur) : titres, textes et boutons personnalisés affichés correctement, avec les trois langues d'origine.

## 1.5.0 (04/11/2026)

**Testé sur la VM de test les 03 et 04/11/2026, 2 Wii U en SSSL (utilisateur)** : activation d'un compte, lien du mail, présence et nom du jeu, changement de pays par l'admin. Non testé : 3DS, Wii U avec Inkay, effet d'un changement de pays sur la console. Déployée sur le serveur de référence le 04/11/2026.

**Version validée**
- Contrôle sur le serveur de référence le 05/11/2026 (utilisateur) : tournoi créé, joué sur 2 Wii U, points enregistrés et fin automatique, consoles remises à l'heure.

**Activation des comptes depuis l'interface web**
- Onglet *Comptes* : Mii, e-mail, état d'activation, détails du compte (date de naissance, pays, langue, fuseau horaire, consoles liées, niveaux d'accès), sans mot de passe ni jetons.
- Bouton **Activer** : valide l'e-mail par la route du lien de confirmation, ce qui envoie aussi le mail « Email address confirmed ».
- **Présence** : en ligne ou non, console (Wii U ou 3DS), jeu en cours, dernière connexion. Le serveur d'amis publie la liste des joueurs connectés sur `127.0.0.1:8095` (`patches/friends/presence-pour-admin.patch`), en lecture seule.
- **Pays, région et fuseau horaire** modifiables depuis les détails du compte, avec les listes du serveur de comptes.

**Changement de pays sur la Wii U**
- La page *Paramètres de l'identifiant* de la Wii U cherchait la région et le fuseau dans l'ancien pays : la région restait celle de l'ancien pays, et un fuseau du nouveau pays faisait échouer l'enregistrement. Ils sont maintenant cherchés dans le pays choisi ; après un changement de pays, la région devient « non précisée », à choisir en rouvrant la page (`patches/account/changement-de-pays-wiiu.patch`).
- Limite : en SSSL, cette page ne s'ouvre pas (erreur 120-1819). Elle s'affiche dans le navigateur intégré, qui refuse le certificat du serveur, comme pour Miiverse. Constaté sur 2 Wii U le 04/11 ; la correction sert donc aux Wii U avec Inkay, non testées. En SSSL, utilisez l'onglet *Comptes* de l'admin.

**Construction du serveur d'amis**
- `nex-go-minuteurs.patch` échouait (`cp: can't stat ''`) quand le cache des modules Go de Docker avait été vidé : le module est maintenant retéléchargé dans la même étape.

**Lien du mail de confirmation**
- Il pointait vers `https://api.pretendo.cc`, qu'un PC du réseau ne sait pas joindre. Il passe maintenant par le portail web, `http://IP-du-serveur:8888/v1/email/verify?…` (`patches/account/lien-confirmation-email.patch`, `config/nginx-portal.conf`).
- Le lien de réinitialisation du mot de passe passe aussi par le portail : le serveur de comptes reçoit `PN_ACT_CONFIG_WEBSITE_BASE=http://IP-du-serveur:8888`, qui suit `pretendo change-ip`.
- Dans l'onglet *Mails*, les liens s'ouvrent dans un nouvel onglet.

**Dates des comptes**
- Le serveur de comptes enregistrait les minutes à la place du mois et les centièmes à la place des secondes (par exemple `18:11:92`). Format corrigé pour la création, la validation de l'e-mail et la mise à jour (`patches/account/format-des-dates.patch`). Les dates déjà enregistrées ne sont pas corrigées.

## 1.4.0 (02/11/2026)

**Version validée**
- Contrôle sur le serveur de référence le 03/11/2026 (utilisateur) : création et modification de 2 tournois sur 2 Wii U, puis, après relance du jeu, les deux tournois sous « Populaires » avec leur drapeau d'activité.

**Tournois de Mario Kart 8**
- Création, modification, recherche, jonction et classement des tournois. Trois causes successives empêchaient la création :
  - le jeton Miiverse de la console n'était valable qu'une heure, et la console ne le renouvelle pas. Miiverse le refusait ensuite : erreur 115-5016. Il est maintenant valable 30 jours (`patches/account/duree-jeton-service.patch`) ;
  - un compte n'avait de profil Miiverse qu'après avoir ouvert l'application Miiverse, ce qu'une console en SSSL ne peut pas faire : erreur 115-5018. Le profil est maintenant créé à la première requête (`patches/miiverse-api/profil-automatique.patch`) ;
  - chaque tournoi est rattaché à une communauté Miiverse de Mario Kart 8, qui n'existait pas. `install.sh` la crée (`GAME_COMMUNITY_ID` dans `games/mario-kart-8/game.conf`).
- Les tournois publics apparaissent sans code sous « Populaires » et « Tournois ouverts ». Le jeu charge la liste à son lancement : revenir au menu du mode en ligne ne la rafraîchit pas.
- Limite connue : chaque serveur numérote ses tournois à partir de 20000. Une console qui a joué sur deux serveurs Pretendo LAN garde des tournois de l'autre serveur, sous les mêmes numéros. Pendant les tests, une console a montré une fois un tournoi actif sans son drapeau d'activité, peut-être pour cette raison.
- **Après la mise à jour, éteignez complètement chaque console, puis rallumez-la**, pour qu'elle obtienne un jeton de 30 jours.
- Contrepartie : un jeton intercepté reste utilisable 30 jours au lieu d'une heure. Le risque paraît acceptable sur un réseau local.

**Testé les 01 et 02/11/2026 sur la VM de test, 2 Wii U en SSSL câblées, 5 comptes**
- Validé sur consoles : création sur 4 comptes, jonction depuis l'autre console, modification, affichage sous « Populaires » et « Tournois ouverts », y compris hors plage horaire, et points de 3 courses affichés au classement sur les deux consoles.
- Jeton : tournoi créé 1 h 31 après l'obtention du jeton, sur une console.
- Non testé : Wii U avec Inkay, tournois en équipes, plus de 2 joueurs.

## 1.3.3 (01/11/2026)

**Version validée**
- Contrôle sur le serveur de référence le 01/11/2026 : 5 jonctions entre 2 Wii U dans les deux sens, sans erreur (utilisateur), aucun échec ni port bas dans les journaux.

**Erreur 118-0513 en rejoignant un salon (MK8) : test NAT local**
- Cause établie par reproduction : une console qui annonce un port faux, avec un filtrage NAT de type 2, ne peut pas être rejointe. Avec un port annoncé faux : 0 jonction sur 3. Avec le vrai port : 1 sur 1 en type 2, 34 sur 34 en type 1. Via le test NAT public de Pretendo, les 3 échecs sur 17 jonctions correspondaient exactement aux ports bas annoncés. L'origine de ces ports bas n'est pas établie.
- Le test NAT peut maintenant tourner sur le serveur (service `nncs`), ce qui le rend indépendant d'Internet. Il demande une **seconde IP libre** sur le réseau local : `--nat-ip` à l'installation ou `sudo pretendo nat-ip <IP>`. Sans seconde IP, le test public reste utilisé.
- Nouvelle sonde « Test NAT local », surveillance du service et de la seconde adresse, section dans `pretendo doctor`.

**Amis vus hors ligne ou en retard (Wii U)**
- `nex-go` : une reconnexion depuis la même adresse relançait un minuteur sans arrêter le précédent, qui coupait ensuite la nouvelle session.
- `nex-go` : sur un réseau local, les pings reviennent en moins de 8 ms et le délai de renvoi tombait à 0. Les 20 renvois partaient d'un coup et la connexion était déclarée morte. Délai minimal de 100 ms.
- Serveur d'amis : la présence enregistrée à la connexion restait « hors ligne », et un ami arrivé ensuite voyait ce joueur hors ligne jusqu'à sa prochaine mise à jour.

**Surveillance**
- Elle relançait le DNS interne toutes les 3 minutes et demie quand seul le résolveur extérieur manquait, ce qu'une relance ne répare pas. Elle ne le relance plus que s'il ne répond plus du tout.

**`change-ip`**
- Rappelle d'éteindre complètement les consoles : elles gardent le serveur d'amis tant qu'elles n'ont pas de nouveau jeton.

**Testé du 31/10 au 01/11/2026, sur la VM de test, Mario Kart 8 sur 2 Wii U en SSSL câblées**
- 128 jonctions avec le test NAT local, toutes avec un résultat positif du côté des consoles, dont 75 sans Internet. Aucun port bas.
- Le test utilisateur a relevé des incidents dans la première série sans Internet (voir ci-dessous).
- Non testé : 3DS, autres jeux que Mario Kart 8. Les autres serveurs Go, dont Splatoon, n'ont pas reçu les corrections de `nex-go`.

**Limite connue : erreur 101-0502 isolée, cause inconnue**
- 3 épisodes le 01/11 sur la VM de test (00:14, 15:57, 16:10). Le serveur d'amis n'a pas planté. Le redémarrage de la console a permis de reprendre, sans empêcher un retour de l'erreur à 16:10.
- Non reproduite ensuite en 90 jonctions, dont une reprise des conditions de la première série sans Internet (37 jonctions, 12 reconnexions).

## 1.3.2 (31/10/2026)

**Version validée**
- Documentation du test NAT rectifiée : son effet sans Internet n'a pas été mesuré avec cette version.

**Limite connue : les tournois de Mario Kart 8 ne fonctionnent pas (erreurs 115-5016 et 115-5018)**
- Pour créer un tournoi, la console crée d'abord une communauté Miiverse (`POST /v1/communities`), que le serveur refuse (400).
- Un premier essai (profil Miiverse automatique, communauté parente) n'a rien changé : erreur 115-5016 inchangée. Cause non établie : une console a passé l'authentification Miiverse, tandis que la création de communauté de l'autre a échoué sans qu'un profil soit créé pour son compte. Une simulation avec un jeton généré sur le serveur réussissait (200).
- Cet essai n'est pas dans cette version. Il est conservé dans la branche git `tournois-essai`.

## 1.3.1 (31/10/2026)

**Erreur 118-0203 à la sélection du personnage (régression de la 1.3.0)**
- Cause : Docker relance les conteneurs conservés avant que le DHCP ait fourni un DNS. Les conteneurs DNS restaient alors sans résolution extérieure : le test NAT des consoles (`nncs1.app.nintendowifi.net`) échouait, et la connexion entre joueurs avec lui. Le serveur de comptes perdait aussi Mii Studio.
- Résolveurs fixes pour ces conteneurs (`UPSTREAM_DNS`).
- Nouvelles sondes : DNS du test NAT et DNS interne, relancés par la surveillance automatique si nécessaire.

**Installation**
- Une panne pendant la génération du certificat SSSL le désactivait sans erreur, bien que l'installation l'ait demandé. Désormais : 3 tentatives, puis arrêt avec un message clair (`--no-sssl` pour s'en passer).

**À vérifier**
- Le test NAT passe par les serveurs publics de Pretendo (`Corefile` d'upstream, inchangé). L'effet sur les parties entre consoles quand aucune n'a accès à Internet n'a pas été mesuré avec cette version.

**Testé le 31/10/2026**
- Machine vierge avec Docker Hub bloqué : arrêt clair. Après levée de la panne, la même commande termine l'installation, SSSL actif, 10 sondes sur 10, y compris après un redémarrage.
- Redémarrage du serveur de référence où Docker a réellement démarré 6 s avant le DHCP : test NAT et 10 sondes sur 10.

## 1.3.0 (30/10/2026)

**Le serveur ne redémarrait plus (101-0502, portail inaccessible)**
- Cause : à l'arrêt de la machine, `pretendo stop` supprimait tous les conteneurs (`docker compose down`). Au démarrage, `pull_policy: build` imposait de reconstruire MK8 et nginx-sssl, donc d'interroger Docker Hub, alors que le réseau n'était pas encore prêt. Échec, et aucun service ne démarrait. Sans Internet, le serveur n'aurait jamais pu redémarrer.
- `pretendo start` n'utilise plus que les images présentes (`--no-build --pull never`) et attend l'IP du serveur (2 minutes au plus).
- `pretendo stop` arrête les conteneurs sans les supprimer : les logs survivent à un redémarrage.
- `pull_policy: build` retiré, et `pretendo.service` retente en cas d'échec.
- Fausse alerte d'IP corrigée au démarrage (l'IP d'un pont Docker était prise pour celle de la machine).

**Inscription depuis la console**
- Correctif `patches/account/lan-registration.patch` :
  - plus de vérification MX du mail : sans Internet, toutes les adresses étaient refusées ;
  - jusqu'à 10 essais par minute au lieu d'un seul (réponse 429 dès le deuxième essai) ;
  - les requêtes mal formées reçoivent une réponse, au lieu de laisser la console attendre ;
  - un mail de confirmation en échec ne bloque plus la fin de l'inscription.

**Installation neuve**
- Toute installation neuve échouait : les correctifs d'upstream installent `delve@latest`, qui exige désormais Go 1.25, alors que les images utilisent Go 1.22. Version figée (`DELVE_VERSION`).
- Une relance après un échec sautait l'initialisation des bases : `setup.sh` est relancé tant qu'il n'a pas abouti.
- La construction est tentée jusqu'à 3 fois : une installation sur quatre a échoué sans cause établie (journal perdu), puis a réussi avec le même code.
- `systemd-resolved` ne bloque plus l'installation : son écoute sur le port 53 est désactivée automatiquement.
- Images encore en `latest` figées (Mailpit, Adminer, redis-commander, Python de MK8).
- L'installation se termine par une vérification réelle, et échoue si le serveur ne répond pas.
- Le cache de construction est réduit en fin d'installation.

**Surveillance automatique (`pretendo-watchdog.timer`)**
- Chaque minute : relance ce qui est arrêté et, après 3 échecs de suite, un service qui tourne sans plus répondre.
- `pretendo stop` la met en pause, ainsi que les installations et les mises à jour.
- Politique `restart: always` sur tous les serveurs de jeux.

**Mises à jour**
- `pretendo update` vérifie aussi les sondes, et revient à la version précédente en cas d'échec.
- `pretendo upgrade` réinstalle la version précédente si l'installation échoue.

**Miiverse**
- Correctif `patches/miiverse-api/topics-sans-communautes.patch` : le serveur Miiverse plantait à chaque consultation de `/v1/topics` tant que la base comptait moins de 10 communautés actives.

**Diagnostic**
- `pretendo check` : sondes réelles (DNS des consoles, compte avec lecture en base, SSSL, proxy, portail, Miiverse, Juxtaposition).
- `pretendo doctor` les inclut, liste les services qui ont redémarré seuls et répond tout de suite quand rien ne tourne.

**Testé le 30/10/2026 sur deux machines**
- Debian 13 vierges (une avec `systemd-resolved`) : `git clone` puis `./install.sh --yes`, sans autre manipulation, en 15 minutes.
- Reprise d'une installation après échec.
- 3 redémarrages réels, et démarrage de la machine sans aucun accès Internet.
- Docker redémarré, arrêté, et paquet réinstallé ; MongoDB tué ; services arrêtés ou figés : tout revient seul.
- `pretendo upgrade`, y compris avec une version volontairement cassée ; `pretendo backup` et `restore`.
- Mise à jour de 12 briques : 4 acceptées, 8 refusées et restaurées automatiquement (voir `docs/05-maintenance.md`).
- Inscription depuis une vraie Wii U sur le serveur de référence.
- Non couvert par ces machines de test : connexion d'une console, parties en ligne, et une version mise à jour d'une brique sur une console.

## 1.2.1 (29/10/2026)

**Erreur 101-0502 sur tous les jeux en ligne : serveur d'amis planté**
- Cause : course au démarrage dans le serveur d'amis d'upstream. L'authentification lisait `globals.SecureEndpoint` avant que le serveur sécurisé, lancé en parallèle, ne l'ait créé, et le serveur plantait **un démarrage sur deux**.
- Pourquoi c'était invisible : les serveurs Go étaient lancés sous le débogueur Delve, qui met un programme planté **en pause**. Le conteneur restait « running », Docker ne relançait rien, et tous les jeux échouaient avant même de demander leur jeton.
- Correctif `patches/friends/fix-auth-startup-race.patch` : 0 plantage sur 8 redémarrages, contre 4 sur 8 avant.
- Les 7 serveurs Go d'upstream sont désormais lancés sans Delve (`command: ["./server"]`) : un plantage arrête le processus, et Docker le relance aussitôt.
- `pretendo doctor` signale un service planté resté en pause.

**Relais tagaya**
- La vérification des versions par les jeux (`tagaya.wup.shop.nintendo.net`) est relayée vers Nintendo, toujours en ligne, avec un cache persistant resservi hors ligne. Avant, le DNS d'upstream l'envoyait en local, où elle répondait 404.

## 1.2.0 (29/10/2026)

**SSSL : traduction des noms Nintendo**
- Les Wii U en SSSL gardent les noms `*.nintendo.net` et `*.nintendowifi.net`, que nginx ne connaissait pas : tout répondait 404, sauf le compte et le test de connexion (liste des règles, point d'entrée Miiverse…).
- Correctif : `config/nginx-nintendo-hosts.conf` traduit ces noms en `*.pretendo.cc` dans le nginx principal, comme le fait Inkay.
- nginx-sssl garde la configuration d'upstream : il est compilé sans PCRE et ne peut pas faire cette traduction lui-même.
- Note : l'erreur 101-0502 avait d'abord été attribuée à ce point par erreur. Sa vraie cause est corrigée en 1.2.1.

## 1.1.0 (29/10/2026)

**Portail web sur `http://IP:8888`**
- Inscription d'un PNID, compte et éditeur de Mii depuis n'importe quel navigateur du réseau, sans régler DNS, proxy ni certificat sur le PC.
- Réécriture du domaine des cookies (la connexion tient) et images de Mii servies par le CDN local (`/cdn/`).

**Images des Mii**
- Correctif du serveur de comptes (`patches/account/mii-offline-fallback.patch`) : si Mii Studio (Nintendo) est injoignable, une silhouette générique est utilisée au lieu de faire échouer la création du PNID ou le changement de Mii. Délai de 5 s, puis 60 s sans nouvel essai.
- Nouvelle commande `pretendo mii-refresh` pour régénérer les vraies images quand Internet revient.

**Correctifs Pretendo LAN**
- Dossier `patches/<sous-module>/` : appliqué par `install.sh` et réappliqué par `pretendo update`.

**Testé sur la Debian de référence**
- Inscription par le portail avec Mii Studio coupé, connexion, affichage du Mii, puis `mii-refresh`.

## 1.0.0 (29/10/2026)

Première version publique, validée sur Debian 13 avec une vraie Wii U : création de PNID et connexion en ligne à Mario Kart 8.

**Base**
- pretendo-docker (MatthewL246) figé au commit `aff4419`.

**Mario Kart 8**
- Serveur Python Newtendo `b5f9f94`, avec ses dépendances Python figées.
- Intégré sous forme de module (`games/mario-kart-8`).

**Stabilité**
- Images figées (`versions.env`).
- MinIO remplacé par `pgsty/minio`, car `minio/minio` a été retiré.
- Sous-réseau du réseau Docker « default » fixé.
- Rotation des logs, plafond mémoire et redémarrage nocturne de mitmproxy, veille désactivée.

**Fonctionnement hors ligne**
- DNS des consoles (`coredns-public`).
- Liens des mails ouverts via le serveur local.

**Consoles**
- SSSL automatique pour les Wii U non modifiées.
- Inkay recompilé automatiquement quand le certificat change.

**Administration**
- Interface web (port 8090) : services, connexions des consoles, logs, comptes, amis, mails, certificats, clés SpotPass.
- Commande `pretendo` : diagnostic, sauvegarde nocturne, restauration et migration, mises à jour brique par brique avec retour arrière, `change-ip`, import des clés BOSS.
