# 6. Dépannage

**Toujours commencer par :**

```bash
sudo pretendo doctor
```

puis regarder les logs du service concerné : onglet *Logs* de l'admin, ou `sudo pretendo logs <service>`.

## Le serveur

| Symptôme | Cause / solution |
|---|---|
| Plus aucune console ne se connecte après une coupure ou un redémarrage | L'IP du serveur a changé : `doctor` l'indique. Lancez `sudo pretendo change-ip <IP>` et **créez une réservation DHCP** dans la box |
| Un conteneur redémarre en boucle | `sudo pretendo logs <service>`. Pour MK8, « Variable d'environnement manquante : X » signale un problème dans `games/mario-kart-8/runtime.env`. Relancez `sudo ./install-server-only.sh --yes` |
| `Pool overlaps with other one on this address space` | Un autre réseau Docker occupe 172.20.x.x. Relancez `install-server-only.sh`, qui propose de supprimer un réseau inutilisé, ou supprimez-le avec `docker network rm` |
| `pull access denied for minio/minio` | Image retirée de Docker Hub. Pretendo LAN utilise `pgsty/minio` (`versions.env`) : vérifiez que vous n'avez pas lancé `./update.sh` d'upstream |
| `install-server-only.sh` : port 53 déjà utilisé | Un autre DNS tourne sur la machine (dnsmasq, Pi-hole, systemd-resolved) : désactivez-le, ou dédiez une autre machine à Pretendo LAN |
| MongoDB « non primaire » | `sudo pretendo restart mongodb`. Si le problème persiste juste après une installation : `cd /opt/pretendo && sudo ./scripts/internal/firstrun-mongodb-container.sh` |
| Disque plein | `docker system df` puis `docker builder prune` (cache de construction). Les logs sont déjà limités |
| Interface web inaccessible | `systemctl status pretendo-admin` ; pare-feu éventuel sur le port 8090 |

## Les consoles

| Symptôme | Cause / solution |
|---|---|
| Le test de connexion de la Wii U échoue | DNS mal saisi ; serveur injoignable (`ping` depuis un PC) ; SSSL : firmware antérieur à 5.5.5 |
| Contrat « officiel » au lieu de « Welcome to your self-hosted… » | La console parle encore aux serveurs officiels : DNS automatique ou mal saisi, Inkay d'origine |
| Erreurs HTTPS ou SSL sur une Wii U Inkay | Certificat mitmproxy différent de celui compilé dans Inkay : `sudo pretendo cert status`, puis `cert restore` ou `pretendo inkay` et recopie d'Inkay |
| Erreurs HTTPS aléatoires | **Date et heure de la console** fausses (pile de l'horloge) |
| MK8 : erreur à la connexion en ligne | Onglet *Connexions* : la console apparaît-elle sur « Mario Kart 8 » ? Sinon, `sudo pretendo register-games` puis `sudo pretendo logs mario-kart-8` |
| MK8 : seul dans le salon | Normal : une course demande au moins 2 joueurs |
| Erreur 118-0203 à la sélection du personnage (MK8) | Connexion entre joueurs impossible, souvent parce que le test NAT de la console a échoué. `sudo pretendo check` : regardez la ligne « DNS du test NAT », puis relancez le jeu pour que la console refasse son test |
| Erreur 118-0513 en rejoignant un salon (MK8) | Une console a annoncé un port faux au test NAT public. Activez le test NAT local : `sudo pretendo nat-ip <IP libre>`, puis relancez le jeu sur les consoles |
| Erreur 118-0201 juste après le choix du véhicule (MK8) | Le test NAT n'a pas abouti : `sudo pretendo doctor`, parties *Sondes* et *Test NAT*. Avec le test local, la seconde IP doit être disponible et réservée à cet usage |
| MK8 : le salon est parfois détruit quand l'autre joueur le quitte | Décision de la console hôte, le serveur n'y est pour rien. Observé quand la console a déjà signalé que le salon avance (compte à rebours probable). Recréez le salon |
| MK8 : « L'opération a échoué » en rejoignant un joueur qui n'est pas votre ami | Le salon visible n'existe plus. Réessayez une fois l'état du joueur rafraîchi, ce qui peut prendre une minute |
| MK8 : retour au menu en restant inactif dans un salon | Normal : délai d'inactivité du jeu |
| Amis vus hors ligne juste après un changement de DNS ou d'IP | La console garde son serveur d'amis tant qu'elle n'a pas de nouveau jeton : éteignez-la complètement, puis rallumez-la |
| Deux amis ne se voient pas en ligne, avec deux serveurs Pretendo LAN sur le réseau | Une console passée d'un serveur à l'autre sans être éteinte reste sur le serveur d'amis du premier (ses jeux, eux, utilisent déjà le second) : chaque ami est sur un serveur différent. Éteignez-la complètement, puis rallumez-la. Onglet *Comptes* de chaque serveur : seuls ses propres joueurs y sont « en ligne » |
| Erreur 105-5001 pendant la mise à jour d'un jeu | Le service qui répond à la place de Nintendo ne marche pas : `sudo pretendo check`, ligne *Mises à jour des jeux*, puis `sudo pretendo restart maj` |
| Erreur 108-0138 pendant la mise à jour d'un jeu, ou mise à jour refusée sans Internet | Il manque des fichiers sur le serveur et Nintendo n'a pas répondu. Avec Internet, relancez le téléchargement : il reprend où il s'était arrêté. Sans Internet, la mise à jour doit avoir été gardée avant : `sudo pretendo maj` indique si elle est complète et si le disque est trop plein |
| Erreur 115-2004 en publiant un message Miiverse depuis un jeu | Le jeu n'a pas de communauté Miiverse : le serveur refuse le message. Onglet *Communautés* : créez celle du jeu (liste des jeux connus, ou *Autre jeu* avec ses Title ID), puis renvoyez le message. Vérifié avec Star Fox Zero, Mario Party 10, Rayman Legends et Resident Evil: Revelations |
| Fonctions Miiverse grisées dans un jeu qui a sa communauté | Le jeu a besoin de son serveur de jeu (onglet *Communautés*, carte *Publication Miiverse avec serveur annexe*). Super Mario 3D World : activez le module `super-mario-3d-world` ; ses fonctions Miiverse se débloquent ensuite en avançant dans le jeu (après le premier niveau du monde 2) |
| FAST Racing NEO : deux consoles ne se trouvent pas en ligne | Réglez « Utiliser toutes les pistes » de la même façon sur chaque console, avant la connexion. « Oui » ajoute les coupes Iridium et Carbon : elles sont comprises dans la version disque, mais vendues en contenu téléchargeable pour la version eShop. Si un joueur ne les a pas, choisissez « Non » partout |
| Erreur 102-2482 dans Resident Evil: Revelations (mode réseau, publication Miiverse) | Depuis sa mise à jour, le jeu demande un jeton du service RESIDENT EVIL.NET, inconnu du serveur de comptes. Activez le module `resident-evil-revelations`, qui déclare ce service (`sudo pretendo register-games` s'il est déjà installé). Le jeu tente ensuite de joindre `rerevfr.capcom.co.jp` sur Internet (serveur de Capcom qui ne répond plus) : c'est normal, il continue sans |
| « ? » à la place de l'icône d'un jeu dans la liste d'amis | Jeu non installé sur cette console : l'icône vient du serveur d'icônes de Nintendo, qui ne l'a pas toujours (403 pour Fast Racing Neo, la chaîne Homebrew…), ou certificat des icônes absent (avertissement à l'installation). Vérifier : `/opt/pretendo/icones/manquantes.log` ou `docker logs pretendo-lan-nginx-sssl-1 | grep idbe` : 403 = icône absente chez Nintendo, rien à faire ; aucune ligne et des alertes « unknown ca » = relancer l'installation avec Internet pour créer `console-files/idbe/` |
| Splatoon : **pas d'annonce des stages, place sans joueurs Miiverse, le lobby renvoie sur la place, sans aucun message d'erreur**, alors que d'autres consoles ou profils jouent | **Images du Splatfest absentes** de la tâche `optdat2`. Les consoles qui les avaient déjà reçues les gardent ; seuls les profils neufs, ou ceux dont les données de Splatoon ont été effacées, sont touchés. `sudo pretendo rotation images` ; puis `sudo pretendo rotation images fetch`, ou import depuis l'onglet *Splatoon*. Voir [Images du Splatfest](04-administration.md#images-du-splatfest-obligatoires). Relancez ensuite Splatoon. Au premier lancement après réception des images, le jeu peut se figer au chargement : redémarrez la console |
| Splatoon : **mêmes symptômes (pas d'annonce, retour sur la place en entrant dans un salon) pour certains comptes seulement**, sur une console où d'autres comptes jouent, alors que les images du Splatfest sont servies | Ces comptes ont joué sur un **autre serveur** Pretendo LAN (VM d'essai, réinstallation) qui a publié ses fichiers SpotPass plus récemment : la console garde, pour chaque compte, le fichier au plus grand numéro (DataId) et ignore ceux de ce serveur. Le jeu se connecte, puis ne demande plus rien au serveur. `sudo pretendo rotation republish`, puis relancez Splatoon avec ces comptes. Si le jeu est déjà lancé, entrer dans le mode en ligne peut suffire : la console reprend alors les fichiers et annonce les stages (vu les 27/11 et 29/12/2026) |
| Place Wara Wara du menu Wii U : **points d'interrogation** à la place des bulles des jeux, aucune interaction | Communautés sans icône. `sudo pretendo icones` montre celles qui en manquent ; `sudo pretendo icones ftp <IP d'une Wii U> --apply` lit les icônes sur une console qui a ces jeux (FTPiiU), puis les pose. Voir [Place Wara Wara](04-administration.md#miiverse--place-wara-wara-du-menu-wii-u) |
| Place Wara Wara : un jeu qui a sa communauté n'y apparaît pas | La place montre **10 communautés** : celles qui ont reçu le plus de messages récemment, complétées par les plus anciennes. Une communauté vide n'y figure que s'il en manque pour arriver à 10. Le serveur recalcule la place au plus une fois par heure, et la console la recharge d'elle-même, pas forcément tout de suite |
| Minecraft : « vous ne pouvez rejoindre aucune partie appropriée », onglet *Rejoindre* vide | Un **monde** se rejoint par la liste d'amis (« Jouer avec moi ») ou entre amis en ligne, pas par la recherche. Les **parties publiques de mini-jeux** se trouvent par la recherche, même sans être amis (validé sur console). Elles demandent `PN_MINECRAFT_ALLOW_PUBLIC_MATCHMAKING=1`, réglage par défaut de Pretendo LAN |
| Place centrale de Splatoon vide | Elle montre les Inklings des joueurs qui ont posté un message Miiverse depuis Splatoon (bouton Miiverse de la place). Chaque console les voit au prochain lancement du jeu. Si l'annonce des stages manque aussi, voir la ligne précédente |
| Erreurs 115-5016 ou 115-5018 en créant ou modifiant un tournoi (MK8) | Corrigées en 1.4.0. Juste après une mise à jour depuis une version plus ancienne, la console garde son ancien jeton Miiverse, valable une heure : éteignez-la complètement, puis rallumez-la |
| La Wii U se fige à la création d'un compte, avant la liste des langues | Plus de 4 langues dans les textes de l'inscription. L'interface web et le serveur de comptes s'arrêtent désormais à 4 ; si le fichier `config/accords/accords-inscription.json` a été modifié à la main, seules les 4 premières langues sont envoyées |
| MK8 : un tournoi est « fermé » alors que l'horloge de la console est dans sa plage | Les heures de la plage s'affichent dans le fuseau du **compte** connecté, alors que l'horloge est celle de la **console**. Exemple vu le 05/11/2026 : un compte réglé sur La Réunion (UTC+4), sur une console à l'heure de Paris, créez un tournoi de 9:00 à 23:30 ; il se termine à 20:30 heure de Paris, et un compte réglé sur Paris le voit de 6:00 à 20:30. Réglez le fuseau du compte comme celui de la console (onglet *Comptes* de l'interface web) avant de créer le tournoi |
| MK8 : « nombre de courses ou de manches terminé » en entrant dans un tournoi neuf | Son code est celui d'un tournoi déjà joué avec ce compte, sur ce serveur ou un autre : la console garde l'avancement sous ce code. Avant la 1.7.0, chaque serveur redonnait les mêmes codes ; depuis, ils sont tirés au hasard. Recréez le tournoi |
| MK8 : un tournoi ne s'arrête pas après le nombre de courses prévu, ou n'enregistre pas les points | Il n'était plus dans sa plage horaire, comptée à l'heure de la console : il se joue alors comme un salon normal. Vérifiez la date, l'heure et le fuseau des consoles. Après la modification d'un tournoi, une autre console garde l'ancienne plage jusqu'à ce qu'elle recharge la liste (relance du jeu, ou *Chercher les tournois ouverts*) |
| MK8 : un tournoi n'apparaît pas sous « Populaires » | Le jeu ne charge cette liste qu'à son lancement : quittez Mario Kart 8 et relancez-le. Revenir au menu du mode en ligne ne suffit pas. La section ne montre que les tournois publics, ni officiels ni recommandés ; un tournoi privé se rejoint par son code |
| Erreur 102-2107 (et 102-21xx) | La console n'arrive pas à joindre le serveur : problème de connexion, pas de compte. Lancez `sudo pretendo doctor` : la partie *Sondes* indique ce qui ne répond pas, *Plantages* ce qui a redémarré. Vérifiez aussi le DNS réglé sur la console |
| Plus aucun service après un redémarrage | `sudo pretendo doctor`, puis `journalctl -u pretendo -b --no-pager`. Depuis la 1.3.0, le démarrage ne dépend plus d'Internet |
| **Erreur 101-0502 sur tous les jeux en ligne** (MK8, Wii U Chat…) | Le **serveur d'amis** ne répond plus : tous les jeux s'y connectent d'abord. Cause connue : une course au démarrage d'upstream le faisait planter un démarrage sur deux, et sous le débogueur Delve le programme restait **en pause**, invisible. C'est corrigé depuis la 1.2.1 (`patches/friends/fix-auth-startup-race.patch` et lancement sans Delve). `sudo pretendo doctor` signale désormais un serveur planté ; sinon `sudo pretendo restart friends` |
| Erreur 101-0502 isolée, `pretendo doctor` ne signale rien | Cause inconnue (voir `CHANGELOG.md`, version 1.3.3). Éteignez la console, puis rallumez-la. Si l'erreur revient, notez l'heure et lancez `sudo pretendo doctor` sans redémarrer le serveur |
| Console en SSSL : Miiverse ou une appli système répond 404 | La console garde les noms `*.nintendo.net`, que le serveur traduit en `*.pretendo.cc` (`config/nginx-nintendo-hosts.conf`). Relancez `sudo ./install-server-only.sh --yes` si `zz-pretendo-lan-nintendo-hosts.conf` manque dans `/opt/pretendo/config/nginx/` |
| Wii U avec Aroma : l'appli Miiverse ne s'ouvre pas, le reste fonctionne | Inkay officiel ou d'un autre serveur : installez celui de ce serveur ([02-wiiu.md](02-wiiu.md#a2-remplacer-inkay-par-celui-de-votre-serveur)) |
| Appli Miiverse : « ? » à la place des images des communautés | Images absentes du serveur : `sudo pretendo icones apply`, puis éteignez et rallumez la console |
| Appli Miiverse : initiales du jeu à la place des images des communautés | Normal sur un serveur neuf, qui n'a pas encore les icônes des jeux. Lancez FTPiiU sur une Wii U avec Aroma qui a ces jeux, puis `sudo pretendo icones ftp <IP de la Wii U> --apply` |
| Inkay ne se charge plus après son remplacement | Aroma trop ancien pour Inkay 3.1 : mettez-le à jour avec Aroma Updater |
| Pas de Miiverse en SSSL | Limite de SSSL pour l'appli Miiverse (navigateur intégré) : il faut Aroma avec l'Inkay de ce serveur. La publication depuis les jeux fonctionne, elle, en SSSL (Splatoon, Star Fox Zero, Mario Party 10, Rayman Legends, Resident Evil: Revelations) |
| Mii affiché comme une **silhouette grise** | PNID créé ou Mii modifié pendant que le serveur n'avait pas Internet. Une fois Internet revenu : `sudo pretendo mii-refresh` |
| Mot de passe d'un compte oublié | Onglet *Comptes*, bouton **Mot de passe** : choisissez-en un nouveau, puis saisissez-le sur la console |
| Site web : « Password is too long » | Mot de passe de plus de 16 caractères (limite Nintendo) |
| Site web : « Too many requests » | Trop d'essais depuis la même adresse (connexion : 30 en 5 minutes), bloquée une heure. Attendez, ou effacez les blocages : `cd /opt/pretendo && sudo docker compose exec redis sh -c "redis-cli --scan --pattern 'pn:website:ratelimit:*' | xargs -r redis-cli del"` |
| Site web : connecté puis déconnecté aussitôt, ou images de Mii cassées | Le site est ouvert par `http://IP/` (port 80) au lieu du portail : utilisez **http://IP:8888** |
| Site web : l'aperçu de l'éditeur de Mii reste vide | L'aperçu est calculé par Mii Studio (Nintendo) dans le navigateur : il demande Internet sur le PC. L'enregistrement fonctionne quand même |
| Mail de confirmation absent | Onglet *Mails*. S'il manque, renvoyez-le depuis les paramètres du compte sur la console, ou activez le compte depuis l'onglet *Comptes* |
| Changer le pays ou la région d'un compte Wii U | Onglet *Comptes*, bouton **Détails**. Sur une Wii U avec Inkay, la page *Paramètres de l'identifiant* le permet aussi depuis la 1.5.0 : enregistrez le nouveau pays, puis rouvrez la page pour choisir la région, que le changement de pays remet à « non précisée » |
| Erreur 120-1819 en ouvrant les paramètres de l'identifiant (Wii U en SSSL) | Limite du SSSL : cette page s'affiche dans le navigateur intégré de la console, qui refuse le certificat du serveur (`unknown ca` dans `sudo pretendo logs nginx-sssl`), comme pour Miiverse. Modifiez le compte depuis l'onglet *Comptes* de l'admin |
| Onglet *Comptes* : « serveur d'amis injoignable » | La présence vient du serveur d'amis : `sudo pretendo logs friends`. Le reste de l'onglet fonctionne sans elle |
| Le lien du mail de confirmation ne s'ouvre pas | Depuis la 1.5.0, il pointe vers `http://IP-du-serveur:8888/v1/email/verify?…`, joignable depuis un PC du réseau. Un mail plus ancien pointe vers `api.pretendo.cc` : utilisez **Ouvrir via le serveur local** (onglet *Mails*) ou **Activer** (onglet *Comptes*) |
| La Wii U n'apparaît pas dans *Connexions* | Les flux UDP n'apparaissent qu'en jeu ou dans la liste d'amis. Les requêtes HTTP (bas de l'onglet) apparaissent dès que la console contacte le serveur : s'il n'y en a aucune, vérifiez son DNS |

## Hors ligne

| Symptôme | Cause / solution |
|---|---|
| Une fonction marche avec Internet mais pas sans | Vérifiez que le **DNS de la console** est bien le serveur (primaire **et** secondaire) |
| Création de PNID plus lente hors ligne (jusqu'à 5 s) | Normal : le serveur attend Mii Studio une fois, puis utilise l'image générique pendant 60 s |
| Détection du type de NAT en échec, ou erreur 118-0203 | Sans seconde IP, le test NAT est relayé vers Pretendo officiel, donc indisponible sans Internet. Activez le test NAT local : `sudo pretendo nat-ip <IP libre>`. Vérifié sans Internet avec Mario Kart 8 sur Wii U ; non testé avec les autres jeux ni sur 3DS |

## Observer le trafic d'une Wii U (débogage)

Une Wii U n'a pas besoin de proxy pour jouer. Il sert seulement à voir le détail de ce qu'elle échange avec le serveur, et demande Aroma avec l'Inkay de ce serveur.

1. Sur la console, dans les paramètres de la connexion : *Serveur proxy* → Définir → IP du serveur, port `8080`, sans authentification.
2. Les requêtes s'affichent en bas de l'onglet *Connexions* ; leur détail se lit dans mitmweb ([accès](01-installation.md#ports-utilisés)).
3. Une fois l'essai fini, remettez *Serveur proxy* sur **Ne pas utiliser**.

## Remonter un problème

Ouvrez une issue GitHub avec :
- la sortie de `sudo pretendo doctor` ;
- les logs du service concerné (`sudo pretendo logs <service>`, 50 dernières lignes) ;
- la méthode de connexion de la console (Inkay ou SSSL) et sa version de firmware.

> **Ne colle jamais** le contenu de `secrets.txt`, `environment/*.local.env`, `games/*/runtime.env`, `admin-password.txt` ni de clés BOSS.
