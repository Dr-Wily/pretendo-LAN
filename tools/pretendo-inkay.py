#!/usr/bin/env python3
"""Pretendo LAN : Inkay de ce serveur, pour les Wii U avec Aroma.

Inkay remplace les noms de Nintendo par ceux de Pretendo et contient le certificat (CA) accepté par l'application
Miiverse et les paramètres du compte. Chaque serveur a son propre CA, donc son propre Inkay : il est compilé ici depuis
repos/Inkay (copie de sources/), avec le CA de ce serveur à la place de celui de Pretendo.

Depuis Inkay 3, il y a deux fichiers, à mettre à jour ensemble :
  modules/Inkay-pretendo.wms   le module, qui contient le CA
  plugins/Inkay-pretendo.wps   le plugin (réglages dans le menu d'Aroma)
Ils sont rangés dans <installation>/inkay/, avec l'arborescence de la carte SD, et dans un zip.

Les réglages (textes affichés, langue, domaine, certificat) se changent dans l'onglet Inkay de l'interface web. Ils sont
gardés dans <installation>/config/inkay/reglages.json ; une valeur vide veut dire « celle du serveur ».

Usage : pretendo inkay                  compile, puis envoie à la Wii U de .env (WIIU_IP) si elle est renseignée
        pretendo inkay status           version compilée, et si elle correspond au serveur et aux réglages
        pretendo inkay compiler         compile seulement
        pretendo inkay envoyer [IP…]    envoie par FTP les fichiers déjà compilés (FTPiiU lancé sur la Wii U)
                                        (--forcer : même si la version d'Aroma n'est pas reconnue)
        pretendo inkay reglages [-]     affiche les réglages (JSON) ; « - » : les remplace par ceux lus sur l'entrée
"""
import fcntl, ftplib, hashlib, io, json, os, re, shutil, struct, subprocess, sys, tempfile, time, zipfile, zlib

INSTALL_DIR = os.environ.get("PRETENDO_DIR") or "/opt/pretendo"
BRICK = os.path.join(INSTALL_DIR, "repos", "Inkay")
CA = os.path.join(INSTALL_DIR, "certs", "mitmproxy-ca-cert.pem")
OUT = os.path.join(INSTALL_DIR, "inkay")
INFO = os.path.join(OUT, "version.json")
ZIP = os.path.join(OUT, "inkay-carte-sd.zip")
AROMA = "wiiu/environments/aroma"
FILES = ("modules/Inkay-pretendo.wms", "plugins/Inkay-pretendo.wps")
IMAGE = "pretendo-lan-inkay-build"   # étiquette : empreinte du Dockerfile ; gardée, pour recompiler sans Internet
CONF = os.path.join(INSTALL_DIR, "config", "inkay")
SETTINGS, SENT, TASK, LOCK = (os.path.join(CONF, n) for n in ("reglages.json", "envois.json", "tache.json", "verrou"))
DOMAIN = "pretendo.cc"   # seul domaine auquel ce serveur répond
DOMAIN_MAX = 12          # longueur de nintendo.net : au-delà, l'adresse déborderait dans la mémoire de la console
DEFAULTS = {"reseau": "Pretendo Network", "message": "", "plugin": "Inkay", "langue": 13, "afficher": True, "domaine": "", "ca": ""}
LENGTHS = {"reseau": (1, 40), "message": (0, 80), "plugin": (1, 30)}
LANGUAGES = {13: "Celle de la console", 2: "Français", 1: "Anglais", 3: "Allemand", 5: "Espagnol", 4: "Italien", 8: "Néerlandais",
             9: "Portugais", 10: "Russe", 0: "Japonais", 7: "Coréen", 6: "Chinois simplifié", 11: "Chinois traditionnel"}
# Inkay 3.1 est fait pour les interfaces WUPS 0.9.1 et WUMS 0.3.6, comprises par Aroma depuis le 19/04/2026 (PluginBackend
# 0.4.0). Un Aroma plus ancien refuserait de le charger, et la console repartirait chez Nintendo.
AROMA_MIN = (0, 4, 0)
AROMA_DATE = "avril 2026"


class Error(Exception):
    pass


def sha(data):
    return hashlib.sha256(data).hexdigest()


def read(path):
    with open(path, "rb") as f:
        return f.read()


def source_id():
    """Version du code d'Inkay : change quand la brique est mise à jour."""
    p = subprocess.run(["git", "-C", BRICK, "rev-parse", "HEAD^{tree}"], capture_output=True, text=True)
    return p.stdout.strip() if p.returncode == 0 else ""


def load(path, default):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return default


def store(path, value):
    os.makedirs(CONF, exist_ok=True)
    with open(path + ".tmp", "w", encoding="utf-8") as f:
        json.dump(value, f, ensure_ascii=False, indent=1)
    os.replace(path + ".tmp", path)


def settings():
    saved = load(SETTINGS, {})
    return {k: saved.get(k, v) for k, v in DEFAULTS.items()}


def settings_id(cfg):
    return "" if cfg == DEFAULTS else sha(json.dumps(cfg, sort_keys=True).encode())


def fingerprint(pem):
    p = subprocess.run(["openssl", "x509", "-noout", "-fingerprint", "-sha256"], input=pem, capture_output=True, text=True)
    return p.stdout.strip().split("=", 1)[-1] if p.returncode == 0 else ""


def check_settings(new):
    """Réglages vérifiés ; une valeur égale à celle du serveur est rangée vide."""
    if not isinstance(new, dict) or set(new) - set(DEFAULTS):
        raise Error("réglages invalides")
    cfg = {**settings(), **new}
    names = {"reseau": "nom du réseau", "message": "message de démarrage", "plugin": "nom du plugin"}
    for k, (low, high) in LENGTHS.items():
        v = cfg[k].strip() if isinstance(cfg[k], str) else None
        if v is None or not low <= len(v) <= high or not v.isprintable():
            raise Error(f"{names[k]} : de {low} à {high} caractères, sur une seule ligne")
        cfg[k] = v
    if type(cfg["langue"]) is not int or cfg["langue"] not in LANGUAGES:
        raise Error("langue inconnue")
    if type(cfg["afficher"]) is not bool:
        raise Error("affichage du message : oui ou non attendu")
    d = cfg["domaine"].strip().lower() if isinstance(cfg["domaine"], str) else "?"
    if d == DOMAIN:
        d = ""
    if d and (len(d) > DOMAIN_MAX or not re.fullmatch(r"([a-z0-9]([a-z0-9-]*[a-z0-9])?\.)+[a-z]{2,}", d)):
        raise Error(f"domaine : un nom comme {DOMAIN}, de {DOMAIN_MAX} caractères au plus")
    cfg["domaine"] = d
    ca = cfg["ca"].strip() if isinstance(cfg["ca"], str) else "?"
    if ca:
        if "PRIVATE KEY" in ca:
            raise Error("certificat : c'est une clé privée. Collez seulement le certificat (BEGIN CERTIFICATE)")
        m = re.fullmatch(r"-----BEGIN CERTIFICATE-----[A-Za-z0-9+/=\s]+-----END CERTIFICATE-----", ca)
        if not m or len(ca) > 8192 or not fingerprint(ca):
            raise Error("certificat : un seul certificat au format PEM est attendu (BEGIN CERTIFICATE … END CERTIFICATE)")
        ca = "\n".join(l.strip() for l in ca.splitlines() if l.strip()) + "\n"
        if os.path.isfile(CA) and pem_body(ca.encode()) == pem_body(read(CA)):
            ca = ""
    cfg["ca"] = ca
    return cfg


def current_ca(cfg):
    if cfg["ca"]:
        return cfg["ca"].encode()
    if not os.path.isfile(CA):
        raise Error(f"certificat du serveur absent ({CA}) : sudo pretendo cert export")
    return read(CA)


def customize(work, cfg):
    """Réglages écrits dans la copie du code. Un endroit introuvable arrête tout : le code d'Inkay aurait changé."""
    def change(path, pattern, value, least=1):
        p = os.path.join(work, path)
        with open(p, encoding="utf-8") as f:
            text = f.read()
        text, n = re.subn(pattern, value, text)
        if n < least:
            raise Error(f"réglage impossible, {path} a changé dans cette version d'Inkay")
        with open(p, "w", encoding="utf-8") as f:
            f.write(text)

    def c_text(s):   # texte dans une chaîne du langage C
        return s.replace("\\", "\\\\").replace('"', '\\"')

    langs = [os.path.join("src/lang", n) for n in sorted(os.listdir(os.path.join(work, "src/lang"))) if n.endswith(".lang")]
    if cfg["reseau"] != DEFAULTS["reseau"]:
        name = re.compile(r"Pretendo(?:[ -]?(?:Network|Netwerk|ネットワーク))?")
        for l in langs:
            change(l, r'(?m)^(,?\.(?:connect_to_network_setting|using_pretendo_network|module_not_found|module_init_not_found)=")(.*)"$',
                   lambda m: m[1] + name.sub(lambda _: c_text(cfg["reseau"]), m[2]) + '"', 4)
    if cfg["message"]:
        for l in langs:
            change(l, r'(?m)^(,?\.using_pretendo_network=)".*"$', lambda m: m[1] + '"' + c_text(cfg["message"]) + '"')
    if cfg["plugin"] != DEFAULTS["plugin"]:
        change("plugin/src/main.cpp", r'WUPS_PLUGIN_NAME\("Inkay"\)', lambda m: f'WUPS_PLUGIN_NAME("{c_text(cfg["plugin"])}")')
        change("plugin/src/config.cpp", r'\{\.name = "Inkay"\}', lambda m: '{.name = "%s"}' % c_text(cfg["plugin"]))
    if cfg["langue"] != DEFAULTS["langue"]:
        change("plugin/src/config.cpp", r"uint32_t Config::language = 13;", f"uint32_t Config::language = {cfg['langue']};")
    if not cfg["afficher"]:
        change("plugin/src/config.cpp", r"bool Config::show_startup_toast = true;", "bool Config::show_startup_toast = false;")
    if cfg["domaine"]:
        change("common/inkay_config.h", r'#define NETWORK_BASEURL "pretendo\.cc"', f'#define NETWORK_BASEURL "{cfg["domaine"]}"')
        change("src/iosu_url_patches.h", r"pretendo\.cc", cfg["domaine"], 20)


def busy():
    """Vrai si une compilation ou un envoi est en cours."""
    try:
        with open(LOCK) as f:
            fcntl.flock(f, fcntl.LOCK_SH | fcntl.LOCK_NB)
        return False
    except FileNotFoundError:
        return False
    except OSError:
        return True


class task:
    """Une seule opération à la fois ; son état est gardé pour l'interface web."""
    def __init__(self, action):
        self.info = {"action": action, "debut": int(time.time()), "etape": "", "fin": 0, "erreur": "", "message": ""}

    def step(self, text):
        self.info["etape"] = text
        store(TASK, self.info)
        print(text, flush=True)

    def __enter__(self):
        os.makedirs(CONF, exist_ok=True)
        self.lock = open(LOCK, "a")
        try:
            fcntl.flock(self.lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            self.lock.close()
            raise Error("une compilation ou un envoi d'Inkay est déjà en cours")
        store(TASK, self.info)
        return self

    def __exit__(self, kind, error, _):
        self.info.update(fin=int(time.time()), erreur=str(error) if isinstance(error, Error) else "opération interrompue" if kind else "")
        store(TASK, self.info)
        self.lock.close()


def state():
    """(informations, raison de recompiler ou "")"""
    try:
        with open(INFO, encoding="utf-8") as f:
            info = json.load(f)
    except (OSError, ValueError):
        return {}, "Inkay n'est pas encore compilé"
    if not all(os.path.isfile(os.path.join(OUT, AROMA, f)) for f in FILES):
        return info, "fichiers d'Inkay absents"
    cfg = settings()
    if not cfg["ca"] and (not os.path.isfile(CA) or info.get("ca") != sha(read(CA))):
        return info, "Inkay n'est pas compilé avec le certificat de ce serveur"
    if info.get("reglages", "") != settings_id(cfg):
        return info, "les réglages d'Inkay ont changé"
    if info.get("source") != source_id():
        return info, "le code d'Inkay a été mis à jour"
    return info, ""


def elf_data(path, data=None):
    """Contenu des sections d'un .wms ou .wps (ELF 32 bits gros-boutiste, sections compressées)."""
    b = data if data is not None else read(path)
    if b[:4] != b"\x7fELF":
        raise Error(f"{os.path.basename(path)} : pas un programme de Wii U")
    off = struct.unpack(">I", b[32:36])[0]
    size, count = struct.unpack(">HH", b[46:50])
    out = []
    for i in range(count):
        _, kind, flags, _, start, length = struct.unpack(">IIIIII", b[off + i * size:off + i * size + 24])
        if kind == 8 or not start:
            continue
        d = b[start:start + length]
        out.append(zlib.decompress(d[4:]) if flags & 0x08000000 and d else d)
    return b"".join(out)


def pem_body(data):
    return b"".join(data.split(b"-----BEGIN CERTIFICATE-----")[1].split(b"-----END")[0].split())


def build_image(work, job):
    """Outils de compilation (environ 2 Go) : pris sur Internet la première fois, puis gardés."""
    image = IMAGE + ":" + sha(read(os.path.join(work, "Dockerfile")))[:12]
    ready = subprocess.run(["docker", "image", "inspect", image], capture_output=True).returncode == 0
    free, need = shutil.disk_usage(INSTALL_DIR).free // 10**9, 1 if ready else 4
    if free < need:
        raise Error(f"{free} Go libres sur le disque : il en faut {need} pour compiler Inkay")
    if ready:
        return image
    job.step("Téléchargement des outils de compilation (première fois seulement)…")
    empty = os.path.join(os.path.dirname(work), "outils")
    os.makedirs(empty)
    shutil.copy(os.path.join(work, "Dockerfile"), empty)
    execute(["docker", "build", "-t", image, empty], "outils de compilation indisponibles (Internet est nécessaire la première fois)")
    old = subprocess.run(["docker", "image", "ls", IMAGE, "--format", "{{.Repository}}:{{.Tag}}"], capture_output=True, text=True).stdout.split()
    for o in old:
        if o != image:
            subprocess.run(["docker", "image", "rm", o], capture_output=True)
    return image


def execute(cmd, failure):
    p = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, errors="replace")
    if p.returncode != 0:
        raise Error(failure + " :\n" + "\n".join(p.stdout.strip().splitlines()[-15:]))


def compile_():
    with task("compilation") as job:
        build(job)
        info = state()[0]
        job.info["message"] = f"Inkay {info['version']} compilé."
        print(job.info["message"])


def build(job):
    cfg = settings()
    ca = current_ca(cfg)
    # compilation sur une copie : la brique n'est pas modifiée, et l'Inkay précédent reste en place en cas d'échec
    with tempfile.TemporaryDirectory(prefix="pretendo-inkay-") as tmp:
        work = os.path.join(tmp, "Inkay")
        shutil.copytree(BRICK, work, ignore=shutil.ignore_patterns(".git", "build", "dist", "*.wps", "*.wms", "*.elf"))
        with open(os.path.join(work, "data", "ca.pem"), "wb") as f:
            f.write(ca)
        customize(work, cfg)
        image = build_image(work, job)
        job.step("Compilation d'Inkay avec le certificat " + ("choisi…" if cfg["ca"] else "de ce serveur…"))
        execute(["docker", "run", "--rm", "--network", "none", "-v", work + ":/app", "-w", "/app", image], "compilation échouée")
        built = {f: os.path.join(work, "dist", os.path.basename(f)) for f in FILES}
        missing = [f for f, p in built.items() if not os.path.isfile(p)]
        if missing:
            raise Error("fichier non produit : " + ", ".join(missing))
        module = elf_data(built[FILES[0]])
        plugin = elf_data(built[FILES[1]])
        for text, where in ((cfg["message"] or cfg["reseau"], module), (cfg["plugin"], plugin), (cfg["domaine"] or DOMAIN, module)):
            if text.encode() not in where:
                raise Error(f"« {text} » absent du résultat : réglage non pris en compte")
        if pem_body(ca) not in b"".join(module.split()):
            raise Error("le module compilé ne contient pas le certificat de ce serveur")
        version = re.search(rb"version=(v[0-9][\x21-\x7e]*)", module)
        new = OUT + ".nouveau"
        shutil.rmtree(new, ignore_errors=True)
        for f, p in built.items():
            dest = os.path.join(new, AROMA, f)
            os.makedirs(os.path.dirname(dest), exist_ok=True)
            shutil.copyfile(p, dest)
        with zipfile.ZipFile(os.path.join(new, os.path.basename(ZIP)), "w", zipfile.ZIP_DEFLATED) as z:
            for f in FILES:
                z.write(os.path.join(new, AROMA, f), AROMA + "/" + f)
        with open(os.path.join(new, os.path.basename(INFO)), "w", encoding="utf-8") as f:
            json.dump({"version": version.group(1).decode() if version else "?", "ca": sha(ca), "source": source_id(),
                       "reglages": settings_id(cfg), "id": sha(b"".join(read(p) for p in built.values())),
                       "date": time.strftime("%Y-%m-%d %H:%M")}, f, indent=1)
        shutil.rmtree(OUT, ignore_errors=True)
        os.rename(new, OUT)


def by_hand():
    return (f"Copie à la main : dossier « wiiu » de {ZIP}\n"
            "(aussi dans l'interface web, onglet Inkay) à la racine de la carte SD, en remplaçant les fichiers.")


def wiiu_ip():
    try:
        with open(os.path.join(INSTALL_DIR, ".env"), encoding="utf-8") as f:
            m = re.search(r"^WIIU_IP=[\"']?([0-9.]+)", f.read(), re.M)
            return m.group(1) if m else ""
    except OSError:
        return ""


def backend_version(data):
    """Version de PluginBackend. Il n'a pas de champ « version= » : elle n'est que dans la phrase écrite à son démarrage."""
    m = re.search(rb"WiiUPluginLoaderBackend v(\d+)\.(\d+)\.(\d+)", data)
    return tuple(map(int, m.groups())) if m else None


def send(ip, force=False):
    """Envoi en une seule connexion. Chaque fichier est relu avant de prendre la place de l'ancien."""
    if not re.fullmatch(r"\d{1,3}(\.\d{1,3}){3}", ip):
        raise Error(f"adresse IP invalide : {ip}")
    info, why = state()
    if why:
        raise Error(why + " : sudo pretendo inkay compiler")
    base = "/fs/vol/external01/" + AROMA + "/"
    ftp = ftplib.FTP()
    try:
        ftp.connect(ip, 21, timeout=20)
        ftp.login()
    except ftplib.all_errors as e:
        raise Error(f"Wii U {ip} injoignable en FTP ({e}) : FTPiiU est-il lancé ?")

    def get(path):
        buf = io.BytesIO()
        try:
            ftp.retrbinary("RETR " + path, buf.write)
        except ftplib.error_perm:
            return None
        return buf.getvalue()

    def drop(path):
        try:
            ftp.delete(path)
        except ftplib.error_perm:
            pass

    todo, swapped, temps = [], [], []
    try:
        backend = get(base + "modules/PluginBackend.wms")
        if backend is None:
            raise Error("Aroma introuvable sur la carte SD, rien n'a été changé")
        found = backend_version(elf_data("PluginBackend.wms", backend))
        if found is None and not force:
            raise Error("version d'Aroma non reconnue sur cette Wii U. Si Aroma Updater indique une base-aroma d'"
                        f"{AROMA_DATE} ou plus récente, cochez « Envoyer même si la version d'Aroma n'est pas reconnue » "
                        "(ou ajoutez --forcer à la commande). Rien n'a été changé")
        if found and found < AROMA_MIN:
            raise Error(f"l'Aroma de cette Wii U est trop ancien pour Inkay {info['version']} (trouvé : PluginBackend "
                        f"{'.'.join(map(str, found))} ; il faut {'.'.join(map(str, AROMA_MIN))}, Aroma d'{AROMA_DATE} ou plus "
                        "récent). Mettez-le à jour avec Aroma Updater, puis recommencez. Rien n'a été changé")
        for f in FILES:
            data = read(os.path.join(OUT, AROMA, f))
            old = get(base + f)
            if old == data:
                continue
            tmp = base + os.path.basename(f) + ".envoi"   # hors de modules/ et plugins/ : Aroma ne le charge pas
            temps.append(tmp)
            ftp.storbinary("STOR " + tmp, io.BytesIO(data))
            if get(tmp) != data:
                raise Error(f"{f} : copie différente de l'original, rien n'a été changé sur la console")
            todo.append((f, tmp, old is not None))
        for f, tmp, had in todo:
            keep = base + os.path.basename(f) + ".ancien"
            if had:
                drop(keep)
                ftp.rename(base + f, keep)
                swapped.append((base + f, keep))
            ftp.rename(tmp, base + f)
        for _, keep in swapped:
            drop(keep)
        ftp.quit()
    except (Error, *ftplib.all_errors) as e:
        for path, keep in swapped:   # retour aux fichiers d'avant
            try:
                drop(path)
                ftp.rename(keep, path)
            except ftplib.all_errors:
                pass
        for tmp in temps:
            try:
                drop(tmp)
            except ftplib.all_errors:
                break
        raise Error(f"Inkay non envoyé : {e}")
    if todo:
        print(f"Inkay {info['version']} envoyé à {ip} et vérifié. Éteignez puis rallumez la Wii U.")
    else:
        print(f"La Wii U {ip} a déjà cet Inkay ({info['version']}).")


def send_all(ips, force=False):
    """Envoi à plusieurs Wii U, l'une après l'autre ; le résultat de chacune est gardé."""
    failed = []
    with task("envoi") as job:
        for n, ip in enumerate(ips, 1):
            job.step(f"Envoi à {ip}" + (f" ({n} sur {len(ips)})" if len(ips) > 1 else "") + "…")
            sent = load(SENT, {})
            result = {"date": int(time.time()), "erreur": ""}
            try:
                send(ip, force)
                info = state()[0]
                sent[ip] = {**result, "version": info["version"], "id": info.get("id", "")}
            except Error as e:
                failed.append(f"{ip} : {e}")
                sent[ip] = {**sent.get(ip, {}), **result, "erreur": str(e)}
            store(SENT, sent)
        if failed:
            raise Error("\n".join(failed))
        job.info["message"] = f"Inkay {state()[0]['version']} en place sur {', '.join(ips)}. Éteignez puis rallumez la Wii U."


def overview():
    """Tout ce qu'affiche l'onglet Inkay."""
    cfg, (info, why) = settings(), state()
    job = load(TASK, None)
    if job and not job.get("fin") and not busy():
        job.update(fin=job["debut"], erreur="opération interrompue")
    source = subprocess.run(["git", "-C", BRICK, "log", "-1", "--format=%s"], capture_output=True, text=True).stdout.strip()
    try:
        code = re.search(rb'INKAY_VERSION "([^"]+)"', read(os.path.join(BRICK, "src", "main.cpp")))[1].decode()
    except (OSError, TypeError):
        code = "?"
    return {"reglages": cfg, "defauts": DEFAULTS, "longueurs": LENGTHS, "langues": [[k, v] for k, v in LANGUAGES.items()],
            "domaine": DOMAIN, "domaine_max": DOMAIN_MAX, "ca_serveur": fingerprint(read(CA).decode()) if os.path.isfile(CA) else "",
            "ca_choisi": fingerprint(cfg["ca"]) if cfg["ca"] else "", "code": code, "source": source.rsplit("@ ", 1)[-1] if "@ " in source else "",
            "compile": info, "a_refaire": why, "zip": os.path.isfile(ZIP), "envois": load(SENT, {}), "tache": job}


def main(argv):
    cmd = argv[0] if argv else ""
    if cmd == "status":
        info, why = state()
        print(why or f"Inkay {info['version']}, compilé le {info['date']} avec le certificat " + ("choisi dans l'onglet Inkay" if settings()["ca"] else "de ce serveur"))
        return 1 if why else 0
    if cmd == "reglages":
        if argv[1:] == ["-"]:
            try:
                new = json.load(sys.stdin)
            except ValueError:
                raise Error("réglages illisibles")
            if busy():
                raise Error("une compilation ou un envoi d'Inkay est en cours : réessayez ensuite")
            store(SETTINGS, check_settings(new))
        print(json.dumps(overview(), ensure_ascii=False))
        return 0
    if cmd == "compiler":
        compile_()
        print(by_hand())
    elif cmd == "envoyer":
        force = "--forcer" in argv
        ips = list(dict.fromkeys(a for a in argv[1:] if a != "--forcer")) or [i for i in [wiiu_ip()] if i]
        if not ips:
            raise Error("adresse de la Wii U ? sudo pretendo inkay envoyer <IP>")
        send_all(ips, force)
    elif not cmd:
        compile_()
        ip = wiiu_ip()
        if not ip:
            print(by_hand())
            return 0
        try:
            send_all([ip])
        except Error as e:
            print(f"{e}\n{by_hand()}")
            return 1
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
