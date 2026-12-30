# 4. Administration

> À ne pas confondre : le **site Pretendo**, sur **http://IP-du-serveur:8888**, est destiné aux joueurs (inscription, compte, Mii ; voir [02-wiiu.md](02-wiiu.md#depuis-un-navigateur-pc-smartphone)). L'administration est sur le port **8090**.

Deux outils, qui font la même chose :

- l'**interface web**, pour l'usage courant ;
- la commande **`pretendo`**, sur le serveur, pour tout le reste.

## Interface web : http://IP-du-serveur:8090

- Utilisateur : `admin`.
- Mot de passe : `sudo cat /opt/pretendo/admin-password.txt`. Pour le changer, modifiez ce fichier puis lancez `sudo systemctl restart pretendo-admin`.
- Elle est écrite en Python sans aucune dépendance, tourne sur l'hôte (service `pretendo-admin`) et fonctionne hors ligne.

| Onglet | Contenu |
|---|---|
| **Services** | Conteneurs actifs, consoles connectées, PNID, amitiés, demandes d'amis, salons et tournois MK8. Pour chaque conteneur : état, CPU, RAM, ports UDP, boutons **Redémarrer** et **Logs**, et « Tout redémarrer » |
| **Connexions** | Consoles connectées à chaque serveur de jeu (suivi des flux UDP par conntrack, avec l'IP de chaque console) et dernières requêtes HTTP des consoles |
| **Logs** | Logs d'un service, avec filtre texte et rafraîchissement automatique |
| **Comptes** | PNID : PID, nom, Mii, **en ligne ou non, sur quelle console (Wii U ou 3DS) et dans quel jeu**, e-mail, activé ou non, date de création. Bouton **Détails** (dernière connexion, date de naissance, pays, région, fuseau horaire, consoles liées, niveaux d'accès…), avec le **changement de pays, de région et de fuseau horaire** et du **niveau d'accès** (0 joueur, 3 développeur ; voir plus bas). Bouton **Mot de passe** pour remplacer un mot de passe oublié. Bouton **Activer** pour un compte dont l'e-mail n'est pas validé. **Textes de l'inscription** affichés par la console (titres, textes et boutons, par langue) |
| **Mails** | Mails envoyés par le serveur de comptes (confirmation, mot de passe…), en texte et en HTML. Les liens s'ouvrent dans un nouvel onglet. Bouton **Ouvrir via le serveur local** pour les liens Pretendo d'anciens mails, qui fonctionne hors ligne |
| **Inkay** | Réglages, compilation, téléchargement et envoi aux Wii U ([détails](#inkay)) |
| **Clés & certificats** | Certificat mitmproxy (expiration, correspondance avec Inkay, téléchargement), état du SSSL, **clés SpotPass** (état, import de fichier, récupération FTP) |
| **DHCP** | Serveur DHCP des consoles, voir [09-dhcp.md](09-dhcp.md) |
| **Splatoon** | **Rotation des stages** en service et prochains créneaux, **nouvelle rotation** dès maintenant (durée des créneaux, stages et mode du premier créneau), régions servies, **images du Splatfest** (état, récupération, import d'un fichier ou depuis une Wii U) (voir plus bas) |
| **Communautés** | 🧪 Expérimental. **Communautés Miiverse** des jeux : liste préremplie des jeux connus, création, nom et description, sous-communautés des jeux en lecture seule (voir plus bas) |
| **Mises à jour des jeux** | Mises à jour des jeux Wii U gardées par le serveur (version, taille, état, premier téléchargement, nombre de fois servie, dernière demande) : effacer, retélécharger, **télécharger à l'avance** (voir plus bas) |

« En ligne » veut dire connecté au serveur d'amis : la console est allumée et en ligne. Le jeu affiché est celui que la console annonce à ses amis ; dans le menu de la console, c'est « Menu Wii U » ou « Menu HOME ».

Le pays, la région et le fuseau se choisissent dans les mêmes listes que sur la console. Éteignez ensuite la console puis rallumez-la pour qu'elle relise le compte.

**Mot de passe oublié** : bouton **Mot de passe** du compte. Un mot de passe facile à taper est proposé, vous pouvez aussi choisir le vôtre. Cliquez sur **Réinitialiser**, puis saisissez-le sur la console à la prochaine connexion. L'ancien ne fonctionne plus, et le compte est déconnecté du site. Notez-le : il ne peut plus être affiché ensuite.

Les **textes de l'inscription** sont les deux pages qu'une console affiche à la création d'un compte, après le Mii et le choix de la langue : « Pretendo Network Services Agreement » puis « Privacy Policy » à l'origine. Chaque langue proposée a ses propres textes : English, Español et Français à l'origine. On peut en remplacer : **Retirer cette langue**, puis **Ajouter la langue** parmi Deutsch, Italiano, Nederlands, Português, Русский et 日本語, avec les textes de la langue affichée comme point de départ. Les ajouts et retraits ne s'appliquent qu'à l'enregistrement. **4 langues au plus** : la Wii U les affiche dans une fenêtre de 4 boutons, et se fige avant de l'afficher, sans message, s'il y en a davantage. Russe et japonais s'affichent correctement. Ils s'appliquent dès la prochaine inscription, sans redémarrage, et font partie de la sauvegarde (`config/accords/`). « Revenir aux textes d'origine » efface la personnalisation.

**Activer** un compte fait ce que fait le lien du mail de confirmation : l'e-mail est marqué validé, et le serveur envoie le mail « Email address confirmed ».

Les actions qui modifient quelque chose (redémarrage, import, activation…) demandent une confirmation et sont protégées contre les requêtes envoyées depuis un autre site (CSRF).

## Commande `pretendo`

À lancer avec `sudo` sur le serveur. `sudo pretendo help` affiche l'aide.

| Commande | Effet |
|---|---|
| `start`, `stop`, `restart [service]` | démarre, arrête ou redémarre tout ou un service |
| `status` | état des conteneurs |
| `logs [service…]` | suit les logs, par exemple `sudo pretendo logs mario-kart-8 friends` |
| `doctor` | **diagnostic complet** : IP, conteneurs, plantages, sondes, surveillance, ports, base, jeux, certificats, clés, sauvegardes, disque |
| `check` | sondes de ce que voit une console (attend jusqu'à 2 minutes, code de retour 1 en cas d'échec) |
| `games` | modules de jeux installés, avec leurs ports et leur version |
| `register-games` | réenregistre les jeux dans la base de comptes (fait aussi à chaque démarrage) |
| `mii-refresh` | régénère les images de Mii de tous les PNID depuis Mii Studio (Internet requis ; aucune image n'est remplacée si Mii Studio est injoignable) |
| `rebuild` | reconstruit les images modifiées et relance |
| `backup [étiquette]`, `restore <sauvegarde> [--with-config]` | voir [05-maintenance.md](05-maintenance.md) |
| `cert status`, `cert export`, `cert restore [dossier]` | état, copie ou restauration du certificat mitmproxy |
| `inkay [status\|compiler\|envoyer <IP…>]` | Inkay de ce serveur : état, compilation, envoi à une ou plusieurs Wii U par FTP. Sans argument : compile, puis envoie à la Wii U indiquée dans `.env` (`WIIU_IP=`) |
| `boss-keys [status\|ftp\|fichier…]` | clés SpotPass (voir plus bas) |
| `rotation [status\|new\|renew\|apply\|regions\|images]` | rotation des stages et images du Splatfest de Splatoon (voir plus bas) |
| `icones [status\|ftp <IP> [--apply]\|import FICHIER…\|apply [--force]]` | icônes des communautés Miiverse, pour la place Wara Wara et l'appli Miiverse (voir plus bas) |
| `miiverse-pg` | reprend, une seule fois, les profils de l'ancien Miiverse dans la base PostgreSQL de Juxtaposition (fait par l'installation) |
| `versions`, `update`, `rollback`, `upgrade` | mises à jour, voir [05-maintenance.md](05-maintenance.md) |
| `change-ip <IP>` | bascule toute la configuration sur une nouvelle IP |
| `nat-ip [<IP>\|off]` | affiche, définit ou retire la seconde IP du test NAT local (voir [01-installation.md](01-installation.md)) |

### Noms des services

| Service | Rôle |
|---|---|
| `account` | Comptes et PNID (API NNAS), service gRPC des comptes |
| `friends` | Liste d'amis Wii U et 3DS |
| `miiverse-api`, `juxtaposition-ui` | Miiverse (Juxtaposition) : API des consoles et place Wara Wara, appli Miiverse. Construits depuis le même dépôt `juxtaposition` |
| `boss` | SpotPass |
| `wiiu-chat-authentication`, `wiiu-chat-secure` | Wii U Chat |
| `super-mario-maker`, `splatoon`, `minecraft-wiiu`, `pikmin-3`, `mario-kart-8` | Serveurs de jeux |
| `mitmproxy-pretendo` | Proxy des 3DS et débogage (port 8080) |
| `nginx`, `nginx-sssl` | Services web HTTP (80) et HTTPS SSSL (443) |
| `coredns-public`, `coredns-internal` | DNS des consoles (53) et DNS interne |
| `mongodb`, `postgres`, `redis`, `minio` | Bases de données et stockage de fichiers |
| `mailpit` | Boîte qui reçoit tous les mails du serveur |
| `website`, `adminer`, `mongo-express`, `redis-commander` | Site Pretendo et outils techniques |

## Inkay

L'onglet *Inkay* prépare le plugin des Wii U équipées d'Aroma. Il sert essentiellement à ouvrir l’application Miiverse et permettre l'usage de features associées à Miiverse dans les jeux. Inkay n'est pas nécessaire pour le jeu en ligne.

| Réglage | Effet |
|---|---|
| Nom du réseau | Remplace « Pretendo Network » dans le message de démarrage et le menu d'Aroma, dans toutes les langues |
| Message au démarrage | Votre propre texte, à la place du message d'origine |
| Afficher ce message, langue d'Inkay | Choix de départ : une console qui a déjà lancé Inkay garde les siens |
| Nom dans le menu d'Aroma | « Inkay » par défaut |
| Domaine, certificat | Remplis d'après le serveur et verrouillés. **Éditer** les déverrouille ; à ne changer que pour un autre serveur |

- **Compiler** : après chaque changement. La première fois, le serveur télécharge les outils de compilation (Internet et 4 Go libres). Il les garde (environ 2,6 Go) : les suivantes prennent quelques secondes, sans Internet.
- **Envoyer** : l'onglet liste les Wii U vues par le serveur. Lancez d'abord FTPiiU sur la console, et vérifiez qu'Aroma date d'avril 2026 ou après.
- Les réglages sont compris dans les sauvegardes.

## Certificats

Deux certificats existent, à ne pas confondre :

| | Certificat **mitmproxy** | Certificat **SSSL** |
|---|---|---|
| Sert à | Wii U avec Inkay (méthode A) | Wii U non modifiées (méthode B) |
| Où | volume Docker de mitmproxy, copie dans `/opt/pretendo/certs` | `/opt/pretendo/console-files/cert-chain.pem` |
| Validité | 10 ans à partir de l'installation | 10 ans à partir de l'installation |
| S'il est perdu | les Wii U Inkay ne se connectent plus : `sudo pretendo cert restore`, sinon `sudo pretendo inkay` puis recopie d'Inkay | régénéré en relançant `sudo ./install-server-only.sh --yes` ; rien à refaire sur les consoles |

Les deux sont inclus dans chaque sauvegarde.

## Clés SpotPass (BOSS)

- **Utilité** : elles ne servent qu'à **chiffrer du nouveau contenu SpotPass**, aujourd'hui la rotation des stages de Splatoon (voir ci-dessous). Le serveur BOSS fonctionne sans elles. Les consoles n'en ont pas besoin : chacune possède déjà ces clés.
- **Une seule extraction suffit** : ces clés sont **communes** à toutes les Wii U et à toutes les 3DS. **Ne les publie pas.**
- **Extraction (console modifiée)** :
  - **Wii U** : *BetterKeyDumper* de Pretendo (sous Aroma, aucune version compilée publiée : il faut le compiler avec wut et libmocha) ou *Full Key Dumper* (sous Tiramisu). Ils écrivent `SD:/boss_keys.bin`.
  - **3DS** : script GodMode9 de dump des clés, qui écrit `SD:/gm9/aes_keys.txt`.
- **Import** :
  - interface web, onglet *Clés & certificats* : **Importer le fichier**, ou **Récupérer depuis la Wii U (FTP)** avec ftpiiu lancé ;
  - en ligne de commande : `sudo pretendo boss-keys ftp` ou `sudo pretendo boss-keys /chemin/boss_keys.bin`.
- **Ce que fait l'import** : il vérifie chaque clé par empreinte MD5, les enregistre dans la configuration de BOSS **sans toucher aux autres secrets** et redémarre BOSS. Un fichier invalide est refusé puis supprimé. Après l'import des clés Wii U, une rotation de Splatoon neuve est publiée.

## Splatoon : rotation des stages

Avant d'ouvrir le mode en ligne, Splatoon télécharge par SpotPass deux tâches, servies par le serveur BOSS. Sans elles, il affiche l'erreur 104-0265.

- `VSSetting.byaml` (tâche `schdat2`) : la **rotation**, c'est-à-dire, pour chaque créneau, les 2 stages du Match classique (Guerre de territoire), le mode du Match pro et ses 2 stages.
- Tâche `optdat2`, le **Splatfest**, en **trois fichiers** :
  - `Festival.byaml` : le Splatfest lui-même. Le fichier livré annonce un Splatfest terminé en 2016 : rien n'est annoncé ni joué, et le mode en ligne s'ouvre ;
  - `HapTexture.bfres` (t-shirts des deux équipes) et `PanelTexture.bfres` (panneau d'annonce) : les **images du Splatfest**, **obligatoires** même sans Splatfest en cours (voir ci-dessous).

Pretendo LAN fabrique la rotation et le fichier Splatfest lui-même, sans contenu de Nintendo, avec [splatoon-Rotationator-python](https://github.com/Dr-Wily/splatoon-Rotationator-python), un portage de Rotationator (l'outil qu'utilise Pretendo). Les images, elles, sont des fichiers de Nintendo : elles ne sont pas dans le dépôt.

### Images du Splatfest (obligatoires)

> ⚠️ **Sans les deux images, Splatoon n'affiche aucune erreur**, mais il n'annonce pas les stages, ne montre pas les joueurs Miiverse sur la place, et le lobby renvoie sur la place. **Piège :** une console qui les a déjà reçues les garde dans son stockage SpotPass. Tout semble donc marcher, jusqu'à ce qu'un profil neuf joue ou que les données de Splatoon soient effacées. Pendant la mise au point, ce défaut a coûté une semaine de recherche.

- **À l'installation**, elles sont récupérées dans l'**historique public du serveur SpotPass de Pretendo** (GitHub, dépôt `PretendoNetwork/BOSS`, commit `8d2bed98`, 2,5 Mo pour les trois régions). Ce sont les fichiers chiffrés que Pretendo servait, et sert toujours, vérifiés par leur MD5. Ils sont servis tels quels, même sans les clés BOSS. Ensuite, ils restent **sur ce serveur**, dans `/opt/pretendo/config/splatoon/festival/` (compris dans la sauvegarde) : Internet n'est plus nécessaire.
- **Si l'historique n'est plus disponible** (pas d'Internet, fichiers retirés), l'installation le signale et met en service les **images livrées avec Pretendo LAN** : fabriquées par lui (« Splatfest Pretendo LAN », « Équipe Alpha » en rose, « Équipe Bravo » en vert), sans contenu de Nintendo, déjà chiffrées, **validées sur console le 21/11/2026**. Elles fonctionnent sans Internet ni clés BOSS. `sudo pretendo rotation apply` fait de même s'il ne trouve aucune image. Bouton **Revenir aux images livrées avec Pretendo LAN**, ou `sudo pretendo rotation images default`.
- Une réinstallation ou une mise à jour **garde les images en service**. `images fetch` ne les remplace qu'avec `--force`, comme le bouton *Récupérer depuis l'historique de Pretendo*.
- Autres sources, dans l'onglet *Splatoon* (carte *Images du Splatfest*) : fabriquer les images (voir plus bas), ou les importer :
  - **Importer les fichiers** : `HapTexture.bfres` et `PanelTexture.bfres`, en clair (format BFRES de la Wii U, tels que sur la console) ou chiffrés pour la Wii U. En clair, il faut les clés BOSS Wii U pour les chiffrer. Le contenu est contrôlé : nom interne `HapTexture…` / `PanelTexture…`, taille déclarée.
  - **Importer depuis une Wii U (FTP)** : seulement si la console a **déjà reçu** les images par SpotPass. Il faut donc que Splatoon y ait été lancé au moins une fois sur un serveur qui les sert, celui de Pretendo par exemple, et que ses données n'aient pas été effacées depuis. Lancez FTPiiU (plugin d'Aroma), avec l'accès aux fichiers système autorisé dans ses réglages. Les images sont lues en clair dans `/storage_mlc/usr/boss/00050000/<titre>/user/common/data/optdat2/`, puis chiffrées avec les clés BOSS Wii U (obligatoires). L'IP proposée est celle de `WIIU_IP` (installation `--wiiu-ip`).
- **Fabriquer nos propres images**, sans aucun fichier de Nintendo (onglet *Splatoon*, carte *Fabriquer nos propres images du Splatfest*). Le serveur peut ainsi se passer de toute ressource extérieure :
  - **couleurs unies et textes** : titre facultatif, nom et couleur de chaque équipe, puis **Générer et publier**. Le panneau montre l'équipe A à gauche et l'équipe B à droite, avec le titre en haut. Chaque t-shirt prend la couleur de son équipe, avec son nom devant et dans le dos ;
  - **images fournies**, qui remplacent celles dessinées : **PNG ou JPEG, aux tailles exactes**. Le panneau fait 960×540 pixels ; chaque t-shirt fait 512×512 pixels et suit le patron déplié du vêtement (devant et dos en haut à gauche, le reste couvre les autres parties). Une image à une autre taille, ou dans un autre format, est refusée avec la taille attendue ;
  - le serveur les convertit au format de la Wii U : BFRES, textures BC1 sRGB, 10 niveaux de réduction, tuilage du GPU de la Wii U. Le générateur a été contrôlé en réécrivant, octet pour octet, les fichiers que la console accepte ;
  - **les clés BOSS Wii U sont indispensables** pour chiffrer les images fabriquées, ainsi que les paquets `python3-pil` et `fonts-dejavu-core` (installés par `install-all.sh`). S'il en manque un, la carte est **bloquée** et dit ce qui manque. L'import depuis une Wii U est bloqué de la même façon sans les clés ;
  - le Splatfest servi est terminé (2016) : la console ne montre sans doute pas ces images, mais elles doivent être présentes. Elles serviront aussi à nos propres Splatfests ;
  - des aperçus des images en service s'affichent dans la carte *Images du Splatfest* ;
  - des images fabriquées ainsi (« Équipe Alpha » et « Équipe Bravo », celles livrées) ont été acceptées par une Wii U européenne le 21/11/2026 : annonce, place, salon ;
  - ⚠️ **nouvelles images fabriquées : à essayer d'abord avec un compte jetable** (voir l'avertissement plus bas). Pour revenir aux images d'origine : **Récupérer depuis l'historique de Pretendo**.
- **En ligne de commande** : `sudo pretendo rotation images` (état), `images fetch [--force]`, `images default`, `images import FICHIER…`, `images ftp [IP]`, `images make --team-a NOM --color-a '#RRVVBB' --team-b NOM --color-b '#RRVVBB' [--title TITRE] [--panel PNG] [--shirt-a PNG] [--shirt-b PNG]`.
- **Contrôle** : la ligne *Splatfest* de l'onglet indique « avec ses images ». `sudo pretendo doctor` et `sudo pretendo rotation apply` affichent un avertissement si elles manquent.
- Le dépôt garde les empreintes de la version validée sur console. Une image différente est acceptée, mais signalée « version différente de celle validée sur console » : essayez-la d'abord avec un compte jetable.

| | Avec les clés BOSS Wii U | Sans clés |
|---|---|---|
| Rotation | **neuve**, générée et chiffrée sur ce serveur (les clés ne quittent pas le conteneur BOSS) | **livrée** avec Pretendo LAN, déjà chiffrée (`splatoon/`) |
| Renouvellement | **chaque nuit à 5 h** : la rotation est prolongée sans changer les créneaux déjà annoncés | aucun : à la fin de son planning (21 jours), la rotation reste **figée** sur son dernier créneau, jusqu'à une mise à jour de Pretendo LAN qui en livre une plus récente |
| Nouvelle rotation à la main | oui, onglet *Splatoon* ou `sudo pretendo rotation new` | non |

- **Règles de tirage**, celles du jeu et de Rotationator : 4 stages différents par créneau, aucun stage du créneau précédent, mode pro différent à chaque créneau, stages exclus de certains modes. 256 créneaux au plus : **21 jours en créneaux de 2 h** (le réglage par défaut), 10 jours en créneaux d'1 h, 42 jours en créneaux de 4 h. Le dernier créneau dure 10 ans, en filet de sécurité.
- **Nouvelle rotation** : onglet *Splatoon*, **Générer et publier**. Elle commence à l'heure en cours. On peut imposer les stages et le mode du premier créneau ; les suivants sont tirés au hasard. En ligne de commande : `sudo pretendo rotation new --hours 2 --regular=4,8 --rule=cVar --gachi=13,15`. Numéros et noms des stages : `sudo pretendo rotation status`, ou les listes de l'onglet.
- **Quand les consoles la voient** : au prochain lancement de Splatoon. Une console qui n'a pas relancé le jeu garde l'ancienne rotation. Chaque publication prend un numéro (DataId) plus grand que les précédents : la console garde toujours, **pour chaque compte**, le fichier au plus grand numéro. Ce numéro suit l'heure de publication : un compte qui a joué sur un **autre serveur** Pretendo LAN ayant publié plus récemment (VM d'essai, réinstallation) garde les fichiers de cet autre serveur, et n'a alors ni annonce ni salons. `sudo pretendo rotation republish` republie les mêmes fichiers sous de nouveaux numéros, plus grands : les comptes les reprennent au prochain lancement de Splatoon.
- **Régions** : chaque région de Splatoon a sa propre tâche SpotPass. Les trois sont servies par défaut, avec les mêmes fichiers. **Seule l'Europe a été essayée sur console** : avec une Wii U américaine ou japonaise, essayez d'abord avec un compte jetable (voir ci-dessous). Choix des régions : onglet *Splatoon*, ou `sudo pretendo rotation regions EUR USA JPN`.
- **Place centrale** : elle montre les Inklings des joueurs qui ont posté un message Miiverse depuis Splatoon. Le serveur Miiverse les cherche dans la communauté Splatoon, créée à chaque démarrage si elle manque (`pretendo register-games`). Une console voit les nouveaux venus au prochain lancement du jeu.
- **Fichiers** : fichiers servis dans `/opt/pretendo/config/boss-cdn/` (monté dans le conteneur BOSS), rotation en service, images du Splatfest (`festival/`) et état dans `/opt/pretendo/config/splatoon/`. Les deux font partie de la sauvegarde.

> ⚠️ Un fichier SpotPass que le jeu refuse peut **effacer la sauvegarde de Splatoon** de la console : c'est arrivé pendant la mise au point, avec un fichier Splatfest raccourci. Les fichiers livrés sont ceux qu'ont acceptés des Wii U réelles. Tout autre fichier s'essaie d'abord avec un **compte jetable**.

## Mises à jour des jeux

Certains jeux (Splatoon, Call of Duty: Ghosts…) refusent de démarrer sans leur dernière mise à jour. Les Wii U la téléchargent par ce serveur : la première fois, il la prend chez Nintendo et la garde ; ensuite il la sert lui-même, **même sans Internet**. Rien à régler sur la console ni sur le serveur.

```bash
sudo pretendo maj                            # mises à jour gardées, complètes ou non, place occupée
sudo pretendo maj precharger splatoon        # la télécharge à l'avance (Internet requis)
sudo pretendo maj precharger 0005000E10143F00
sudo pretendo maj retelecharger 0005000E10143F00   # reprend tous ses fichiers chez Nintendo
sudo pretendo maj vider 0005000E10143F00     # l'efface (elle sera reprise chez Nintendo au besoin)
sudo pretendo maj versions                   # relit les dernières versions et les tailles chez Nintendo
sudo pretendo maj obligatoire 0005000E1010ED00 non   # note si le jeu refuse de démarrer sans elle (oui, non, inconnu)
```

L'onglet *Mises à jour des jeux* de l'interface web fait la même chose, avec l'avancement :

- **Servie par ce serveur** : nombre de téléchargements des consoles sans rien demander à Nintendo. Celui qui a rempli le serveur n'y est pas compté. Un arrêt de plus de 30 minutes compte pour un nouveau téléchargement. Effacer une mise à jour remet son compte à zéro.
- **État** : « complète » veut dire que tous les fichiers sont là, à la bonne taille, et que leurs tables de contrôle ont la bonne empreinte. Les contenus sont chiffrés : seule la console peut les vérifier entièrement.
- **Une console refuse une mise à jour « complète »** : bouton **Retélécharger**. Chaque fichier est repris chez Nintendo, et l'ancien n'est effacé qu'une fois le nouveau reçu ; le résultat dit combien étaient différents.
- **Avancement** : pourcentage, place et temps restant. Le téléchargement se fait sur le serveur : il continue si on quitte la page, si on ferme le navigateur ou si l'interface web redémarre, et le pourcentage est toujours juste au retour. Repris après une coupure, il repart de ce qui est déjà là.
- **À télécharger à l'avance** : jeux de la liste des communautés qui ont une mise à jour, avec leur taille. Un autre jeu se demande par son Title ID. Il faut Internet ; sans lui, les boutons sont grisés. La liste est relue chez Nintendo une fois par jour, quand l'onglet est ouvert.
- **Obligatoire** : le jeu refuse de démarrer sans sa mise à jour. Nintendo ne publie pas cette information. « Oui » est mis d'office pour Splatoon et Call of Duty: Ghosts ; pour les autres, c'est à noter après l'avoir vérifié sur une console.
- **Aucune clé BOSS** n'est nécessaire : elles ne concernent que SpotPass.

- **Avant une soirée sans Internet** : téléchargez à l'avance chaque jeu prévu (onglet, ou `maj precharger`), ou faites la mise à jour une fois sur une console. `sudo pretendo maj` doit indiquer « complète ». Les jeux européens sont pris par défaut ; `--region USA` ou `JPN` pour les autres.
- **Place** : de quelques dizaines de Mo à plusieurs Go par jeu (Splatoon : 678 Mo), dans `/opt/pretendo/mises-a-jour/`. Sous 5 Go libres (`MAJ_MIN_FREE_GB` dans `versions.env`), le serveur ne télécharge plus de nouvelle mise à jour ; celles déjà gardées restent servies.
- **Sauvegardes** : ces fichiers n'y sont pas, ils se retéléchargent. Ce sont des fichiers de Nintendo : ne les redistribuez pas.
- **Le système de la console n'est jamais mis à jour** par ce serveur : il répond toujours qu'il n'y a rien à installer. Les jeux et les DLC ne passent pas non plus, seulement les mises à jour de jeux Wii U.
- **Essayé** le 28/12/2026 sur deux Wii U européennes en SSSL : Splatoon (les deux en même temps, serveur coupé de Nintendo) et Mario Kart 8 (prise chez Nintendo par la première console, servie par ce serveur à la seconde). Essayé aussi avec Aroma et Inkay actif (Mario Kart 8).

## Miiverse : communautés des jeux (expérimental)

> 🧪 **Fonction expérimentale**, à tester plus largement avec les jeux. Communautés validées sur console : **Mario Kart 8**, **Splatoon**, **Star Fox Zero** (menu Miiverse du mode entraînement), **Mario Party 10** (Studio photo, photo et texte), **Rayman Legends** (menu du bouton +) et **Resident Evil: Revelations** (texte et dessin). Les autres jeux de la liste et le Miiverse de la 3DS restent à essayer avec Pretendo LAN. Super Mario 3D World lit sa communauté mais garde ses fonctions Miiverse grisées, sans doute faute de serveur de jeu (non confirmé).

Un jeu qui publie sur Miiverse (messages, dessins, place centrale de Splatoon, tournois de Mario Kart 8…) a besoin d'une **communauté principale portant son Title ID**. Sans elle, le serveur Miiverse répond 404 au jeu. Une communauté n'apporte pas le jeu en ligne : il faut aussi un serveur de jeu, ce qu'ont Mario Kart 8 et Splatoon.

**Onglet *Communautés*** :

| Partie | Contenu |
|---|---|
| **Jeux connus** | Liste préremplie des jeux en ligne populaires de la Wii U et de la 3DS, avec leurs Title ID de chaque région et leur état (validé sur console ou non essayé). Bouton **Créer…** |
| **Nouvelle communauté** | Un jeu de la liste (Title ID remplis d'office), ou **Autre jeu** : console et Title ID en hexadécimal à saisir. Le nom et la description se personnalisent |
| **Communautés du serveur** | Nom, description, Title ID, nombre de messages et de sous-communautés. **Modifier** : nom, description, ajout de Title ID (autre édition, autre région). **Supprimer** : seulement sans message ni sous-communauté |
| **Sous-communautés** | Créées par les jeux eux-mêmes (tournois de MK8), en lecture seule : elles contiennent des données de jeu |

- **La liste des jeux** est le fichier [`miiverse/communautes.txt`](../miiverse/communautes.txt) : numéro fixe de chaque communauté, console, Title ID, état. On peut y ajouter un jeu (puis réinstaller Pretendo LAN). Mario Kart 8 et Splatoon y sont marqués « auto » : leur communauté est créée à chaque démarrage si elle manque (`pretendo register-games`). Les autres se créent à la demande.
- **Les Title ID** viennent des listes publiques de WiiUBrew (Wii U) et de 3dsdb (3DS) : chacun correspond au code produit de sa région. Pour Animal Crossing: New Leaf, seuls ceux de l'édition *Welcome amiibo* sont connus ; ceux de la cartouche d'origine s'ajoutent avec **Modifier** s'ils sont connus.
- **Serveur annexe** : certains jeux ne publient sur Miiverse qu'après s'être connectés à leur serveur de jeu, voire à un service de l'éditeur. Sans lui, ils grisent leurs fonctions Miiverse (Super Mario 3D World) ou affichent une erreur (Pokkén Tournament ; Resident Evil: Revelations depuis sa mise à jour, erreur 102-2482, qui demande le service RESIDENT EVIL.NET). L'onglet les regroupe dans *Publication Miiverse avec serveur annexe*, avec le serveur requis et sa présence. Pretendo LAN fournit les serveurs de jeu de ces trois jeux (modules `games/`, à activer dans `GAMES=` de `versions.env`) ; le module de Resident Evil déclare aussi RESIDENT EVIL.NET au serveur de comptes. Validés sur console avec leur serveur : Super Mario 3D World et Resident Evil: Revelations ; Pokkén Tournament : combat en ligne et classement validés, publication Miiverse pas encore essayée.
- **Garde-fous** : un Title ID ne peut appartenir qu'à une seule communauté principale ; les Title ID de la liste ne se retirent pas ; les numéros des tournois de MK8 (100000 + 5000 × n) ne sont jamais attribués ; les messages des joueurs ne se modifient pas.
- **Pour essayer un jeu** : créez sa communauté, publiez un message depuis le jeu, puis vérifiez qu'il apparaît dans la colonne *Messages* de l'onglet. Sans communauté, le serveur refuse le message et la console affiche l'**erreur 115-2004** ; une fois la communauté créée, le même envoi passe, sans redémarrer ni le jeu ni la console (essais Star Fox Zero, Mario Party 10, Rayman Legends, Resident Evil: Revelations).

**Niveau d'accès 3 (développeur)** : onglet *Comptes*, bouton **Détails**. Il donne au compte un badge « officiel » sur ses messages Miiverse et ses messages privés, l'accès à l'administration web de Juxtaposition (`juxt.pretendo.network`, depuis un PC réglé sur le proxy du serveur, pas encore essayé avec Pretendo LAN) et le choix des serveurs « test » et « dev » dans les réglages du compte. Il est pris en compte à la prochaine connexion de la console. À réserver à un compte d'administration.

Le script d'upstream `cd /opt/pretendo && sudo ./scripts/create-juxt-community.sh --help` crée aussi une communauté, avec un numéro au hasard et sans les garde-fous de l'onglet.

## Miiverse : place Wara Wara du menu Wii U

La place du menu Wii U montre des bulles de jeux, avec leur icône, des dessins et des Mii de joueurs. Toucher une bulle zoome sur la communauté du jeu. La console télécharge la place elle-même (SpotPass), en SSSL comme avec Inkay. **Validée sur console** le 25/11/2026 : icônes, dessins et commentaires des Mii.

- **Quelles communautés** : **10** communautés principales. D'abord celles qui ont reçu le plus de messages pendant les dernières 24 heures ; la période s'allonge (48 h, 4 jours…, jusqu'à un an) tant qu'il en manque. Pretendo LAN complète ensuite la liste avec les plus anciennes communautés Wii U, même sans message : sans ce complément, le serveur de Pretendo refusait la place (404) tant que 10 communautés n'avaient pas de messages récents. **Une communauté vide n'apparaît donc que s'il en manque pour arriver à 10.**
- **Quels joueurs** : ceux qui ont publié dans ces communautés, en commençant par les messages récents (un seul message par joueur sur toute la place).
- **Appli Miiverse** : ses icônes et ses bandeaux sont fabriqués à partir de la même icône, au démarrage du serveur et à la création d'une communauté. Sans icône connue, les initiales du jeu sont affichées. Les images envoyées par l'administration de Juxtaposition sont gardées.
- **Quand elle change** : le serveur Miiverse la recalcule au plus une fois par heure (au redémarrage de `miiverse-api` sinon). La console la recharge d'elle-même, pas forcément tout de suite.
- **Les icônes** : sans icône, une bulle affiche un point d'interrogation et ne réagit pas. Les icônes viennent des jeux eux-mêmes : une Wii U garde celle de chaque titre en clair, sans clé. `sudo pretendo icones ftp <IP>` les lit par FTPiiU (plugin d'Aroma, lecture seule), dans cet ordre : titres installés, sauvegardes, cache d'icônes du menu Wii U (il garde aussi les jeux effacés, les jeux sur disque et les logiciels de l'eShop), puis la place déjà reçue par la console. Une source secondaire ne remplace jamais l'icône d'un titre installé. `--apply` les pose ensuite sur les communautés qui n'en ont pas.
- **Autres commandes** : `sudo pretendo icones` (icônes gardées, communautés sans icône), `icones import <Title ID>.tga…` (fichiers `iconTex.tga` d'une Wii U, renommés d'après le Title ID), `icones apply --force` (remplace aussi les icônes déjà posées).
- **Où elles sont gardées** : `/opt/pretendo/config/icones-titres/`, compris dans les sauvegardes. Elles sont reposées à chaque démarrage sur les communautés qui n'en ont pas : une communauté créée plus tard reçoit son icône si elle est déjà gardée.
