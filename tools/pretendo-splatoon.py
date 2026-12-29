#!/usr/bin/env python3
"""pretendo-splatoon : fichiers SpotPass de Splatoon (rotation des stages, Splatfest) servis par BOSS.

Le jeu réclame deux tâches SpotPass avant le mode en ligne (sans elles : erreur 104-0265) :
  schdat2 : VSSetting.byaml, la rotation des stages ;
  optdat2 : Festival.byaml, le Splatfest (ici : aucun Splatfest en cours), ET les deux images du
            Splatfest, HapTexture.bfres (t-shirts des deux équipes) et PanelTexture.bfres (panneau
            d'annonce). Sans les images, AUCUN message d'erreur : la console n'affiche ni l'annonce
            des stages ni les joueurs Miiverse sur la place, et le lobby renvoie sur la place. Une
            console qui les a déjà reçues les garde (stockage SpotPass) : tout semble marcher, jusqu'à
            un profil neuf ou l'effacement des données de Splatoon. Voir docs/06-depannage.md.
Les images d'origine sont du contenu de Nintendo : jamais dans le dépôt. Images en service dans
config/splatoon/festival (compris dans les sauvegardes), par ordre de préférence de l'installateur :
historique public du serveur BOSS de Pretendo (« images fetch »), sinon images fabriquées par Pretendo LAN
et livrées dans splatoon/ (« images default », mises en service par « apply » quand il n'y en a aucune).
Ensuite, au choix (onglet Splatoon) : import d'un fichier ou depuis une Wii U (« images import », « ftp »),
fabrication à partir de couleurs et de textes ou d'images fournies (« images make », splatfest_images.py).
Le serveur BOSS les sert depuis des fichiers : tâches dans cdn/tasksheet/1/<appli>/<tâche>, contenu
chiffré dans cdn/content/encrypted/<appli>/<md5>. Ce dossier est config/boss-cdn, monté dans le
conteneur (compose.override.yml).

Avec les clés BOSS de la Wii U (onglet Clés & certificats), la rotation est neuve : générée par la
bibliothèque splatoon_rotation, chiffrée dans le conteneur BOSS (les clés n'en sortent pas), renouvelée
chaque nuit. Sans clés : fichiers déjà chiffrés, livrés avec Pretendo LAN (rotation figée à la fin de
son planning). La console garde, pour chaque fichier, celui qui a le plus grand DataId : chaque
publication en prend un plus grand que tous les précédents.

Usage : pretendo-splatoon status [--json] | apply | renew | republish | new [--hours N] [--regular A,B]
        [--rule cVar|cVlf|cVgl] [--gachi C,D] | regions [EUR USA JPN]
        | images [status|fetch|default|import FICHIER…|ftp [IP]|make --team-a A --color-a #RRVVBB --team-b B
                  --color-b #RRVVBB [--title T] [--panel PNG] [--shirt-a PNG] [--shirt-b PNG]]
"""
import argparse
import datetime as dt
import ftplib
import hashlib
import io
import json
import os
import random
import re
import struct
import subprocess
import sys
import tempfile
import urllib.request

LIB_DIR = "/usr/local/lib/pretendo-lan"
sys.path.insert(0, LIB_DIR)
from splatoon_rotation import base as srp_base, byaml, vssetting  # noqa: E402
import splatfest_images as sfi  # noqa: E402  (Pillow importé seulement pour dessiner)


def _conf(key):
    try:
        with open("/etc/pretendo-lan.conf") as fh:
            return dict(re.findall(r"^(\w+)=(.*)$", fh.read(), re.M)).get(key)
    except OSError:
        return None


INSTALL_DIR = os.environ.get("PRETENDO_DIR") or _conf("INSTALL_DIR") or "/opt/pretendo"
STATE_DIR = os.path.join(INSTALL_DIR, "config", "splatoon")
STATE_FILE = os.path.join(STATE_DIR, "state.json")
CURRENT = os.path.join(STATE_DIR, "VSSetting.byaml")      # rotation en service, en clair
CURRENT_ENC = CURRENT + ".boss"                          # et chiffrée (republiable sans les clés)
CDN = os.path.join(INSTALL_DIR, "config", "boss-cdn")
BUNDLED = os.path.join(LIB_DIR, "splatoon")              # fichiers livrés (dépôt : splatoon/)
DOWNLOAD_URL = "https://npdi.cdn.pretendo.cc"

# région -> (appli BOSS, titre)
REGIONS = {
    "EUR": ("zvGSM4kOrXpkKnpT", "0005000010176a00"),
    "USA": ("rjVlM7hUXPxmYQJh", "0005000010176900"),
    "JPN": ("bb6tOEckvgZ50ciH", "0005000010162b00"),
}
# Toutes servies par défaut. Validée sur console : EUR ; USA et JPN reçoivent les mêmes fichiers, non
# essayés sur console. « regions » choisit les régions servies.
DEFAULT_REGIONS = ["EUR", "USA", "JPN"]

# ------------------------------------------------------------------ images du Splatfest (tâche optdat2)
FESTIVAL_DIR = os.path.join(STATE_DIR, "festival")       # <image>.<région>.boss ou <image>.boss (+ en clair)
FESTIVAL_META = os.path.join(FESTIVAL_DIR, "images.json")
PREVIEW_DIR = os.path.join(FESTIVAL_DIR, "apercus")       # PNG demi-taille, pour l'interface web
IMAGES = ("HapTexture.bfres", "PanelTexture.bfres")      # nom interne du BFRES : HapTexture<n°>, PanelTexture<n°>
# Version de l'historique de Pretendo, validée sur console (11/11 et 21/11/2026), identique pour les 3 régions,
# en clair (MD5) :
KNOWN_PLAIN_MD5 = {"HapTexture.bfres": "82408312d65820a930c3419e306b178b",
                   "PanelTexture.bfres": "fa4b4080bc0138ff85c3b777a79e8c83"}
# Images fabriquées par Pretendo LAN, livrées dans splatoon/ (sans contenu de Nintendo), validées sur console
# le 21/11/2026 : utilisées quand aucune autre n'est disponible (pas d'Internet, pas de clés BOSS).
BUNDLED_PLAIN_MD5 = {"HapTexture.bfres": "06feed2399a7a55dfa69b00ddc12331e",
                     "PanelTexture.bfres": "d355bd406c1eb1d84969e993a4c90675"}
BUNDLED_SOURCE = "livrée avec Pretendo LAN (fabriquée, sans contenu de Nintendo)"
# Historique public du serveur BOSS de Pretendo : tâche optdat2 de chaque région, chiffrée pour la Wii U
# (servable sans les clés BOSS). Retirée du dépôt le 16/09/2025 (commit 66208e5), toujours dans l'historique.
UPSTREAM_COMMIT = "8d2bed98a3065f5d97f6efd33df8cc66957d5bfa"
UPSTREAM_URLS = ("https://raw.githubusercontent.com/PretendoNetwork/BOSS/{commit}/cdn/content/encrypted/{app}/{md5}",
                 "https://github.com/PretendoNetwork/BOSS/raw/{commit}/cdn/content/encrypted/{app}/{md5}")
UPSTREAM = {"EUR": {"HapTexture.bfres": "827a01e39f4cd9208b230f5b74d7ede6", "PanelTexture.bfres": "f30e8e623db8cd8f5eb4005d35d7c8bc"},
            "USA": {"HapTexture.bfres": "734e5be62755592478fc5e8ca1cc34cd", "PanelTexture.bfres": "2283065f6cb4c57bf6881de3e7afe37f"},
            "JPN": {"HapTexture.bfres": "c05ad953c1111bf2dbbe0a191a401e3e", "PanelTexture.bfres": "fa99f04d9bb81cf6205c76c479852916"}}
# Stockage SpotPass d'une Wii U (FTPiiU), fichiers en clair nommés par leur DataId en hexadécimal
CONSOLE_DIRS = ("/storage_mlc/usr/boss/00050000/{low}/user/common/data/optdat2",
                "/storage_usb/usr/boss/00050000/{low}/user/common/data/optdat2")
MAX_IMAGE = 4 * 1024 * 1024

PHASE_HOURS = (1, 2, 4)
DAYS = 21                    # plafonné par la bibliothèque à 256 créneaux
KEEP_CONTENT = 2             # publications gardées dans le cdn (une console peut lire l'ancienne tâche)

# Chiffrement dans le conteneur BOSS : contenu en clair sur l'entrée, chiffré sur la sortie.
ENCRYPT_JS = r"""
const boss = require('@pretendonetwork/boss-crypto');
const { PN_BOSS_CONFIG_BOSS_WIIU_AES_KEY: aes, PN_BOSS_CONFIG_BOSS_WIIU_HMAC_KEY: hmac } = process.env;
if (!aes || !hmac) { process.stderr.write('clés BOSS Wii U absentes du serveur BOSS\n'); process.exit(3); }
const chunks = [];
process.stdin.on('data', d => chunks.push(d)).on('end', () => {
  const plain = Buffer.concat(chunks);
  const enc = boss.encryptWiiU(plain, aes, hmac);
  if (Buffer.compare(boss.decryptWiiU(enc, aes, hmac).content, plain) !== 0) {
    process.stderr.write('relecture du fichier chiffré différente\n'); process.exit(4);
  }
  process.stdout.write(enc);
});
"""

DECRYPT_JS = r"""
const boss = require('@pretendonetwork/boss-crypto');
const { PN_BOSS_CONFIG_BOSS_WIIU_AES_KEY: aes, PN_BOSS_CONFIG_BOSS_WIIU_HMAC_KEY: hmac } = process.env;
if (!aes || !hmac) { process.stderr.write('clés BOSS Wii U absentes du serveur BOSS\n'); process.exit(3); }
const chunks = [];
process.stdin.on('data', d => chunks.push(d)).on('end', () => {
  process.stdout.write(boss.decryptWiiU(Buffer.concat(chunks), aes, hmac).content);
});
"""

TASKSHEET = """<?xml version="1.0" encoding="UTF-8"?>
<TaskSheet>
  <TitleId>{title}</TitleId>
  <TaskId>{task}</TaskId>
  <ServiceStatus>open</ServiceStatus>
  <Files>
{files}  </Files>
</TaskSheet>
"""
TASKSHEET_FILE = """    <File>
      <Filename>{filename}</Filename>
      <DataId>{data_id}</DataId>
      <Type>AppData</Type>
      <Url>{url}/p01/data/1/{app}/{data_id}/{md5}</Url>
      <Size>{size}</Size>
      <Notify>
        <New>app</New>
        <LED>false</LED>
      </Notify>
    </File>
"""


def tasksheet(title, task, app, files):
    """files : [(nom, DataId, md5, taille)]"""
    return TASKSHEET.format(title=title, task=task, files="".join(
        TASKSHEET_FILE.format(filename=f, data_id=d, url=DOWNLOAD_URL, app=app, md5=m, size=s) for f, d, m, s in files))


class Error(Exception):
    pass


def now_utc():
    return dt.datetime.now(dt.timezone.utc)


def load_state():
    try:
        with open(STATE_FILE) as fh:
            st = json.load(fh)
    except (OSError, ValueError):
        st = {}
    st.setdefault("regions", list(DEFAULT_REGIONS))
    st.setdefault("phase_hours", 2)
    st.setdefault("last_data_id", 0)
    st.setdefault("published", {})
    return st


def write_atomic(path, data, mode=0o644):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=os.path.dirname(path), prefix=".tmp-")
    with os.fdopen(fd, "wb") as fh:
        fh.write(data if isinstance(data, bytes) else data.encode())
    os.chmod(tmp, mode)
    os.replace(tmp, path)


def save_state(st):
    write_atomic(STATE_FILE, json.dumps(st, indent=1, ensure_ascii=False) + "\n", 0o600)


def next_data_id(st):
    # plus grand que tout DataId déjà servi, même après une réinstallation (horloge : minutes depuis 2026)
    minutes = int((now_utc() - dt.datetime(2026, 1, 1, tzinfo=dt.timezone.utc)).total_seconds() // 60)
    st["last_data_id"] = max(int(st["last_data_id"]) + 1, 1_000_000 + minutes)
    return st["last_data_id"]


def has_keys():
    try:
        out = subprocess.run(["/usr/local/bin/pretendo", "boss-keys", "status"], capture_output=True,
                             text=True, timeout=30).stdout
    except (OSError, subprocess.TimeoutExpired):
        return False
    return "wiiu_aes=ok" in out and "wiiu_hmac=ok" in out


def encrypt(plain):
    p = subprocess.run(["docker", "compose", "exec", "-T", "boss", "node", "-e", ENCRYPT_JS], cwd=INSTALL_DIR,
                       input=plain, capture_output=True, timeout=120)
    if p.returncode or not p.stdout:
        msg = p.stderr.decode(errors="replace").strip().splitlines()
        raise Error("chiffrement impossible dans le conteneur BOSS : %s" % (msg[-1] if msg else "code %d" % p.returncode))
    return p.stdout


def publish(st, task, filename, enc, source, plain=None, info=None):
    """Publie un fichier chiffré pour une tâche, dans toutes les régions actives, sous un nouveau DataId."""
    md5 = hashlib.md5(enc).hexdigest()
    data_id = next_data_id(st)
    for region in st["regions"]:
        app, title = REGIONS[region]
        write_atomic(os.path.join(CDN, "content", "encrypted", app, md5), enc)
        write_atomic(os.path.join(CDN, "tasksheet", "1", app, task),
                     tasksheet(title, task, app, [(filename, data_id, md5, len(enc))]))
    for region in set(REGIONS) - set(st["regions"]):    # région désactivée : plus de tâche
        try:
            os.remove(os.path.join(CDN, "tasksheet", "1", REGIONS[region][0], task))
        except FileNotFoundError:
            pass
    prev = st["published"].get(task, {})
    history = ([prev["md5"]] if prev.get("md5") and prev["md5"] != md5 else []) + prev.get("history", [])
    st["published"][task] = dict(info or {}, md5=md5, size=len(enc), data_id=data_id, source=source,
                                 published_at=vssetting.format_time(now_utc()), regions=list(st["regions"]),
                                 history=[h for h in history if h != md5][:KEEP_CONTENT - 1],
                                 plain_sha256=hashlib.sha256(plain).hexdigest() if plain else None)
    if task == "schdat2" and plain:
        write_atomic(CURRENT, plain)
        write_atomic(CURRENT_ENC, enc, 0o600)
    cleanup(st)
    save_state(st)
    return data_id


def cleanup(st):
    keep = set()
    for p in st["published"].values():
        keep.add(p.get("md5"))
        keep.update(p.get("history", []))
        for f in p.get("files", []):          # tâche à plusieurs fichiers (optdat2)
            keep.update(f["md5"].values())
    for region in REGIONS:
        d = os.path.join(CDN, "content", "encrypted", REGIONS[region][0])
        for name in os.listdir(d) if os.path.isdir(d) else []:
            # région désactivée : plus rien à servir
            if re.fullmatch(r"[0-9a-f]{32}", name) and (name not in keep or region not in st["regions"]):
                os.remove(os.path.join(d, name))


def bundled(name):
    with open(os.path.join(BUNDLED, name), "rb") as fh:
        plain = fh.read()
    with open(os.path.join(BUNDLED, name + ".boss"), "rb") as fh:
        enc = fh.read()
    return plain, enc


def rotation_info(doc, mode):
    return {"start": doc["DateTime"], "phases": len(doc["Phases"]),
            "phase_hours": doc.get("ByamlInfo", {}).get("PhaseLength"), "mode": mode}


def publish_rotation(st, doc, mode):
    problems = vssetting.validate(doc)
    if problems:
        raise Error("rotation invalide : " + " ; ".join(problems))
    plain = byaml.dumps(doc)
    return publish(st, "schdat2", "VSSetting.byaml", encrypt(plain), "générée", plain, rotation_info(doc, mode))


def up_to_date(st, task):
    """Tâche publiée pour les régions actives, fichiers présents dans le cdn."""
    cur = st["published"].get(task, {})
    if not cur or cur.get("regions") != st["regions"]:
        return False
    for r in st["regions"]:
        app = REGIONS[r][0]
        md5s = [f["md5"].get(r) for f in cur["files"]] if "files" in cur else [cur["md5"]]
        if not os.path.exists(os.path.join(CDN, "tasksheet", "1", app, task)) or \
                not all(m and os.path.exists(os.path.join(CDN, "content", "encrypted", app, m)) for m in md5s):
            return False
    return True


# ------------------------------------------------------------------ images du Splatfest
def decrypt(enc):
    p = subprocess.run(["docker", "compose", "exec", "-T", "boss", "node", "-e", DECRYPT_JS], cwd=INSTALL_DIR,
                       input=enc, capture_output=True, timeout=120)
    if p.returncode or not p.stdout:
        msg = p.stderr.decode(errors="replace").strip().splitlines()
        raise Error("déchiffrement impossible dans le conteneur BOSS : %s" % (msg[-1] if msg else "code %d" % p.returncode))
    return p.stdout


def bfres_image(plain):
    """(nom de fichier attendu, nom interne) si plain est une image du Splatfest au format Wii U, sinon None."""
    if len(plain) < 0x60 or plain[:4] != b"FRES" or plain[4] != 3:       # BFRES de la Wii U : version 3.x
        return None
    if struct.unpack_from(">I", plain, 0x0C)[0] != len(plain):           # taille déclarée = taille réelle
        return None
    pos = 0x14 + struct.unpack_from(">i", plain, 0x14)[0]
    end = plain.find(b"\0", pos, pos + 64) if 0x60 <= pos < len(plain) else -1
    if end < 0:
        return None
    internal = plain[pos:end].decode("ascii", "replace")
    for name in IMAGES:
        if internal.startswith(name.split(".")[0]):
            return name, internal
    return None


def image_enc(name, region):
    """Image chiffrée servie à une région : copie propre à la région (historique de Pretendo), sinon commune."""
    for path in (os.path.join(FESTIVAL_DIR, "%s.%s.boss" % (name, region)), os.path.join(FESTIVAL_DIR, name + ".boss")):
        if os.path.exists(path):
            with open(path, "rb") as fh:
                return fh.read()
    return None


def images_meta():
    try:
        with open(FESTIVAL_META) as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return {}


def images_ready(regions):
    return all(image_enc(n, r) for n in IMAGES for r in regions)


def store_image(name, enc_by_region, plain, source, internal=None, made=None):
    """enc_by_region : {région: chiffré} ou {"*": chiffré} (même fichier pour toutes les régions)."""
    os.makedirs(FESTIVAL_DIR, mode=0o700, exist_ok=True)
    for f in os.listdir(FESTIVAL_DIR):                   # remplace toutes les copies précédentes de l'image
        if (f == name or f.startswith(name + ".")) and os.path.isfile(os.path.join(FESTIVAL_DIR, f)):
            os.remove(os.path.join(FESTIVAL_DIR, f))
    for region, enc in enc_by_region.items():
        write_atomic(os.path.join(FESTIVAL_DIR, name + (".boss" if region == "*" else ".%s.boss" % region)), enc, 0o600)
    if plain:
        write_atomic(os.path.join(FESTIVAL_DIR, name), plain, 0o600)
    write_previews(name, plain)
    meta = images_meta()
    plain_md5 = hashlib.md5(plain).hexdigest() if plain else None
    meta[name] = {"source": source, "imported_at": vssetting.format_time(now_utc()), "plain_md5": plain_md5,
                  "internal": internal,
                  "validated": plain_md5 in (KNOWN_PLAIN_MD5[name], BUNDLED_PLAIN_MD5[name]) if plain_md5 else None}
    if made:
        meta[name]["made"] = made
    write_atomic(FESTIVAL_META, json.dumps(meta, indent=1, ensure_ascii=False) + "\n", 0o600)


def write_previews(name, plain):
    """Aperçus PNG (niveau 1 : demi-taille) des textures d'une image, pour l'interface web."""
    os.makedirs(PREVIEW_DIR, mode=0o700, exist_ok=True)
    texs = [t[0] for t in sfi.SPECS[name][1]]
    for t in texs:
        try:
            os.remove(os.path.join(PREVIEW_DIR, t + ".png"))
        except FileNotFoundError:
            pass
    if not plain or sfi.missing_requirements():
        return
    try:
        for t, im in sfi.preview(plain, level=1):
            if t in texs:
                im.save(os.path.join(PREVIEW_DIR, t + ".png"))
    except (sfi.ImageError, OSError, ValueError, struct.error) as e:
        print("%s : aperçu impossible (%s)" % (name, e), file=sys.stderr)


def bundled_image(name):
    """(clair, chiffré) de l'image livrée avec Pretendo LAN, contrôlée par son MD5, ou None."""
    try:
        plain, enc = bundled(name)
    except OSError:
        return None
    if hashlib.md5(plain).hexdigest() != BUNDLED_PLAIN_MD5[name] or enc[:4] != b"boss":
        print("%s livrée : fichier inattendu, ignoré" % name, file=sys.stderr)
        return None
    return plain, enc


def use_bundled_images(names):
    """Installe les images livrées (sans clés ni Internet) ; renvoie celles installées."""
    done = []
    for name in names:
        b = bundled_image(name)
        if b:
            img = bfres_image(b[0])
            store_image(name, {"*": b[1]}, b[0], BUNDLED_SOURCE, img[1] if img else None)
            done.append(name)
    return done


def cmd_images_default(st, a):
    done = use_bundled_images(IMAGES)
    if len(done) != len(IMAGES):
        raise Error("images livrées absentes ou abîmées dans %s : relancez l'installation" % BUNDLED)
    print("Images du Splatfest livrées avec Pretendo LAN en service (fabriquées, validées sur console).")
    f = ensure_festival(st)
    if f:
        print("Tâche Splatfest publiée (DataId %d)." % f)


def festival_items(st):
    """Fichiers de la tâche optdat2 : Festival.byaml livré + les images disponibles pour toutes les régions actives."""
    plain, enc = bundled("Festival.byaml")
    items = [("Festival.byaml", {r: enc for r in st["regions"]}, plain)]
    missing = []
    for name in IMAGES:
        encs = {r: image_enc(name, r) for r in st["regions"]}
        if all(encs.values()):
            items.append((name, encs, None))
        else:
            missing.append(name)
    return items, missing


def publish_festival(st, items, missing):
    """Publie la tâche optdat2 (plusieurs fichiers, chacun son DataId) dans toutes les régions actives."""
    files = []
    for filename, encs, _ in items:
        data_id = next_data_id(st)
        md5s, sizes = {}, {}
        for r in st["regions"]:
            md5s[r] = hashlib.md5(encs[r]).hexdigest()
            sizes[r] = len(encs[r])
            write_atomic(os.path.join(CDN, "content", "encrypted", REGIONS[r][0], md5s[r]), encs[r])
        files.append({"filename": filename, "data_id": data_id, "md5": md5s, "size": sizes})
    for r in st["regions"]:
        app, title = REGIONS[r]
        write_atomic(os.path.join(CDN, "tasksheet", "1", app, "optdat2"), tasksheet(
            title, "optdat2", app, [(f["filename"], f["data_id"], f["md5"][r], f["size"][r]) for f in files]))
    for region in set(REGIONS) - set(st["regions"]):
        try:
            os.remove(os.path.join(CDN, "tasksheet", "1", REGIONS[region][0], "optdat2"))
        except FileNotFoundError:
            pass
    prev = st["published"].get("optdat2", {})
    old = {prev.get("md5")} | {m for f in prev.get("files", []) for m in f["md5"].values()}
    new = {m for f in files for m in f["md5"].values()}
    first = st["regions"][0]
    st["published"]["optdat2"] = {
        "md5": files[0]["md5"][first], "size": files[0]["size"][first], "data_id": files[0]["data_id"],
        "source": "livrée", "published_at": vssetting.format_time(now_utc()), "regions": list(st["regions"]),
        "files": files, "images_missing": missing, "history": sorted(m for m in old - new if m),
        "plain_sha256": hashlib.sha256(items[0][2]).hexdigest()}
    cleanup(st)
    save_state(st)
    return files[0]["data_id"]


def ensure_festival(st):
    """Tâche optdat2 à jour : republiée si un fichier, les images disponibles ou les régions ont changé."""
    items, missing = festival_items(st)
    want = sorted((f, r, hashlib.md5(e).hexdigest()) for f, encs, _ in items for r, e in encs.items())
    cur = st["published"].get("optdat2", {})
    have = sorted((f["filename"], r, m) for f in cur.get("files", []) for r, m in f["md5"].items())
    if want == have and up_to_date(st, "optdat2"):
        return None
    return publish_festival(st, items, missing)


MISSING_IMAGES = ("images du Splatfest absentes (%s) : sur un profil neuf ou après effacement des données de "
                  "Splatoon, ni annonce des stages, ni joueurs sur la place, ni salons, sans message d'erreur. "
                  "sudo pretendo rotation images default (images livrées), images fetch (historique de Pretendo), "
                  "ou onglet Splatoon")


def warn_missing(st):
    _, missing = festival_items(st)
    if missing:
        print("ATTENTION : " + MISSING_IMAGES % ", ".join(missing), file=sys.stderr)
    return missing


def download(url):
    req = urllib.request.Request(url, headers={"User-Agent": "pretendo-lan"})
    with urllib.request.urlopen(req, timeout=30) as r:
        data = r.read(MAX_IMAGE + 1)
    if len(data) > MAX_IMAGE:
        raise Error("fichier trop gros : %s" % url)
    return data


def cmd_images_fetch(st, a):
    """Images chiffrées de l'historique public du serveur BOSS de Pretendo, vérifiées par leur MD5."""
    if images_ready(REGIONS) and not a.force:
        # réinstallation, mise à jour : ne jamais remplacer des images choisies (fabriquées, importées)
        meta = images_meta()
        print("Images du Splatfest déjà présentes (%s) : gardées (--force pour les remplacer)."
              % " ; ".join(sorted({meta.get(n, {}).get("source") or "?" for n in IMAGES})))
        return
    got = {n: {} for n in IMAGES}
    for region, files in UPSTREAM.items():
        app = REGIONS[region][0]
        for name, md5 in files.items():
            errors = []
            for tmpl in UPSTREAM_URLS:
                url = tmpl.format(commit=UPSTREAM_COMMIT, app=app, md5=md5)
                try:
                    data = download(url)
                except (OSError, Error) as e:
                    errors.append("%s : %s" % (url.split("/")[2], e))
                    continue
                if hashlib.md5(data).hexdigest() == md5:
                    got[name][region] = data
                    break
                errors.append("%s : contenu différent (MD5)" % url.split("/")[2])
            if region not in got[name]:
                raise Error("%s (%s) introuvable dans l'historique de Pretendo : %s. Les images livrées avec Pretendo LAN "
                            "restent disponibles (images default), ainsi que l'import et la fabrication (onglet Splatoon)"
                            % (name, region, " ; ".join(errors)))
    keys = has_keys()
    for name, encs in got.items():
        plain = internal = None
        if keys:                                         # contrôle du contenu en clair (facultatif sans les clés)
            plain = decrypt(encs["EUR"])
            img = bfres_image(plain)
            if not img or img[0] != name or hashlib.md5(plain).hexdigest() != KNOWN_PLAIN_MD5[name]:
                raise Error("%s : contenu déchiffré inattendu" % name)
            internal = img[1]
        store_image(name, encs, plain, "historique du serveur BOSS de Pretendo (%s)" % UPSTREAM_COMMIT[:8], internal)
        print("%s : récupérée (3 régions, MD5 vérifiés%s)." % (name, ", contenu déchiffré contrôlé" if keys else ""))
    f = ensure_festival(st)
    if f:
        print("Tâche Splatfest publiée (DataId %d)." % f)


def import_plain(st, name, plain, internal, source):
    if not has_keys():
        raise Error("chiffrer %s demande les clés BOSS Wii U (onglet Clés & certificats)" % name)
    store_image(name, {"*": encrypt(plain)}, plain, source, internal)
    known = hashlib.md5(plain).hexdigest() in (KNOWN_PLAIN_MD5[name], BUNDLED_PLAIN_MD5[name])
    print("%s : importée (%s, %d octets%s)." % (name, internal, len(plain),
                                               ", version validée sur console" if known else ", version différente de celle validée sur console"))


def cmd_images_import(st, a):
    """Fichiers en clair (BFRES, comme sur la console) ou chiffrés pour la Wii U (« boss »)."""
    if not a.args:
        raise Error("fichier(s) attendu(s) : HapTexture.bfres, PanelTexture.bfres (en clair ou chiffrés)")
    for path in a.args:
        with open(path, "rb") as fh:
            data = fh.read(MAX_IMAGE + 1)
        label = os.path.basename(path)
        if len(data) > MAX_IMAGE:
            raise Error("%s : trop gros pour une image du Splatfest" % label)
        img = bfres_image(data)
        if img:
            import_plain(st, img[0], data, img[1], "fichier importé")
            continue
        if data[:4] != b"boss":
            raise Error("%s : ni image du Splatfest (BFRES Wii U HapTexture/PanelTexture), ni fichier SpotPass chiffré" % label)
        if has_keys():
            plain = decrypt(data)
            img = bfres_image(plain)
            if not img:
                raise Error("%s : une fois déchiffré, ce n'est pas une image du Splatfest" % label)
            store_image(img[0], {"*": data}, plain, "fichier chiffré importé", img[1])
            print("%s : importée (chiffrée, contenu contrôlé : %s)." % (img[0], img[1]))
        else:
            name = next((n for n in IMAGES if n.split("Texture")[0].lower() in label.lower()), None)
            if not name:
                raise Error("%s : sans les clés BOSS, le nom du fichier doit contenir « Hap » ou « Panel »" % label)
            store_image(name, {"*": data}, None, "fichier chiffré importé (contenu non contrôlé : pas de clés BOSS)")
            print("%s : importée (chiffrée, contenu NON contrôlé faute de clés BOSS)." % name)
    f = ensure_festival(st)
    if f:
        print("Tâche Splatfest publiée (DataId %d)." % f)
    warn_missing(st)


def wiiu_ip():
    try:
        with open(os.path.join(INSTALL_DIR, ".env")) as fh:
            return dict(re.findall(r"^(\w+)=(.*)$", fh.read(), re.M)).get("WIIU_IP", "").strip()
    except OSError:
        return ""


def cmd_images_ftp(st, a):
    """Images déjà reçues par une Wii U (stockage SpotPass, en clair), par FTPiiU."""
    ip = (a.args[0] if a.args else "") or wiiu_ip()
    if not re.fullmatch(r"\d{1,3}(\.\d{1,3}){3}", ip or ""):
        raise Error("IP de la Wii U attendue (ou WIIU_IP dans %s/.env)" % INSTALL_DIR)
    if not has_keys():
        raise Error("les images de la console sont en clair : les chiffrer demande les clés BOSS Wii U (onglet Clés & certificats)")
    try:
        ftp = ftplib.FTP()
        ftp.connect(ip, 21, timeout=15)
        ftp.login("pretendo", "pretendo")
    except (OSError, ftplib.Error) as e:
        raise Error("FTP vers %s impossible (%s) : FTPiiU est-il lancé sur la Wii U ?" % (ip, e))
    best, seen_storage = {}, False
    try:
        for region, (_, title) in REGIONS.items():
            for tmpl in CONSOLE_DIRS:
                d = tmpl.format(low=title[8:])
                try:
                    ftp.cwd(d)
                    names = ftp.nlst()
                except ftplib.Error:
                    continue
                seen_storage = True
                for n in names:
                    n = n.rsplit("/", 1)[-1]
                    if not re.fullmatch(r"[0-9a-fA-F]{8}", n):
                        continue
                    buf = io.BytesIO()

                    def sink(chunk, buf=buf):
                        buf.write(chunk)
                        if buf.tell() > MAX_IMAGE:
                            raise Error("trop gros")
                    try:
                        ftp.retrbinary("RETR " + n, sink)
                    except Error:
                        ftp.abort()
                        continue
                    data = buf.getvalue()
                    img = bfres_image(data)
                    if img and int(n, 16) > best.get(img[0], (-1,))[0]:
                        best[img[0]] = (int(n, 16), data, img[1], "%s %s" % (region, d.split("/")[1]))
        if not seen_storage:
            try:
                ftp.cwd("/storage_mlc")
                hint = "aucune donnée SpotPass de Splatoon sur cette console"
            except ftplib.Error:
                hint = "/storage_mlc inaccessible : autorisez l'accès aux fichiers système dans les réglages de FTPiiU (menu des plugins d'Aroma)"
            raise Error(hint)
    finally:
        try:
            ftp.quit()
        except (OSError, ftplib.Error):
            pass
    if not best:
        raise Error("aucune image du Splatfest sur cette console : elle doit les avoir déjà reçues par SpotPass "
                    "(Splatoon lancé une fois sur un serveur qui les sert), et ses données de Splatoon ne pas avoir été effacées")
    for name in IMAGES:
        if name in best:
            data_id, data, internal, where = best[name]
            import_plain(st, name, data, internal, "Wii U %s (DataId %d, %s)" % (ip, data_id, where))
        else:
            print("%s : absente de la console." % name, file=sys.stderr)
    f = ensure_festival(st)
    if f:
        print("Tâche Splatfest publiée (DataId %d)." % f)
    warn_missing(st)


COLOR = re.compile(r"^#[0-9a-fA-F]{6}$")


def clean_text(s, maxlen, what):
    s = re.sub(r"[\x00-\x1f\x7f]", "", (s or "")).strip()
    if len(s) > maxlen:
        raise Error("%s : %d caractères au plus" % (what, maxlen))
    return s


def cmd_images_make(st, a):
    """Fabrique les deux images : couleurs unies et textes, ou images fournies (PNG/JPEG aux tailles fixes)."""
    if not has_keys():
        raise Error("fabriquer les images demande les clés BOSS Wii U, pour les chiffrer (onglet Clés & certificats)")
    miss = sfi.missing_requirements()
    if miss:
        raise Error("fabrication indisponible, manque sur le serveur : %s (sudo apt install python3-pil fonts-dejavu-core)" % ", ".join(miss))
    title = clean_text(a.title, 40, "titre")
    teams = [clean_text(a.team_a, 24, "nom de l'équipe A"), clean_text(a.team_b, 24, "nom de l'équipe B")]
    colors = []
    for c, what in ((a.color_a, "couleur de l'équipe A"), (a.color_b, "couleur de l'équipe B")):
        if not COLOR.match(c or ""):
            raise Error("%s : #RRVVBB attendu" % what)
        colors.append(tuple(int(c[i:i + 2], 16) for i in (1, 3, 5)))
    if not all(teams) and not (a.panel and a.shirt_a and a.shirt_b):
        raise Error("noms des deux équipes attendus (ils sont écrits sur les images fabriquées)")
    try:
        made = sfi.make(title, teams[0], colors[0], teams[1], colors[1], a.panel, a.shirt_a, a.shirt_b)
    except sfi.ImageError as e:
        raise Error(str(e))
    params = {"title": title, "team_a": teams[0], "color_a": a.color_a.lower(), "team_b": teams[1],
              "color_b": a.color_b.lower(), "panel": "fournie" if a.panel else "dessinée",
              "shirt_a": "fournie" if a.shirt_a else "dessinée", "shirt_b": "fournie" if a.shirt_b else "dessinée"}
    for name in IMAGES:
        plain = made[name]
        img = bfres_image(plain)
        if not img or img[0] != name:
            raise Error("%s : fichier fabriqué invalide" % name)
        user = (name == "PanelTexture.bfres" and a.panel) or (name == "HapTexture.bfres" and (a.shirt_a or a.shirt_b))
        store_image(name, {"*": encrypt(plain)}, plain,
                    "fabriquée sur ce serveur (%s)" % ("à partir des images fournies" if user else "couleurs et textes"),
                    img[1], params)
        print("%s : fabriquée (%d octets)." % (name, len(plain)))
    f = ensure_festival(st)
    if f:
        print("Tâche Splatfest publiée (DataId %d)." % f)
    print("Images jamais essayées sur console : essayez d'abord avec un compte jetable (une image refusée peut effacer la sauvegarde de Splatoon).")


def images_status(st, keys=None):
    meta = images_meta()
    pub = {f["filename"]: f["data_id"] for f in st["published"].get("optdat2", {}).get("files", [])}
    out = {}
    for n in IMAGES:
        m = meta.get(n, {})
        out[n] = {"regions": [r for r in REGIONS if image_enc(n, r)], "source": m.get("source"),
                  "imported_at": m.get("imported_at"), "validated": m.get("validated"), "internal": m.get("internal"),
                  "data_id": pub.get(n), "made": m.get("made"),
                  "previews": [t[0] for t in sfi.SPECS[n][1] if os.path.exists(os.path.join(PREVIEW_DIR, t[0] + ".png"))]}
    keys = has_keys() if keys is None else keys
    miss = sfi.missing_requirements()
    return {"files": out, "ready": images_ready(st["regions"]), "served": all(n in pub for n in IMAGES),
            "wiiu_ip": wiiu_ip(), "keys": keys,
            "maker": {"ok": keys and not miss, "missing": (["clés BOSS Wii U"] if not keys else []) + miss,
                      "panel": [sfi.PANEL[1], sfi.PANEL[2]], "shirt": [sfi.SHIRT_SIZE, sfi.SHIRT_SIZE],
                      "formats": list(sfi.USER_FORMATS)}}


def cmd_images(st, a):
    act = a.action or "status"
    if act == "fetch":
        return cmd_images_fetch(st, a)
    if act == "import":
        return cmd_images_import(st, a)
    if act == "ftp":
        return cmd_images_ftp(st, a)
    if act == "make":
        return cmd_images_make(st, a)
    if act == "default":
        return cmd_images_default(st, a)
    if act != "status":
        raise Error("images status | fetch [--force] | default | import FICHIER… | ftp [IP] | make --team-a … --color-a … --team-b … --color-b …")
    s = images_status(st)
    if a.json:
        print(json.dumps(s, ensure_ascii=False))
        return
    for n, f in s["files"].items():
        if f["regions"]:
            print("%-19s %s ; régions %s ; servie : %s" % (n, f["source"] or "?", " ".join(f["regions"]),
                                                         "DataId %s" % f["data_id"] if f["data_id"] else "non"))
        else:
            print("%-19s ABSENTE" % n)
    mk = s["maker"]
    print("Fabrication des images : %s" % ("possible" if mk["ok"] else "indisponible, manque : " + ", ".join(mk["missing"])))
    warn_missing(st)


def publish_bundled_rotation(st):
    plain, enc = bundled("VSSetting.byaml")
    return publish(st, "schdat2", "VSSetting.byaml", enc, "livrée", plain, rotation_info(byaml.loads(plain), "fresh"))


def republish_rotation(st):
    """Même rotation (déjà chiffrée), sous un nouveau DataId : régions changées ou cdn incomplet."""
    cur = st["published"]["schdat2"]
    with open(CURRENT, "rb") as fh:
        plain = fh.read()
    with open(CURRENT_ENC, "rb") as fh:
        enc = fh.read()
    if hashlib.md5(enc).hexdigest() != cur.get("md5"):
        raise Error("copie de la rotation en service incohérente (%s)" % CURRENT_ENC)
    info = {k: cur[k] for k in ("start", "phases", "phase_hours", "mode") if k in cur}
    return publish(st, "schdat2", "VSSetting.byaml", enc, cur["source"], plain, info)


# ------------------------------------------------------------------------------------------ commandes
def parse_stages(text):
    if not text:
        return []
    out = []
    for part in text.split(","):
        part = part.strip()
        if not part:
            continue
        if not part.lstrip("-").isdigit():
            raise Error("numéro de stage attendu : %r" % part)
        out.append(int(part))
    if len(out) > 2 or any(s != -1 and not 0 <= s < 16 for s in out):
        raise Error("2 stages au plus, numérotés de 0 à 15 (-1 : au hasard)")
    return out


def first_override(regular, rule, gachi):
    """Créneau imposé (le premier) : contrôles des règles du jeu, puis vssetting.Phase."""
    forced = [s for s in regular + gachi if s != -1]
    if len(set(forced)) != len(forced):
        raise Error("un même stage ne peut pas servir deux fois dans le créneau")
    if rule and rule not in vssetting.GACHI_RULES:
        raise Error("mode pro inconnu : %s" % rule)
    real_gachi = [s for s in gachi if s != -1]
    if rule:
        bad = [s for s in real_gachi if s in vssetting.BANNED[rule]]
        if bad:
            raise Error("%s exclu en %s" % (", ".join(vssetting.STAGE_NAMES["fr"][s] for s in bad),
                                           vssetting.RULE_NAMES["fr"][rule]))
    elif real_gachi:
        allowed = [r for r in vssetting.GACHI_RULES if not set(real_gachi) & set(vssetting.BANNED[r])]
        rule = random.SystemRandom().choice(allowed)
    if not (regular or rule or gachi):
        return None
    return vssetting.Phase(0, regular, rule, gachi)


NO_OVERRIDE = argparse.Namespace(hours=None, regular=None, rule=None, gachi=None)


def cmd_new(st, a):
    if not has_keys():
        raise Error("clés BOSS Wii U absentes : importez boss_keys.bin (onglet Clés & certificats) pour générer une rotation")
    hours = a.hours or st["phase_hours"]
    if hours not in PHASE_HOURS:
        raise Error("durée de créneau : %s heures" % "/".join(map(str, PHASE_HOURS)))
    ov = first_override(parse_stages(a.regular), a.rule, parse_stages(a.gachi))
    now = now_utc()
    overrides = {now.replace(minute=0, second=0, microsecond=0): ov} if ov else None
    doc = vssetting.generate(srp_base.default_base(), phase_hours=hours, days=DAYS, fresh=True,
                             overrides=overrides, now=now)
    st["phase_hours"] = hours
    data_id = publish_rotation(st, doc, "fresh")
    ensure_festival(st)
    print("Nouvelle rotation publiée (DataId %d), créneaux de %d h à partir de %s UTC." % (data_id, hours, doc["DateTime"][11:16]))
    print("Les consoles la reçoivent au prochain lancement de Splatoon.")
    print(vssetting.describe(doc, count=3, tz=local_tz()))


def cmd_renew(st, a):
    """Chaque nuit : prolonge la rotation sans changer les créneaux déjà annoncés."""
    if not has_keys():
        print("Rotation livrée (sans clés BOSS) : pas de renouvellement.")
        return
    src = st["published"].get("schdat2", {}).get("source")
    if src != "générée" or not os.path.exists(CURRENT):
        return cmd_new(st, NO_OVERRIDE)
    cur = byaml.load(CURRENT)
    if now_utc() >= vssetting.timeline(cur)[-1][0]:
        # déjà sur le dernier créneau (10 ans) : le prolonger repartirait de son début, dans le passé
        return cmd_new(st, NO_OVERRIDE)
    doc = vssetting.generate(cur, phase_hours=st["phase_hours"], days=DAYS, fresh=False)
    data_id = publish_rotation(st, doc, "extend")
    ensure_festival(st)
    end = vssetting.timeline(doc)[-1][0]
    print("Rotation prolongée (DataId %d) jusqu'au %s." % (data_id, end.astimezone(local_tz()).strftime("%d/%m/%Y %H:%M")))


def cmd_apply(st, a):
    """Installation, démarrage, import des clés : tâches présentes et à jour."""
    os.makedirs(CDN, exist_ok=True)
    cur = st["published"].get("schdat2", {})
    # clés présentes et rotation pas encore générée (installation, import des clés) : rotation neuve
    if cur.get("source") != "générée" and has_keys():
        try:
            return cmd_new(st, NO_OVERRIDE)
        except Error as e:
            print("%s : rotation livrée en attendant" % e)
            cur = st["published"].get("schdat2", {})
    if cur.get("source") == "livrée" and byaml.loads(bundled("VSSetting.byaml")[0])["DateTime"] > cur.get("start", ""):
        # rotation livrée plus récente (mise à jour de Pretendo LAN) : l'ancienne serait figée en fin de planning
        print("Rotation livrée plus récente publiée (DataId %d)." % publish_bundled_rotation(st))
    elif not up_to_date(st, "schdat2"):
        if cur and os.path.exists(CURRENT_ENC):
            data_id = republish_rotation(st)
        else:
            data_id = publish_bundled_rotation(st)
        print("Rotation publiée (DataId %d, %s)." % (data_id, st["published"]["schdat2"]["source"]))
    # aucune image disponible pour une région active : celles livrées avec Pretendo LAN
    _, missing = festival_items(st)
    if missing:
        done = use_bundled_images(missing)
        if done:
            print("Images du Splatfest absentes (%s) : images livrées avec Pretendo LAN mises en service." % ", ".join(done))
    f = ensure_festival(st)
    if f:
        print("Tâche Splatfest publiée (DataId %d)." % f)
    print("Splatoon : rotation %s, régions %s." % (st["published"]["schdat2"]["source"], ", ".join(st["regions"])))
    warn_missing(st)


def cmd_republish(st, a):
    """Mêmes fichiers (rotation et Splatfest) sous de nouveaux DataId, plus grands que tous ceux déjà servis.
    Un compte qui a joué sur un autre serveur, ayant publié plus récemment, garde ses fichiers : la console
    ne prend pas un DataId plus petit. Si ceux-ci ne vont pas avec ce serveur : ni annonce, ni salons."""
    os.makedirs(CDN, exist_ok=True)
    cur = st["published"].get("schdat2", {})
    if cur and os.path.exists(CURRENT_ENC):
        r = republish_rotation(st)
    else:
        r = publish_bundled_rotation(st)
    items, missing = festival_items(st)
    f = publish_festival(st, items, missing)
    print("Rotation republiée (DataId %d), Splatfest republié (DataId %d à %d)." % (r, f, f + len(items) - 1))
    print("Les consoles les prennent au prochain lancement de Splatoon.")
    warn_missing(st)


def cmd_regions(st, a):
    if not a.regions:
        print(" ".join(st["regions"]))
        return
    regs = [r.upper() for r in a.regions]
    bad = [r for r in regs if r not in REGIONS]
    if bad or not regs:
        raise Error("régions possibles : %s" % " ".join(REGIONS))
    st["regions"] = [r for r in REGIONS if r in regs]
    save_state(st)
    cmd_apply(st, a)


def local_tz():
    return dt.datetime.now().astimezone().tzinfo


def status(st):
    keys = has_keys()
    pub = st["published"].get("schdat2", {})
    out = {"keys": keys, "regions": st["regions"], "all_regions": list(REGIONS), "phase_hours": st["phase_hours"],
           "phase_choices": list(PHASE_HOURS), "rotation": None, "festival": st["published"].get("optdat2"),
           "festival_images": images_status(st, keys),
           "stages": vssetting.STAGE_NAMES["fr"], "rules": vssetting.RULE_NAMES["fr"], "banned": vssetting.BANNED}
    if pub and os.path.exists(CURRENT):
        doc = byaml.load(CURRENT)
        tl = vssetting.timeline(doc)
        now = now_utc()
        i = vssetting.current_index(doc, now)
        slots = []
        for start, ph in tl[(i or 0):(i or 0) + 12]:
            failsafe = ph.length >= vssetting.FAILSAFE_HOURS
            slots.append({"start": vssetting.format_time(start), "hours": None if failsafe else ph.length,
                          "regular": ph.regular, "rule": ph.gachi_rule, "gachi": ph.gachi,
                          "current": start <= now < start + dt.timedelta(hours=ph.length)})
        frozen_from = tl[-1][0]
        out["rotation"] = {k: pub.get(k) for k in ("source", "data_id", "published_at", "mode", "md5")}
        out["rotation"].update(start=doc["DateTime"], slots=slots, frozen_from=vssetting.format_time(frozen_from),
                               frozen=now >= frozen_from, phase_hours=doc.get("ByamlInfo", {}).get("PhaseLength"))
    return out


def cmd_status(st, a):
    s = status(st)
    if a.json:
        print(json.dumps(s, ensure_ascii=False))
        return
    print("Clés BOSS Wii U : %s" % ("présentes (rotation neuve, renouvelée chaque nuit)" if s["keys"] else "absentes (rotation livrée)"))
    print("Régions servies : %s" % " ".join(s["regions"]))
    im = s["festival_images"]
    print("Images du Splatfest : %s" % ("servies" if im["served"] and im["ready"] else
                                        "ABSENTES ou incomplètes (sudo pretendo rotation images)"))
    r = s["rotation"]
    if not r:
        print("Aucune rotation publiée : sudo pretendo rotation apply")
        return
    tz = local_tz()
    frozen = vssetting.parse_time(r["frozen_from"]).astimezone(tz).strftime("%d/%m/%Y %H:%M")
    print("Rotation %s, DataId %s, publiée le %s UTC" % (r["source"], r["data_id"], (r["published_at"] or "?").replace("T", " ")[:16]))
    print(("!!! Figée depuis le %s (dernier créneau de 10 ans)" if r["frozen"] else "Planning jusqu'au %s, puis dernier créneau figé") % frozen)
    print(vssetting.describe(byaml.load(CURRENT), count=4, tz=tz))


def main():
    ap = argparse.ArgumentParser(prog="pretendo rotation", description="Rotation des stages de Splatoon (SpotPass)")
    sub = ap.add_subparsers(dest="cmd")
    s = sub.add_parser("status")
    s.add_argument("--json", action="store_true")
    sub.add_parser("apply")
    sub.add_parser("renew")
    sub.add_parser("republish")
    n = sub.add_parser("new")
    n.add_argument("--hours", type=int)
    n.add_argument("--regular", help="stages imposés en Match classique au premier créneau, ex. 4,8 (-1 : au hasard)")
    n.add_argument("--rule", help="mode pro imposé au premier créneau : cVar, cVlf ou cVgl")
    n.add_argument("--gachi", help="stages imposés en Match pro au premier créneau")
    r = sub.add_parser("regions")
    r.add_argument("regions", nargs="*")
    i = sub.add_parser("images", help="images du Splatfest (obligatoires) : status, fetch, import FICHIER…, ftp [IP]")
    i.add_argument("action", nargs="?", choices=["status", "fetch", "import", "ftp", "make", "default"])
    i.add_argument("args", nargs="*")
    i.add_argument("--force", action="store_true", help="fetch : récupérer même si déjà présentes")
    i.add_argument("--json", action="store_true")
    for opt, h in (("--title", "make : titre du panneau (facultatif)"), ("--team-a", "make : nom de l'équipe A (gauche)"),
                   ("--color-a", "make : couleur #RRVVBB de l'équipe A"), ("--team-b", "make : nom de l'équipe B (droite)"),
                   ("--color-b", "make : couleur #RRVVBB de l'équipe B"),
                   ("--panel", "make : panneau fourni, PNG ou JPEG 960x540"),
                   ("--shirt-a", "make : t-shirt A fourni, PNG ou JPEG 512x512"),
                   ("--shirt-b", "make : t-shirt B fourni, PNG ou JPEG 512x512")):
        i.add_argument(opt, help=h)
    a = ap.parse_args()
    st = load_state()
    try:
        {"status": cmd_status, "apply": cmd_apply, "renew": cmd_renew, "republish": cmd_republish, "new": cmd_new,
         "regions": cmd_regions, "images": cmd_images, None: cmd_status}[a.cmd](st, a if a.cmd else argparse.Namespace(json=False))
    except (Error, vssetting.RotationError, OSError, ftplib.Error) as e:
        print("ERREUR : %s" % e, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
