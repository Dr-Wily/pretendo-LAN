#!/usr/bin/env python3
"""Pretendo LAN : mises à jour des jeux Wii U gardées sur ce serveur (<installation>/mises-a-jour).

Une mise à jour demandée par une console est prise chez Nintendo une seule fois, puis servie d'ici, même sans
Internet (config/nginx-maj.conf). Cette commande montre ce qui est gardé et peut préparer une mise à jour à l'avance.

Usage : pretendo maj [status]                        mises à jour gardées, complètes ou non, place occupée
        pretendo maj precharger JEU… [--region R]    télécharge la dernière mise à jour (Internet requis)
        pretendo maj retelecharger TITLE_ID…         reprend tous les fichiers chez Nintendo, l'un après l'autre :
                                                     l'ancien n'est effacé qu'une fois le nouveau reçu
        pretendo maj vider TITLE_ID…|--tout          efface des mises à jour gardées (retéléchargeables)
        pretendo maj obligatoire TITLE_ID oui|non|inconnu   note si le jeu refuse de démarrer sans elle
        pretendo maj versions                        relit les dernières versions et tailles chez Nintendo

JEU : Title ID (du jeu ou de sa mise à jour), ou nom d'un jeu connu (« splatoon », région EUR par défaut).
"""
import concurrent.futures, fcntl, filecmp, hashlib, json, os, re, shutil, signal, struct, sys, time, urllib.error, urllib.request

INSTALL_DIR = os.environ.get("PRETENDO_DIR") or "/opt/pretendo"
STORE = os.path.join(INSTALL_DIR, "mises-a-jour")
TITRES = os.path.join(STORE, "ccs", "download")
ETAT = os.path.join(STORE, ".etat")
JEUX = os.environ.get("PRETENDO_JEUX") or "/usr/local/lib/pretendo-lan/miiverse/communautes.txt"
RELAIS = os.environ.get("PRETENDO_RELAIS") or "http://127.0.0.1"
HOTE = "ccs.cdn.wup.shop.nintendo.net"
AGENT = "pretendo-maj"   # demandes de cette commande : non comptées comme des téléchargements de console
PAYS = {"EUR": "FR", "USA": "US", "JPN": "JP"}
MISE_A_JOUR = r"0005000[0Ee]([0-9A-Fa-f]{8})"
# jeux vus refuser de démarrer sans leur mise à jour ; aucune liste publique n'existe : le reste se note à l'usage
OBLIGATOIRES = ("splatoon", "call of duty: ghosts")
# jeux vendus en deux éditions dans la même région (WiiUBrew) : chacune a sa propre mise à jour
EDITIONS = {"0005000E10156100": "édition anglais, français, allemand", "0005000E10157600": "édition espagnol, italien"}


class Error(Exception):
    pass


def min_free():
    """Place libre à garder, en octets (MAJ_MIN_FREE_GB, lu par la commande pretendo dans versions.env)."""
    v = os.environ.get("MAJ_MIN_FREE_GB", "")
    return (int(v) if v.isdigit() else 5) * 10**9


def libre():
    return shutil.disk_usage(INSTALL_DIR).free


def taille(n):
    return "%.1f Go" % (n / 1e9) if n >= 1e9 else "%d Mo" % round(n / 1e6)


def lire_json(nom, defaut):
    try:
        with open(os.path.join(ETAT, nom), encoding="utf-8") as fh:
            d = json.load(fh)
        return d if isinstance(d, type(defaut)) else defaut
    except (OSError, ValueError):
        return defaut


def ecrire_json(nom, valeur):
    p = os.path.join(ETAT, nom)
    with open(p + ".tmp", "w", encoding="utf-8") as fh:
        json.dump(valeur, fh, ensure_ascii=False)
    os.replace(p + ".tmp", p)


def jeux():
    """[(nom, région, Title ID de la mise à jour)] d'après la liste des jeux connus."""
    out = []
    try:
        with open(JEUX, encoding="utf-8") as fh:
            lignes = fh.readlines()
    except OSError:
        return out
    for l in lignes:
        c = [x.strip() for x in l.split("|")]
        if l.startswith("#") or len(c) < 6 or c[1] != "wiiu":
            continue
        for region, tid in re.findall(r"([A-Z]+):00050000([0-9A-Fa-f]{8})", c[5]):
            out.append((c[4], region, "0005000E" + tid.upper()))
    return out


def titre(tid):
    """« Jeu (région) », ou le Title ID d'un jeu inconnu."""
    return next(("%s (%s)" % (n, ", ".join([r] + [e for e in (EDITIONS.get(t),) if e])) for n, r, t in jeux() if t == tid), tid)


def lire_tmd(data):
    """(Title ID, version, [(identifiant, type, taille, empreinte)]) d'une liste « tmd » de Wii U."""
    if len(data) < 0xB04 or data[:4] != b"\x00\x01\x00\x04":
        raise Error("liste des fichiers illisible (tmd)")
    tid = data[0x18C:0x194].hex().upper()
    version, nombre = struct.unpack(">HH", data[0x1DC:0x1E0])
    if len(data) < 0xB04 + 0x30 * nombre:
        raise Error("liste des fichiers incomplète (tmd)")
    contenus = []
    for i in range(nombre):
        c = data[0xB04 + 0x30 * i:0xB04 + 0x30 * (i + 1)]
        cid, _, genre, octets = struct.unpack(">IHHQ", c[:16])
        # taille chez Nintendo : le contenu est chiffré par blocs de 16 octets, le dernier est complété
        contenus.append(("%08X" % cid, genre, (octets + 15) // 16 * 16, c[16:36]))
    return tid, version, contenus


def total(contenus):
    return sum(c[2] for c in contenus)


def manquants(tid, contenus):
    """[(fichier, taille connue ou 0)] absents ou faux. Contenus : taille (ils sont chiffrés, leur empreinte demande une
    clé) ; tables de contrôle .h3 des contenus de type 2 : empreinte SHA-1 inscrite dans la liste de Nintendo."""
    out = []
    for cid, genre, octets, empreinte in contenus:
        p = os.path.join(TITRES, tid, cid)
        if not os.path.isfile(p) or os.path.getsize(p) != octets:
            out.append((cid, octets))
        if genre & 2:
            try:
                with open(p + ".h3", "rb") as fh:
                    bon = hashlib.sha1(fh.read()).digest() == empreinte
            except OSError:
                bon = False
            if not bon:
                out.append((cid + ".h3", 0))
    return out


def gardes():
    try:
        return sorted(d for d in os.listdir(TITRES) if re.fullmatch(r"0005000E[0-9A-F]{8}", d))
    except OSError:
        return []


def octets_dossier(d):
    n = 0
    for r, _, fs in os.walk(d):
        for f in fs:
            try:
                n += os.path.getsize(os.path.join(r, f))
            except OSError:   # fichier effacé ou remplacé pendant la lecture
                pass
    return n


def version_gardee(tid):
    v = [int(m.group(1)) for m in (re.fullmatch(r"tmd\.(\d+)", f) for f in os.listdir(os.path.join(TITRES, tid))) if m]
    return max(v) if v else None


def est_obligatoire(tid, nom):
    """oui, non ou inconnu : ce qui a été noté ici, sinon ce qui a été constaté pendant les essais du projet."""
    note = lire_json("obligatoires.json", {}).get(tid)
    return note if note in ("oui", "non") else "oui" if (nom or "").lower() in OBLIGATOIRES else "inconnu"


def etat():
    """Tout ce que montrent « status » et l'interface web, sans aucun accès à Internet."""
    connus = {tid: (n, r) for n, r, tid in jeux()}
    compte = lire_json("telechargements.json", {}).get("titres", {})
    versions = lire_json("versions.json", {})
    dernieres = versions.get("titres", {})
    titres = []
    for tid in gardes():
        dossier, t = os.path.join(TITRES, tid), compte.get(tid, {})
        nom, region = connus.get(tid, (None, None))
        d = {"tid": tid, "nom": nom, "region": region, "edition": EDITIONS.get(tid), "version": None, "octets": octets_dossier(dossier), "attendus": None,
             "complete": False, "probleme": "", "premiere": t.get("premiere"), "par": t.get("par"),
             "du_serveur": t.get("du_serveur", 0), "de_nintendo": t.get("de_nintendo", 0),
             "derniere": max([c["derniere"] for c in t.get("consoles", {}).values()], default=None),
             "consoles": sorted(t.get("consoles", {})), "obligatoire": est_obligatoire(tid, nom),
             "derniere_version": dernieres.get(tid, {}).get("version"), "retelechargee": None}
        try:
            d["retelechargee"] = os.path.getmtime(os.path.join(ETAT, "repris-" + tid))
        except OSError:
            pass
        try:
            d["version"] = version_gardee(tid)
            if d["version"] is None:
                raise Error("liste des fichiers absente")
            with open(os.path.join(dossier, "tmd.%d" % d["version"]), "rb") as fh:
                contenus = lire_tmd(fh.read())[2]
            d["attendus"] = total(contenus)
            absents = manquants(tid, contenus)
            d["complete"] = not absents
            d["probleme"] = "%d fichier(s) absent(s) ou faux" % len(absents) if absents else ""
        except (Error, OSError) as e:
            d["probleme"] = str(e)
        titres.append(d)
    presents = {d["tid"] for d in titres}
    a_prendre = [{"tid": tid, "nom": n, "region": r, "edition": EDITIONS.get(tid), "version": dernieres[tid]["version"], "octets": dernieres[tid].get("octets"),
                  "obligatoire": est_obligatoire(tid, n)}
                 for tid, (n, r) in connus.items() if tid in dernieres and tid not in presents]
    tache = lire_json("tache.json", {})
    if tache and not tache.get("fin") and not occupe():
        tache.update(fin=tache.get("maj"), erreur="interrompu")
    return {"titres": titres, "a_prendre": sorted(a_prendre, key=lambda x: (x["nom"].lower(), x["region"])),
            "versions_du": versions.get("date"), "libre": libre(), "min_libre": min_free(),
            "disque_plein": os.path.exists(os.path.join(ETAT, "disque-plein")), "tache": tache or None}


def status(args):
    e = etat()
    if args == ["--json"]:
        print(json.dumps(e, ensure_ascii=False))
        return 0
    if args:
        raise Error("usage : pretendo maj status [--json]")
    print("Mises à jour gardées : %s" % (len(e["titres"]) or "aucune"))
    for d in e["titres"]:
        nom = "%s (%s)" % (d["nom"], d["region"]) if d["nom"] else "?"
        suite = "complète" if d["complete"] else "INCOMPLÈTE : %s" % d["probleme"]
        if d["du_serveur"]:
            suite += ", servie %d fois" % d["du_serveur"]
        if d["version"] is not None and (d["derniere_version"] or 0) > d["version"]:
            suite += ", v%d existe" % d["derniere_version"]
        print("  %s  %-32s %-6s %8s  %s" % (d["tid"], nom, "v%s" % d["version"] if d["version"] is not None else "-",
                                            taille(d["octets"]), suite))
    print("Place occupée : %s ; libre sur le disque : %s" % (taille(sum(d["octets"] for d in e["titres"])), taille(e["libre"])))
    if e["disque_plein"]:
        print("!!! Disque presque plein (moins de %s libres) : les nouvelles mises à jour sont refusées, celles déjà "
              "gardées restent servies" % taille(e["min_libre"]))
    return 0


# ---------------------------------------------------------------- une seule opération à la fois, suivie par l'interface web
def verrou():
    os.makedirs(ETAT, exist_ok=True)
    return open(os.path.join(ETAT, "tache.lock"), "a")


def occupe():
    try:
        with verrou() as fh:
            fcntl.flock(fh, fcntl.LOCK_SH | fcntl.LOCK_NB)
        return False
    except BlockingIOError:
        return True
    except OSError:
        return False


class Tache:
    """Avancement écrit dans .etat/tache.json."""

    def __init__(self, action):
        self.fh = verrou()
        try:
            fcntl.flock(self.fh, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            self.fh.close()
            raise Error("un téléchargement ou un effacement est déjà en cours")
        # fait et total : octets de la mise à jour en cours ; deja : ceux qui étaient là avant de commencer
        self.d = {"action": action, "tid": "", "nom": "", "fait": 0, "total": 0, "deja": 0, "numero": 1, "nombre": 1,
                  "debut": time.time(), "debut_titre": time.time(), "fin": None, "erreur": "", "message": ""}
        self.vu = 0

    def __enter__(self):
        return self

    def suivre(self, forcer=False, **champs):
        self.d.update(champs)
        if forcer or time.time() - self.vu > 1:
            self.vu = self.d["maj"] = time.time()
            ecrire_json("tache.json", self.d)

    def __exit__(self, genre, erreur, _):
        self.suivre(True, fin=time.time(), erreur=(str(erreur) if isinstance(erreur, Error) else "interrompu") if genre else "")
        self.fh.close()


def ouvrir(chemin, hote=HOTE, delai=90):
    return urllib.request.urlopen(urllib.request.Request(RELAIS + chemin, headers={"Host": hote, "User-Agent": AGENT}), timeout=delai)


def demander(tid, nom, garder=False, avance=None):
    """Fichier demandé au relais nginx, comme une console : c'est lui qui l'enregistre."""
    try:
        with ouvrir("/ccs/download/%s/%s" % (tid, nom)) as r:
            if garder:
                return r.read()
            lu = 0
            while True:
                bloc = r.read(1 << 20)
                if not bloc:
                    return lu
                lu += len(bloc)
                if avance:
                    avance(lu)
    except urllib.error.HTTPError as e:
        raise Error("%s/%s : réponse %d%s" % (tid, nom, e.code, {404: " (aucune mise à jour chez Nintendo)",
                    502: " (Nintendo injoignable)", 503: " (disque presque plein)", 504: " (Nintendo injoignable)"}.get(e.code, "")))
    except (OSError, urllib.error.URLError) as e:
        raise Error("%s/%s : %s" % (tid, nom, e))


def attendre(chemin, octets):
    """nginx met un fichier à sa place juste après en avoir envoyé la fin : attend qu'il y soit (10 s au plus)."""
    for _ in range(100):
        if os.path.isfile(chemin) and (not octets or os.path.getsize(chemin) == octets):
            return True
        time.sleep(0.1)
    return False


def choisir(texte, region):
    m = re.fullmatch(MISE_A_JOUR, texte)
    if m:
        return "0005000E" + m.group(1).upper()
    trouves = [j for j in jeux() if texte.lower() in j[0].lower()]
    exacts = [j for j in trouves if j[0].lower() == texte.lower()] or trouves
    choix = sorted({j[2] for j in exacts if j[1] in (region, "MONDE")})
    if len(choix) == 1:
        return choix[0]
    if not trouves:
        raise Error("jeu inconnu : %s (donnez son Title ID)" % texte)
    raise Error("précisez le jeu ou la région pour « %s » :\n%s" % (
        texte, "\n".join("  %s  %s (%s)" % (t, n, r) for n, r, t in trouves)))


def liste_de_nintendo(tid):
    lu, version, contenus = lire_tmd(demander(tid, "tmd", garder=True))
    if lu != tid:
        raise Error("%s : liste d'un autre titre reçue (%s)" % (tid, lu))
    return version, contenus


def ranger(tid):
    """Remet en place un fichier mis de côté par un retéléchargement interrompu."""
    d = os.path.join(TITRES, tid)
    for f in os.listdir(d) if os.path.isdir(d) else []:
        if f.endswith(".avant"):
            p = os.path.join(d, f)
            if os.path.exists(p[:-6]):
                os.remove(p)
            else:
                os.rename(p, p[:-6])


def prendre(tache, tid, tout):
    """Télécharge ce qui manque (tout=False), ou reprend chaque fichier (tout=True)."""
    tache.suivre(True, tid=tid, nom=titre(tid), fait=0, total=0, deja=0, debut_titre=time.time())
    ranger(tid)
    version, contenus = liste_de_nintendo(tid)
    if tout:
        fichiers = [("tmd.%d" % version, 0)]
        for cid, genre, octets, _ in contenus:
            fichiers += [(cid, octets)] + ([(cid + ".h3", 0)] if genre & 2 else [])
    else:
        fichiers = manquants(tid, contenus)
        demander(tid, "tmd.%d" % version)
        attendre(os.path.join(TITRES, tid, "tmd.%d" % version), 0)
    demander(tid, "cetk")
    reste = sum(o for _, o in fichiers)
    print("%s v%d : %d fichier(s) à prendre, %s" % (tid, version, len(fichiers), taille(reste)), flush=True)
    # retéléchargement : l'ancien fichier est effacé dès que le nouveau est là, seul le plus gros compte deux fois
    besoin = sum(max(0, o - ancienne_taille(tid, n)) for n, o in fichiers) + (max([o for _, o in fichiers], default=0) if tout else 0)
    if libre() - besoin < min_free():
        raise Error("pas assez de place : il faut %s, en gardant %s libres" % (taille(besoin), taille(min_free())))
    # avancement sur toute la mise à jour : reprendre un téléchargement interrompu ne repart pas de 0 %
    complet = total(contenus)
    fait = deja = 0 if tout else complet - reste
    dizaine, differents = fait * 10 // max(complet, 1), 0
    tache.suivre(True, fait=fait, total=complet, deja=deja)
    for nom, octets in fichiers:
        p = os.path.join(TITRES, tid, nom)
        ancien = p + ".avant" if os.path.exists(p) else None
        if ancien:
            os.rename(p, ancien)   # le relais ne trouve plus le fichier : il le redemande à Nintendo
        try:
            demander(tid, nom, avance=lambda lu: tache.suivre(fait=fait + lu))
            if not attendre(p, octets):
                raise Error("%s/%s : fichier reçu incomplet" % (tid, nom))
        except BaseException:
            if ancien:
                os.replace(ancien, p)
            raise
        if ancien:
            differents += not filecmp.cmp(ancien, p, shallow=False)
            os.remove(ancien)
        fait += octets
        tache.suivre(fait=fait)
        if complet and fait * 10 // complet > dizaine:
            dizaine = fait * 10 // complet
            print("  %d %%" % (dizaine * 10), flush=True)
    absents = manquants(tid, contenus)
    if absents:
        raise Error("encore %d fichier(s) absent(s) ou faux, recommencez" % len(absents))
    if tout:
        with open(os.path.join(ETAT, "repris-" + tid), "w"):
            pass
        return "%s v%d : retéléchargée, %s" % (titre(tid), version, "%d fichier(s) étaient différents" % differents if differents
                                                else "les fichiers gardés étaient identiques à ceux de Nintendo")
    return "%s v%d : complète, disponible sans Internet" % (titre(tid), version)


def ancienne_taille(tid, nom):
    try:
        return os.path.getsize(os.path.join(TITRES, tid, nom))
    except OSError:
        return 0


def telecharger(action, cibles, tout):
    erreurs, messages = [], []
    with Tache(action) as tache:
        for i, tid in enumerate(cibles, 1):
            tache.d.update(numero=i, nombre=len(cibles))
            try:
                messages.append(prendre(tache, tid, tout))
                print(messages[-1], flush=True)
            except Error as e:
                erreurs.append("%s : %s" % (titre(tid), str(e).replace(tid + "/", "fichier ")))
                if len(cibles) > 1:
                    print("ERREUR : %s" % erreurs[-1], file=sys.stderr, flush=True)
        tache.suivre(True, message=" ; ".join(messages))
        if erreurs:
            raise Error(" ; ".join(erreurs))
    return 0


def precharger(args):
    region = "EUR"
    if "--region" in args:
        i = args.index("--region")
        if i + 1 >= len(args) or args[i + 1].upper() not in PAYS:
            raise Error("région attendue : EUR, USA ou JPN")
        region = args[i + 1].upper()
        args = args[:i] + args[i + 2:]
    if not args or any(a.startswith("-") for a in args):
        raise Error("usage : pretendo maj precharger JEU… [--region EUR|USA|JPN]")
    return telecharger("telechargement", [choisir(a, region) for a in args], False)


def ids_gardes(args, usage):
    if not args or not all(re.fullmatch(MISE_A_JOUR, a) for a in args):
        raise Error("usage : pretendo maj %s (Title ID : pretendo maj)" % usage)
    cibles = ["0005000E" + a[8:].upper() for a in args]
    absents = [t for t in cibles if t not in gardes()]
    if absents:
        raise Error("pas gardée ici : %s" % ", ".join(absents))
    return cibles


def retelecharger(args):
    return telecharger("retelechargement", ids_gardes(args, "retelecharger TITLE_ID…"), True)


def vider(args):
    cibles = gardes() if args == ["--tout"] else ids_gardes(args, "vider TITLE_ID…|--tout")
    with Tache("effacement") as tache:
        for tid in cibles:
            d = os.path.join(TITRES, tid)
            place = octets_dossier(d)
            shutil.rmtree(d)
            for f in ("repris-" + tid,):
                if os.path.exists(os.path.join(ETAT, f)):
                    os.remove(os.path.join(ETAT, f))
            message = "%s effacée (%s)" % (titre(tid), taille(place))
            tache.suivre(True, tid=tid, nom=titre(tid), message=message)
            print(message)
    if not cibles:
        print("rien à effacer")
    return 0


def obligatoire(args):
    m = re.fullmatch(MISE_A_JOUR, args[0]) if len(args) == 2 else None
    if not m or args[1] not in ("oui", "non", "inconnu"):
        raise Error("usage : pretendo maj obligatoire TITLE_ID oui|non|inconnu")
    notes = lire_json("obligatoires.json", {})
    notes["0005000E" + m.group(1).upper()] = args[1]
    ecrire_json("obligatoires.json", notes)
    return 0


def versions(args):
    """Dernière version (service de versions de Nintendo) et taille des mises à jour des jeux connus."""
    if args:
        raise Error("usage : pretendo maj versions")
    anciennes = lire_json("versions.json", {}).get("titres", {})
    trouvees = {}
    for region, pays in PAYS.items():
        base = "/tagaya/versionlist/%s/%s/" % (region, pays)
        try:
            with ouvrir(base + "latest_version", "tagaya.wup.shop.nintendo.net", 25) as r:
                numero = re.search(rb"<version>(\d+)</version>", r.read())
            if not numero:
                raise Error("versions des jeux : réponse inattendue")
            with ouvrir(base + "list/%s.versionlist" % numero.group(1).decode(), "tagaya-wup.cdn.nintendo.net", 25) as r:
                for tid, v in re.findall(rb"<id>(0005000E[0-9A-F]{8})</id><version>(\d+)</version>", r.read()):
                    trouvees[tid.decode()] = int(v)
        except (OSError, urllib.error.URLError) as e:
            raise Error("versions des jeux : %s" % e)
    connus = {tid for _, _, tid in jeux()} | set(gardes())

    def mesurer(tid):
        if anciennes.get(tid, {}).get("version") == trouvees[tid] and anciennes[tid].get("octets"):
            return tid, anciennes[tid]["octets"]
        try:
            return tid, total(liste_de_nintendo(tid)[1])
        except Error:
            return tid, None

    with concurrent.futures.ThreadPoolExecutor(4) as fils:
        titres = {tid: {"version": trouvees[tid], "octets": o} for tid, o in fils.map(mesurer, sorted(connus & set(trouvees)))}
    ecrire_json("versions.json", {"date": time.time(), "titres": titres})
    print("%d mises à jour connues pour les jeux de la liste" % len(titres))
    return 0


def main(argv):
    cmd, args = (argv[0] if argv else "status"), argv[1:]
    actions = {"status": status, "precharger": precharger, "retelecharger": retelecharger, "vider": vider,
               "obligatoire": obligatoire, "versions": versions}
    if cmd not in actions:
        print(__doc__.strip())
        return 0 if cmd in ("help", "-h", "--help") else 2
    return actions[cmd](args)


if __name__ == "__main__":
    # arrêt demandé : passe par les « except » qui remettent en place le fichier en cours de remplacement
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(143))
    try:
        sys.exit(main(sys.argv[1:]))
    except Error as e:
        print("ERREUR : %s" % e, file=sys.stderr)
        sys.exit(1)
    except KeyboardInterrupt:
        sys.exit(130)
