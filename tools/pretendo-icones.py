#!/usr/bin/env python3
"""Pretendo LAN : icônes des communautés Miiverse (place Wara Wara du menu Wii U, applications Miiverse).

Les icônes sont celles des jeux eux-mêmes : chaque titre installé sur une Wii U (jeu, ou mise à jour d'un jeu
sur disque) garde la sienne en clair dans meta/iconTex.tga (TGA 128x128, 32 bits). Aucune clé n'est nécessaire.
La lecture par FTP prend, dans l'ordre : les titres installés, les sauvegardes, le cache d'icônes du menu Wii U
(titres effacés, jeux sur disque, téléchargements de l'eShop), puis la place Wara Wara reçue par la console.
Elles sont gardées dans <installation>/config/icones-titres/<Title ID>.tga (compris dans les sauvegardes), puis
posées sur les communautés dont un Title ID correspond, au format de Miiverse : TGA 128x128 32 bits, origine en
bas à gauche, compressé zlib, en base64 (comme les icônes envoyées par l'administration de Juxtaposition).

Usage : pretendo icones [status]          icônes gardées et communautés sans icône
        pretendo icones ftp IP [--apply]  récupère les icônes d'une Wii U (FTPiiU, lecture seule)
        pretendo icones import FICHIER…   ajoute des iconTex.tga nommés <Title ID>.tga
        pretendo icones apply [--force]   pose les icônes sur les communautés (--force : remplace les existantes)
"""
import base64, ftplib, json, os, re, shutil, subprocess, sys, zlib

INSTALL_DIR = os.environ.get("PRETENDO_DIR") or "/opt/pretendo"
STORE = os.path.join(INSTALL_DIR, "config", "icones-titres")
KINDS = ("00050000", "0005000E")   # jeu, mise à jour (même identifiant bas)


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


def cmd_apply(force, quiet=False):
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
    if changed:
        # la place Wara Wara est gardée une heure en mémoire par le serveur Miiverse : on la recalcule
        subprocess.run(["docker", "compose", "restart", "miiverse-api"], cwd=INSTALL_DIR, capture_output=True, timeout=120)
    if not quiet or changed:
        print(f"Icônes posées : {changed}" + (" (serveur Miiverse redémarré)" if changed else ""))


def main(argv):
    cmd = argv[0] if argv else "status"
    if cmd == "status":
        cmd_status()
    elif cmd == "ftp" and len(argv) >= 2:
        cmd_ftp(argv[1], "--apply" in argv[2:])
    elif cmd == "import" and len(argv) >= 2:
        cmd_import(argv[1:])
    elif cmd == "apply":
        cmd_apply("--force" in argv[1:], "--quiet" in argv[1:])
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
