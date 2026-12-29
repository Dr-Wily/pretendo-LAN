#!/usr/bin/env python3
"""Pretendo LAN : icônes des communautés Miiverse (place Wara Wara du menu Wii U, applications Miiverse).

Les icônes sont celles des jeux eux-mêmes : chaque titre installé sur une Wii U (jeu, ou mise à jour d'un jeu
sur disque) garde la sienne en clair dans meta/iconTex.tga (TGA 128x128, 32 bits). Aucune clé n'est nécessaire.
La lecture par FTP prend, dans l'ordre : les titres installés, les sauvegardes, le cache d'icônes du menu Wii U
(titres effacés, jeux sur disque, téléchargements de l'eShop), puis la place Wara Wara reçue par la console.
Elles sont gardées dans <installation>/config/icones-titres/<Title ID>.tga (compris dans les sauvegardes), puis
posées sur les communautés dont un Title ID correspond, au format de Miiverse : TGA 128x128 32 bits, origine en
bas à gauche, compressé zlib, en base64 (comme les icônes envoyées par l'administration de Juxtaposition).

L'application Miiverse, elle, n'utilise pas cette icône : elle demande des fichiers PNG au serveur d'images
(icons/<numéro>/<taille>.png et le bandeau headers/<numéro>/WiiU.png ou 3DS.png). Ils sont fabriqués ici à partir de
l'icône de la communauté (ou de ses initiales si elle n'en a pas) et déposés dans MinIO. Les images envoyées par
l'administration de Juxtaposition ne sont jamais remplacées.

Usage : pretendo icones [status]          icônes gardées et communautés sans icône
        pretendo icones ftp IP [--apply]  récupère les icônes d'une Wii U (FTPiiU, lecture seule)
        pretendo icones import FICHIER…   ajoute des iconTex.tga nommés <Title ID>.tga
        pretendo icones apply [--force]   pose les icônes sur les communautés (--force : remplace les existantes)
                                          et dépose les images de l'application Miiverse
"""
import base64, ftplib, hashlib, io, json, os, re, shutil, subprocess, sys, tempfile, zlib

INSTALL_DIR = os.environ.get("PRETENDO_DIR") or "/opt/pretendo"
STORE = os.path.join(INSTALL_DIR, "config", "icones-titres")
KINDS = ("00050000", "0005000E")   # jeu, mise à jour (même identifiant bas)
PUBLISHED = os.path.join(STORE, ".images-appli.json")   # numéro de communauté -> empreinte de l'image déposée
IMAGES_VERSION = "1"   # à augmenter si le dessin des images change : elles sont alors refaites
ICON_SIZES = (32, 48, 64, 96, 128)
FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"


class Error(Exception):
    pass


def mongo(script):
    p = subprocess.run(["docker", "compose", "exec", "-T", "mongodb", "mongosh", "--quiet", "pretendo_miiverse"],
                       cwd=INSTALL_DIR, input=script, capture_output=True, text=True, timeout=120)
    if p.returncode != 0:
        raise Error("MongoDB : " + (p.stderr or p.stdout).strip()[-300:])
    return p.stdout


def communities():
    out = mongo('db.communities.find({type: 0, parent: null}, {community_id: 1, name: 1, title_id: 1, platform_id: 1, '
                'icon: 1, _id: 0}).forEach(c => print(JSON.stringify({id: c.community_id, name: c.name, '
                'tids: c.title_id || [], pf: c.platform_id || 0, icon: (c.icon || "").length})))')
    # une ligne peut commencer par un reste d'affichage de mongosh : on garde l'objet JSON qu'elle contient
    return [json.loads(m.group(0)) for m in (re.search(r"\{.*\}", l) for l in out.splitlines()) if m]


def check_tga(data):
    """TGA 128x128 32 bits non compressé ; retourné en origine bas-gauche si besoin."""
    if len(data) < 18:
        raise Error("fichier trop court")
    idlen, cmtype, itype = data[0], data[1], data[2]
    w, h, bpp, desc = int.from_bytes(data[12:14], "little"), int.from_bytes(data[14:16], "little"), data[16], data[17]
    if itype != 2 or cmtype != 0 or (w, h) != (128, 128) or bpp != 32:
        raise Error(f"format inattendu (type {itype}, {w}x{h}, {bpp} bits) : il faut un iconTex.tga de Wii U")
    start = 18 + idlen
    pixels = data[start:start + 128 * 128 * 4]
    if len(pixels) != 128 * 128 * 4:
        raise Error("image incomplète")
    if desc & 0x20:   # origine en haut : lignes retournées
        rows = [pixels[i:i + 512] for i in range(0, len(pixels), 512)]
        pixels = b"".join(reversed(rows))
    header = bytes(12) + (128).to_bytes(2, "little") + (128).to_bytes(2, "little") + bytes([32, 0x08])
    header = bytes([0, 0, 2]) + header[3:]
    return header + pixels


def miiverse_icon(path):
    with open(path, "rb") as f:
        return base64.b64encode(zlib.compress(check_tga(f.read()), 6)).decode()


def stored():
    if not os.path.isdir(STORE):
        return {}
    res = {}
    for n in os.listdir(STORE):
        m = re.fullmatch(r"([0-9A-Fa-f]{16})\.tga", n)
        if m:
            res[m.group(1).upper()] = os.path.join(STORE, n)
    return res


def icon_for(tids, icons):
    for tid in tids:
        try:
            low = f"{int(tid):016X}"[8:]
        except ValueError:
            continue
        for kind in KINDS:
            if kind + low in icons:
                return icons[kind + low]
    return None


def cmd_status():
    icons = stored()
    print(f"Icônes gardées : {len(icons)} ({STORE})")
    for c in communities():
        if c["pf"] != 0:
            continue
        src = icon_for(c["tids"], icons)
        state = "icône posée" if c["icon"] else ("icône disponible (pretendo icones apply)" if src else "aucune icône")
        print(f"  {c['id']:>9}  {c['name'][:40]:<40}  {state}")


def cmd_ftp(ip, apply_after):
    os.makedirs(STORE, exist_ok=True)
    ftp = ftplib.FTP()
    try:
        ftp.connect(ip, 21, timeout=20)
        ftp.login()
    except ftplib.all_errors as e:
        raise Error(f"FTP {ip} injoignable ({e}) : FTPiiU (Aroma) actif sur la console ?")

    def ls(path):
        try:
            return [n.rsplit("/", 1)[-1] for n in ftp.nlst(path)]
        except ftplib.all_errors:
            return []

    # titres installés (jeu, mise à jour), puis sauvegardes : une sauvegarde garde aussi l'icône de son jeu, même
    # joué sur disque sans mise à jour installée (rangée comme celle du jeu, sans remplacer une icône déjà lue)
    places = []
    for store in ("storage_mlc", "storage_usb"):
        for kind in KINDS:
            places += [(f"/{store}/usr/title/{kind.lower()}/{t}/meta", kind + t.upper(), False)
                       for t in ls(f"/{store}/usr/title/{kind.lower()}")]
        places += [(f"/{store}/usr/save/00050000/{t}/meta", "00050000" + t.upper(), True)
                   for t in ls(f"/{store}/usr/save/00050000")]
    n = 0
    seen = set()

    def keep(name, data, origin):
        """Range une icône lue ; une source secondaire ne remplace pas une icône déjà gardée."""
        nonlocal n
        dest = os.path.join(STORE, name + ".tga")
        if name in seen or (origin != "titre" and os.path.exists(dest)):
            return
        try:
            check_tga(data)
        except Error as e:
            print(f"  {name} ({origin}) : ignorée ({e})")
            return
        tmp = os.path.join(STORE, ".tmp.tga")
        with open(tmp, "wb") as f:
            f.write(data)
        os.replace(tmp, dest)
        seen.add(name)
        n += 1

    def get(path):
        buf = bytearray()
        try:
            ftp.retrbinary(f"RETR {path}", buf.extend)
        except ftplib.all_errors:
            return None
        return bytes(buf)

    for meta, name, from_save in places:
        if not re.fullmatch(r"[0-9A-F]{16}", name) or name in seen:
            continue
        if from_save and os.path.exists(os.path.join(STORE, name + ".tga")):
            continue
        if "iconTex.tga" not in ls(meta):
            continue
        data = get(f"{meta}/iconTex.tga")
        if data:
            keep(name, data, "sauvegarde" if from_save else "titre")

    # cache d'icônes du menu Wii U : il garde aussi les titres effacés, les jeux sur disque et les logiciels
    # téléchargés de l'eShop. Entrées de 73 824 octets : Title ID à +4, iconTex.tga (65 580 octets) à +8 244.
    db = get("/storage_mlc/usr/save/00050010/10040200/user/common/BaristaIconDataBase.dat") or b""
    tga_head = bytes([0, 0, 2]) + bytes(9) + (128).to_bytes(2, "little") * 2 + bytes([32])
    for m in re.finditer(re.escape(tga_head), db):
        p = m.start()
        if p < 8240:
            continue
        tid = db[p - 8240:p - 8232].hex().upper()
        if tid[:8] in ("00050000", "00050002", "0005000E", "00050010", "00050030"):
            keep(tid, db[p:p + 65580], "menu")

    # place Wara Wara reçue par la console (déjà au format de Miiverse) : icônes des communautés, en dernier recours
    for u in ls("/storage_mlc/usr/boss/00050010/10040200/user"):
        raw = get(f"/storage_mlc/usr/boss/00050010/10040200/user/{u}/oltopic/rawcontent.dat")
        for t in re.findall(rb"<topic>(.*?)</topic>", raw or b"", re.S):
            icon = re.search(rb"<icon>\s*([A-Za-z0-9+/=\s]+?)\s*</icon>", t)
            if not icon:
                continue
            try:
                data = zlib.decompress(base64.b64decode(icon.group(1)))
            except (ValueError, zlib.error):
                continue
            for tid in dict.fromkeys(re.findall(rb"<title_id>(\d+)</title_id>", t)):
                name = f"{int(tid):016X}"
                if name[:8] == "00050000":
                    keep(name, data, "place")
    ftp.quit()
    print(f"{n} icône(s) récupérée(s) de {ip} dans {STORE}")
    if apply_after:
        cmd_apply(False)


def cmd_import(files):
    os.makedirs(STORE, exist_ok=True)
    for p in files:
        m = re.search(r"([0-9A-Fa-f]{16})", os.path.basename(p))
        if not m:
            raise Error(f"{p} : nommer le fichier d'après le Title ID (ex. 0005000010176A00.tga)")
        with open(p, "rb") as f:
            check_tga(f.read())
        dest = os.path.join(STORE, m.group(1).upper() + ".tga")
        if os.path.abspath(p) != os.path.abspath(dest):
            shutil.copyfile(p, dest)
        print(f"  {m.group(1).upper()} : importée")


def icon_image(b64, name):
    """Icône 128x128 de la communauté ; sans icône lisible, une tuile avec les initiales du nom."""
    from PIL import Image, ImageDraw, ImageFont
    try:
        raw = zlib.decompress(base64.b64decode(re.sub(r"[^A-Za-z0-9+/]", "", b64) + "==="))
        img = Image.open(io.BytesIO(raw))
        img = img.convert("RGBA")
        if img.getchannel("A").getextrema()[1] == 0:   # transparence inutilisée par certains jeux
            img.putalpha(255)
        return img.resize((128, 128), Image.LANCZOS) if img.size != (128, 128) else img
    except (ValueError, OSError, zlib.error):
        pass
    hue = int(hashlib.sha256(name.encode()).hexdigest(), 16) % 360
    img = Image.new("RGBA", (128, 128), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    draw.rounded_rectangle((0, 0, 127, 127), 18, fill=f"hsl({hue},45%,42%)")
    words = re.findall(r"\w+", name) or ["?"]
    draw.text((64, 64), "".join(w[0] for w in words[:2]).upper(), font=ImageFont.truetype(FONT, 54), fill="white", anchor="mm")
    return img


def banner(icon, w, h):
    """Bandeau : l'icône agrandie et floutée, assombrie vers le bas (le nom y est écrit en blanc)."""
    from PIL import Image, ImageFilter
    base = Image.new("RGB", icon.size, "white")
    base.paste(icon, (0, 0), icon)
    side = max(w, h)
    img = base.resize((side, side), Image.BICUBIC).crop((0, (side - h) // 2, side, (side - h) // 2 + h))
    img = img.filter(ImageFilter.GaussianBlur(side // 24))
    shade = Image.linear_gradient("L").resize((w, h)).point(lambda v: 40 + v * 90 // 255)
    img.paste(Image.new("RGB", (w, h), "black"), (0, 0), shade)
    return img


def minio(args, script):
    p = subprocess.run(["docker", "compose", "exec", "-T", "minio", "sh", "-c",
                        'mc alias set local http://127.0.0.1:9000 "$MINIO_ROOT_USER" "$MINIO_ROOT_PASSWORD" >/dev/null && ' + script,
                        "sh"] + args, cwd=INSTALL_DIR, capture_output=True, text=True, timeout=120)
    if p.returncode != 0:
        raise Error("MinIO : " + (p.stderr or p.stdout).strip()[-300:])
    return p.stdout


def publish(force=False, quiet=False):
    """Dépose les images de l'application Miiverse qui manquent ou qui ont changé."""
    try:
        import PIL  # noqa: F401
        if not os.path.exists(FONT):
            raise ImportError
    except ImportError:
        print("Images de l'application Miiverse : non fabriquées (sudo apt install python3-pil fonts-dejavu-core)")
        return
    out = mongo('db.communities.find({parent: null}, {olive_community_id: 1, name: 1, icon: 1, icon_paths: 1, wup_header: 1, '
                'ctr_header: 1, _id: 0}).forEach(c => print(JSON.stringify({id: c.olive_community_id, name: c.name || "", '
                'icon: c.icon || "", ai: !!c.icon_paths, aw: !!c.wup_header, ac: !!c.ctr_header})))')
    todo = [json.loads(m.group(0)) for m in (re.search(r"\{.*\}", l) for l in out.splitlines()) if m]
    present = set()
    for l in minio([], "mc ls --json --recursive local/pn-cdn/icons/; mc ls --json --recursive local/pn-cdn/headers/; true").splitlines():
        try:
            present.add(json.loads(l).get("key", ""))   # chemin relatif au dossier demandé : <numéro>/<fichier>
        except ValueError:
            pass
    try:
        with open(PUBLISHED, encoding="utf-8") as f:
            done = json.load(f)
    except (OSError, ValueError):
        done = {}
    changed = []
    with tempfile.TemporaryDirectory(prefix="pretendo-icones-") as tmp:
        for c in todo:
            cid = str(c["id"])
            if not cid.isdigit():
                continue
            files = {} if c["ai"] else {f"icons/{cid}/{s}.png": s for s in ICON_SIZES}
            if not c["aw"]:
                files[f"headers/{cid}/WiiU.png"] = (1280, 180)
            if not c["ac"]:
                files[f"headers/{cid}/3DS.png"] = (400, 220)
            mark = hashlib.sha256("\0".join((IMAGES_VERSION, c["icon"] or c["name"])).encode()).hexdigest()
            there = {f for f in files if f.split("/", 1)[1] in present}
            if cid not in done and not force:   # image déposée par quelqu'un d'autre : gardée
                files = {f: s for f, s in files.items() if f not in there}
            elif done.get(cid) == mark and len(there) == len(files) and not force:
                continue
            if not files:
                continue
            icon = icon_image(c["icon"], c["name"])
            for f, size in files.items():
                dest = os.path.join(tmp, "images", f)
                os.makedirs(os.path.dirname(dest), exist_ok=True)
                if isinstance(size, tuple):
                    banner(icon, *size).save(dest)
                else:
                    icon.resize((size, size), 1).save(dest, optimize=True)   # 1 : LANCZOS
            done[cid] = mark
            changed.append(c["name"])
        if changed:
            box = "/tmp/" + os.path.basename(tmp)
            p = subprocess.run(["docker", "compose", "cp", os.path.join(tmp, "images"), "minio:" + box],
                               cwd=INSTALL_DIR, capture_output=True, text=True, timeout=120)
            if p.returncode != 0:
                raise Error("copie vers MinIO : " + p.stderr.strip()[-300:])
            minio([box], 'mc cp --quiet --recursive "$1/" local/pn-cdn/ >/dev/null; r=$?; rm -rf "$1"; exit $r')
            os.makedirs(STORE, exist_ok=True)
            with open(PUBLISHED + ".tmp", "w", encoding="utf-8") as f:
                json.dump(done, f, indent=1)
            os.replace(PUBLISHED + ".tmp", PUBLISHED)
    if changed or not quiet:
        print(f"Images de l'application Miiverse déposées : {len(changed)}" + (" (" + ", ".join(changed) + ")" if changed else ""))


def cmd_apply(force, quiet=False, restart=True):
    icons = stored()
    changed = 0
    for c in communities():
        if c["pf"] != 0 or (c["icon"] and not force):
            continue
        src = icon_for(c["tids"], icons)
        if not src:
            continue
        b64 = miiverse_icon(src)
        mongo("db.communities.updateOne({type: 0, community_id: %s}, {$set: {icon: %s}})" % (json.dumps(c["id"]), json.dumps(b64)))
        changed += 1
        if not quiet:
            print(f"  {c['name']} : icône posée ({os.path.basename(src)})")
    if changed and restart:
        # la place Wara Wara est gardée une heure en mémoire par le serveur Miiverse : on la recalcule
        subprocess.run(["docker", "compose", "restart", "miiverse-api"], cwd=INSTALL_DIR, capture_output=True, timeout=120)
    if not quiet or changed:
        print(f"Icônes posées : {changed}" + (" (serveur Miiverse redémarré)" if changed and restart else ""))
    publish(force, quiet)


def main(argv):
    cmd = argv[0] if argv else "status"
    if cmd == "status":
        cmd_status()
    elif cmd == "ftp" and len(argv) >= 2:
        cmd_ftp(argv[1], "--apply" in argv[2:])
    elif cmd == "import" and len(argv) >= 2:
        cmd_import(argv[1:])
    elif cmd == "apply":
        cmd_apply("--force" in argv[1:], "--quiet" in argv[1:], "--no-restart" not in argv[1:])
    else:
        print(__doc__.split("Usage : ", 1)[1].replace("        pretendo", "  pretendo"))
        return 2
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv[1:]))
    except Error as e:
        print("ERREUR : " + str(e), file=sys.stderr)
        sys.exit(1)
