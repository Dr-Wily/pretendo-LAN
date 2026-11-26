# Fichiers SpotPass de Splatoon livrés

Servis par le serveur BOSS quand il n'a pas les clés BOSS de la Wii U, pour que le mode en ligne de Splatoon s'ouvre dès l'installation (sans eux : erreur 104-0265). Voir [docs/04-administration.md](../docs/04-administration.md#splatoon--rotation-des-stages).

| Fichier | Tâche | Contenu |
|---|---|---|
| `VSSetting.byaml` | `schdat2` | rotation des stages en clair : créneaux de 2 h à partir du 11/11/2026 17:00 UTC, 21 jours, puis dernier créneau figé (10 ans) |
| `Festival.byaml` | `optdat2` | Splatfest terminé en 2016, nos textes : rien n'est annoncé ni joué |
| `*.boss` | | les mêmes, chiffrés pour la Wii U : ce sont eux que reçoit la console |

Fabriqués par [splatoon-Rotationator-python](https://github.com/Dr-Wily/splatoon-Rotationator-python) (`sources/splatoon-rotation`), sans contenu de Nintendo. Ces fichiers exacts ont été acceptés par des Wii U européennes réelles le 12/11/2026 : rotation annoncée, salon rejoint entre deux consoles. **Ne pas les remplacer sans essai sur console avec un compte jetable** : un fichier refusé par le jeu peut effacer la sauvegarde de Splatoon.

Empreintes :

| Fichier | MD5 | SHA-256 du contenu en clair |
|---|---|---|
| `VSSetting.byaml.boss` | `7f82b16e3c8a6d72a0a9cb9a2051aff6` | `385dc0d930a46698a9822661c1c87238d079d7acb949a665a84d5585f1275255` |
| `Festival.byaml.boss` | `3c6ac3e434bfd4680e33c2ee811297ee` | `07c37b1ef61d0424a7861a93da7ef6529f3e42fdb184cc59b7dc6b2268e8921f` |

Avec les clés, la rotation est fabriquée et chiffrée sur le serveur : ces fichiers ne servent plus que le fichier Splatfest.

## Images du Splatfest : obligatoires

La tâche `optdat2` doit aussi livrer `HapTexture.bfres` et `PanelTexture.bfres`. **Sans elles, Splatoon n'affiche aucune erreur**, mais il n'annonce pas les stages, la place reste vide et le lobby renvoie sur la place. Une console qui les a déjà reçues les garde, ce qui masque le défaut : seuls les profils neufs le montrent. Voir [docs/04-administration.md](../docs/04-administration.md#images-du-splatfest-obligatoires).

### Images livrées (fabriquées par Pretendo LAN)

`HapTexture.bfres`, `PanelTexture.bfres` et leurs `.boss` sont **fabriqués par Pretendo LAN**, avec [`tools/splatfest_images.py`](../tools/splatfest_images.py) : couleurs unies et textes, police DejaVu Sans Bold (licence libre). Ils ne contiennent **aucun contenu de Nintendo** ; seuls les noms internes des textures, que le jeu attend, sont repris. Ils sont mis en service quand l'historique de Pretendo n'est pas disponible. **Ces fichiers exacts ont été acceptés par une Wii U européenne le 21/11/2026, avec un profil neuf** : annonce des stages, place peuplée, salon rejoint. Les mêmes précautions que plus haut s'appliquent avant de les remplacer.

| Fichier | Contenu | MD5 en clair | MD5 du `.boss` |
|---|---|---|---|
| `HapTexture.bfres` | t-shirts : « Équipe Alpha » sur rose `#e6289f`, « Équipe Bravo » sur vert `#78c814` | `06feed2399a7a55dfa69b00ddc12331e` | `b26af1eb9ed1f6eadcccb256f4323609` |
| `PanelTexture.bfres` | panneau : titre « Splatfest Pretendo LAN », équipes à gauche et à droite | `d355bd406c1eb1d84969e993a4c90675` | `4871bcd7fcd2c02dbdb646f009b9c450` |

### Images d'origine (Nintendo) : jamais dans ce dépôt

À l'installation, `pretendo-splatoon` récupère sur le serveur les images d'origine, dans l'historique public de Pretendo. On peut aussi les importer d'un fichier ou d'une Wii U par FTP. Version validée sur console (11/11, 20/11 et 21/11/2026), identique dans les trois régions :

| Fichier | Nom interne | Contenu | MD5 en clair |
|---|---|---|---|
| `HapTexture.bfres` | `HapTexture1020` | 2 textures 512×512 (t-shirts des équipes A et B) | `82408312d65820a930c3419e306b178b` |
| `PanelTexture.bfres` | `PanelTexture1020` | 1 texture 960×540 (panneau d'annonce) | `fa4b4080bc0138ff85c3b777a79e8c83` |

Pretendo LAN sait aussi **fabriquer** ces deux fichiers sans contenu de Nintendo : [`tools/splatfest_images.py`](../tools/splatfest_images.py), à partir de couleurs et de textes, ou d'images fournies en PNG ou JPEG. Le format est décrit dans ce module. Il a été vérifié en réécrivant octet pour octet les deux fichiers ci-dessus à partir de leurs textures.

Le dossier `cdn/content/decrypted/` de l'historique de Pretendo contient une autre version de ces images (361 472 et 475 648 octets), qui n'a jamais été servie. La version servie et validée est celle que donnent les fichiers chiffrés de `cdn/content/encrypted/`.
