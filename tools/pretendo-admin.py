#!/usr/bin/env python3
"""Interface web d'administration du serveur Pretendo LAN.

Bibliothèque standard uniquement (fonctionne hors ligne). Tourne sur l'hôte en
root (service systemd pretendo-admin) et pilote Docker Compose en ligne de commande.
"""
import base64
import calendar
import hmac
import json
import os
import re
import shutil
import subprocess
import tempfile
import threading
import time
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, quote, urlparse

def _conf_dir():
    try:
        with open("/etc/pretendo-lan.conf") as fh:
            return dict(re.findall(r"^(\w+)=(.*)$", fh.read(), re.M)).get("INSTALL_DIR")
    except OSError:
        return None


INSTALL_DIR = os.environ.get("PRETENDO_DIR") or _conf_dir() or "/opt/pretendo"
PORT = int(os.environ.get("PRETENDO_ADMIN_PORT", "8090"))
PASSWORD_FILE = os.path.join(INSTALL_DIR, "admin-password.txt")
USER = "admin"

# Service -> libellé lisible (complété par les modules games/*/game.conf)
NEX_LABELS = {
    "friends": "Liste d'amis", "wiiu-chat-authentication": "Wii U Chat (auth)",
    "wiiu-chat-secure": "Wii U Chat", "super-mario-maker": "Super Mario Maker",
    "splatoon": "Splatoon", "minecraft-wiiu": "Minecraft", "pikmin-3": "Pikmin 3",
    "coredns-public": "DNS",
}


MODULE_COMMUNITIES = {}  # numéro de communauté -> module games/ qui la crée à chaque démarrage


def load_game_labels():
    games_dir = os.path.join(INSTALL_DIR, "games")
    for name in sorted(os.listdir(games_dir)) if os.path.isdir(games_dir) else []:
        try:
            with open(os.path.join(games_dir, name, "game.conf")) as fh:
                conf = dict(re.findall(r'^(GAME_\w+)="?([^"\n#]*?)"?\s*(?:#.*)?$', fh.read(), re.M))
            NEX_LABELS[conf["GAME_SERVICE"]] = conf.get("GAME_NAME", name)
            if conf.get("GAME_COMMUNITY_ID", "").isdigit():
                MODULE_COMMUNITIES[conf["GAME_COMMUNITY_ID"]] = name
        except (OSError, KeyError):
            pass


load_game_labels()

_cache = {}
_lock = threading.Lock()


def run(cmd, timeout=60, data=""):
    try:
        p = subprocess.run(cmd, cwd=INSTALL_DIR, input=data, capture_output=True, text=True, timeout=timeout)
        return p.returncode, p.stdout, p.stderr
    except subprocess.TimeoutExpired:
        return 124, "", "délai dépassé"


def cached(key, ttl, fn):
    with _lock:
        hit = _cache.get(key)
        if hit and time.time() - hit[0] < ttl:
            return hit[1]
    value = fn()
    with _lock:
        _cache[key] = (time.time(), value)
    return value


def compose_ps():
    _, out, _ = run(["docker", "compose", "ps", "-a", "--format", "json"])
    out = out.strip()
    if not out:
        return []
    if out.startswith("["):
        return json.loads(out)
    return [json.loads(line) for line in out.splitlines() if line.strip()]


def services():
    def build():
        ps = compose_ps()
        _, st, _ = run(["docker", "stats", "--no-stream", "--format", "{{json .}}"], timeout=30)
        stats = {}
        for line in st.splitlines():
            try:
                s = json.loads(line)
                stats[s["Name"]] = s
            except (ValueError, KeyError):
                pass
        rows = []
        for c in ps:
            s = stats.get(c.get("Name"), {})
            udp = sorted({p["PublishedPort"] for p in (c.get("Publishers") or [])
                          if p.get("Protocol") == "udp" and p.get("PublishedPort")})
            rows.append({
                "service": c.get("Service"), "state": c.get("State"), "status": c.get("Status"),
                "health": c.get("Health", ""), "cpu": s.get("CPUPerc", ""),
                "mem": s.get("MemUsage", "").split(" / ")[0], "udp": udp,
            })
        return sorted(rows, key=lambda r: r["service"] or "")
    return cached("services", 5, build)


def service_names():
    return {r["service"] for r in services()}


def logs(service, lines):
    _, out, err = run(["docker", "compose", "logs", "--no-color", "--timestamps", "--tail", str(lines), service], timeout=30)
    return out + err


def nex_connections():
    port_map = {}
    for r in services():
        for p in r["udp"]:
            port_map[p] = NEX_LABELS.get(r["service"], r["service"])
    code, out, _ = run(["conntrack", "-L", "-p", "udp"], timeout=15)
    if code != 0 and not out:
        return {"error": "conntrack indisponible", "rows": []}
    seen = {}
    for line in out.splitlines():
        m = re.search(r"src=(\S+) dst=(\S+) sport=(\d+) dport=(\d+)", line)
        if not m:
            continue
        src, _, _, dport = m.groups()
        dport = int(dport)
        if dport in port_map and not src.startswith(("172.", "127.")):
            key = (src, port_map[dport])
            seen.setdefault(key, set()).add(dport)
    rows = [{"console": k[0], "service": k[1], "ports": sorted(v)} for k, v in sorted(seen.items())]
    return {"error": None, "rows": rows}


WEB_LINE = re.compile(r'^(\d+\.\d+\.\d+\.\d+) - \S+ \[([^\]]+)\] (\S+) "(\S+) (\S+)[^"]*" (\d+)')


def own_addresses():
    """Adresses du serveur : ses propres contrôles (chaque minute) ne sont pas des requêtes de consoles."""
    own = {"127.0.0.1"}
    try:
        with open(os.path.join(INSTALL_DIR, ".env")) as fh:
            own.update(x.split("=", 1)[1].strip() for x in fh if x.startswith(("SERVER_IP=", "NNCS_IP=")))
    except OSError:
        pass
    return own


def web_requests(own):
    """Requêtes des consoles vues par nginx (80) et nginx-sssl (443) : aucun proxy à régler sur la console."""
    _, out, _ = run(["docker", "compose", "logs", "--no-color", "--no-log-prefix", "--tail", "20000", "nginx", "nginx-sssl"], timeout=20)
    seen, rows = set(), []
    for line in out.splitlines():
        m = WEB_LINE.match(line)
        # 172.x : relais internes (la même requête est déjà notée avec l'IP de la console)
        if not m or m[1] in own or m[1].startswith("172."):
            continue
        try:
            t = calendar.timegm(time.strptime(m[2].split()[0], "%d/%b/%Y:%H:%M:%S"))
        except ValueError:
            continue
        key = (m[1], m[3], m[4], m[5].split("?")[0])
        if any((t + d,) + key in seen for d in (-1, 0, 1)):   # HTTPS : notée par nginx-sssl, puis par nginx
            continue
        seen.add((t,) + key)
        rows.append({"t": t, "client": m[1], "method": m[4], "host": m[3], "path": m[5][:120], "status": int(m[6])})
    return rows


def http_requests(limit=80):
    own = own_addresses()
    rows = web_requests(own) + proxy_requests(own)
    rows.sort(key=lambda r: r["t"], reverse=True)
    for r in rows:
        r["time"] = time.strftime("%H:%M:%S", time.localtime(r["t"]))
    return {"error": None, "rows": rows[:limit]}


def proxy_requests(own):
    """Consoles réglées sur le proxy (3DS, ou Wii U en débogage)."""
    try:
        req = urllib.request.Request("http://127.0.0.1:8081/flows", headers={"Host": "127.0.0.1:8081"})
        with urllib.request.urlopen(req, timeout=5) as resp:
            flows = json.load(resp)
    except Exception:  # mitmproxy arrêté ou redémarré : les autres requêtes restent affichées
        return []
    rows = []
    for f in flows:
        rq, rs = f.get("request") or {}, f.get("response") or {}
        peer = (f.get("client_conn") or {}).get("peername") or ["?"]
        if peer[0] in own:
            continue
        rows.append({
            "t": rq.get("timestamp_start") or 0,
            "client": peer[0], "method": rq.get("method", ""), "host": rq.get("pretty_host") or rq.get("host", ""),
            "path": (rq.get("path") or "")[:120], "status": rs.get("status_code", ""),
        })
    return rows


def friends_stats():
    sql = ("select (select count(*) from wiiu.friendships), (select count(*) from wiiu.friend_requests),"
           " (select count(*) from \"3ds\".friendships)")
    code, out, _ = run(["docker", "compose", "exec", "-T", "postgres", "sh", "-c",
                        'psql -U "$POSTGRES_USER" -d friends -Atc \'%s\'' % sql], timeout=20)
    try:
        wiiu_f, wiiu_r, ds_f = (int(x) for x in out.strip().split("|"))
        # une amitié Wii U est stockée dans les deux sens
        return {"friendships": wiiu_f // 2 + ds_f, "friend_requests": wiiu_r}
    except ValueError:
        return {}


def mongo_eval(js, timeout=30):
    """Dernière ligne JSON affichée par le script mongosh, ou {"error": …}."""
    code, out, err = run(["docker", "compose", "exec", "-T", "mongodb", "mongosh", "--quiet", "--eval", js], timeout=timeout)
    try:
        return json.loads(out.strip().splitlines()[-1])
    except (ValueError, IndexError):
        return {"error": (err or out or "MongoDB injoignable").strip()[:300]}


FRIENDS_PRESENCE = "http://127.0.0.1:8095/presence"
CONSOLE_MODELS = {"wup": "Wii U", "ctr": "3DS", "spr": "3DS", "ktr": "3DS", "red": "3DS", "ftr": "3DS", "jan": "3DS"}
PLATFORMS = {"wiiu": "Wii U", "3ds": "3DS"}
# menus des consoles, absents de la liste des serveurs de jeu
SYSTEM_TITLES = {
    "0005001010040000": "Menu Wii U", "0005001010040100": "Menu Wii U", "0005001010040200": "Menu Wii U",
    "0004003000008202": "Menu HOME", "0004003000008F02": "Menu HOME", "0004003000009802": "Menu HOME",
}


def presence():
    """Joueurs connectés au serveur d'amis, par PID (patches/friends/presence-pour-admin.patch)."""
    try:
        with urllib.request.urlopen(FRIENDS_PRESENCE, timeout=3) as resp:
            rows = json.load(resp)
    except Exception as exc:
        return {"error": "serveur d'amis injoignable (%s)" % exc.__class__.__name__, "rows": {}}
    return {"error": None, "rows": {r["pid"]: r for r in rows or []}}


def nex_datetime(value):
    """Date NEX (champs de bits, heure du serveur d'amis : UTC) -> texte."""
    v = int(value)
    if not v:
        return ""
    return "%04d-%02d-%02d %02d:%02d:%02d" % (v >> 26, (v >> 22) & 15, (v >> 17) & 31, (v >> 12) & 31, (v >> 6) & 63, v & 63)


def last_online():
    sql = 'select pid, last_online from wiiu.user_data union all select pid, last_online from "3ds".user_data'
    _, out, _ = run(["docker", "compose", "exec", "-T", "postgres", "sh", "-c",
                     'psql -U "$POSTGRES_USER" -d friends -Atc \'%s\'' % sql], timeout=20)
    seen = {}
    for line in out.splitlines():
        try:
            pid, value = (int(x) for x in line.split("|"))
        except ValueError:
            continue
        text = nex_datetime(value)
        seen[pid] = max(seen.get(pid, ""), text)
    return seen


NNAS_DATA = os.path.join(INSTALL_DIR, "repos", "account", "src", "services", "nnas")


def nnas_json(name):
    """regions.json et timezones.json du serveur de comptes : listes utilisées par la console."""
    def load():
        with open(os.path.join(NNAS_DATA, name), encoding="utf-8") as fh:
            return json.load(fh)
    return cached("nnas:" + name, 3600, load)


def _fr(item):
    return (item.get("translations") or {}).get("french") or item.get("name", "")


def location_options(country, language):
    regions, tzs = nnas_json("regions.json"), nnas_json("timezones.json")
    countries = sorted(({"code": c["iso_code"], "name": _fr(c)} for c in regions if c["iso_code"] in tzs),
                       key=lambda c: c["name"].lower())
    entry = next((c for c in regions if c["iso_code"] == country), None)
    langs = tzs.get(country) or {}
    zones = langs.get(language) or (next(iter(langs.values())) if langs else [])
    return {
        "countries": countries,
        "regions": [{"id": r["id"], "name": "non précisée" if _fr(r) == "—" else _fr(r)} for r in (entry or {}).get("regions", [])],
        "timezones": [{"area": z["area"], "name": z["name"], "offset": int(z["utc_offset"])} for z in zones],
    }


def place_names(country, region):
    entry = next((c for c in nnas_json("regions.json") if c["iso_code"] == country), None)
    if not entry:
        return country or "", ""
    reg = next((r for r in entry["regions"] if r["id"] == region), None)
    return _fr(entry), ("" if not reg else "non précisée" if _fr(reg) == "—" else _fr(reg))


def set_location(pid, country, region, tz_name):
    """Pays, région et fuseau d'un PNID, choisis dans les listes du serveur de comptes."""
    p = mongo_eval("const p = db.getSiblingDB('pretendo_account').pnids.findOne({pid: %d});"
                   "print(EJSON.stringify(p ? {language: p.language || ''} : {missing: true}));" % pid)
    if "error" in p:
        return {"ok": False, "error": p["error"]}
    if p.get("missing"):
        return {"ok": False, "error": "compte introuvable"}
    opts = location_options(country, p["language"])
    if not any(c["code"] == country for c in opts["countries"]):
        return {"ok": False, "error": "pays inconnu"}
    if not any(r["id"] == region for r in opts["regions"]):
        return {"ok": False, "error": "région inconnue pour ce pays"}
    zone = next((z for z in opts["timezones"] if z["area"] == tz_name), None)
    if not zone:
        return {"ok": False, "error": "fuseau horaire inconnu pour ce pays"}
    fields = {"country": country, "region": region, "timezone.name": zone["area"], "timezone.offset": zone["offset"],
              "updated": time.strftime("%Y-%m-%dT%H:%M:%S", time.gmtime())}
    r = mongo_eval("const r = db.getSiblingDB('pretendo_account').pnids.updateOne({pid: %d}, {$set: %s});"
                   "print(EJSON.stringify({matched: r.matchedCount}));" % (pid, json.dumps(fields)))
    with _lock:
        _cache.pop("accounts", None)
    if "error" in r:
        return {"ok": False, "error": r["error"]}
    return {"ok": r.get("matched") == 1}


def accounts():
    # champs lisibles seulement : ni mot de passe, ni jetons, ni données des consoles
    js = (
        "const acc = db.getSiblingDB('pretendo_account'), dev = {}, titles = {};"
        "acc.devices.find({}, {linked_pids:1, model:1}).forEach(d => (d.linked_pids || []).forEach(x => (dev[x] = dev[x] || []).push(d.model)));"
        "acc.servers.find({}, {service_name:1, title_ids:1}).forEach(s => (s.title_ids || []).forEach(t => titles[t.toUpperCase()] = s.service_name));"
        "const a = acc.pnids.find({}).sort({creation_date:-1}).limit(200).toArray()"
        ".map(p => ({pid: p.pid, username: p.username, creation_date: p.creation_date, updated: p.updated,"
        " birthdate: p.birthdate, gender: p.gender, country: p.country, language: p.language, region: p.region,"
        " timezone: p.timezone && p.timezone.name, mii: p.mii && p.mii.name, email: p.email && p.email.address,"
        " validated: !!(p.email && p.email.validated), validated_date: (p.email && p.email.validated_date) || '',"
        " access_level: p.access_level, server_access_level: p.server_access_level, deleted: !!p.deleted,"
        " models: dev[p.pid] || []}));"
        "const m = db.getSiblingDB('mk8');"
        "print(EJSON.stringify({pnids: a, titles: titles, mk8_gatherings: m.gatherings.countDocuments({}),"
        " mk8_sessions: m.sessions.countDocuments({}), mk8_tournaments: m.tournaments.countDocuments({})}, {relaxed: true}));"
    )
    data = mongo_eval(js)
    if "error" in data:
        return data
    titles = dict(SYSTEM_TITLES, **data.pop("titles", {}))
    pres, seen = presence(), last_online()
    data["presence_error"] = pres["error"]
    for p in data["pnids"]:
        models = p.pop("models")
        p["devices"] = len(models)
        p["consoles"] = sorted({CONSOLE_MODELS.get(m, m) for m in models if m})
        p["country_name"], p["region_name"] = place_names(p.get("country"), p.get("region"))
        p["last_online"] = seen.get(p["pid"], "")
        live = pres["rows"].get(p["pid"])
        p["online"] = bool(live)
        p["platform"] = PLATFORMS.get(live["platform"], "") if live else ""
        tid = (live or {}).get("title_id", "")
        p["title_id"] = tid
        p["game"] = titles.get(tid, "") or ("titre " + tid if tid.strip("0") else "")
    data["online"] = sum(1 for p in data["pnids"] if p["online"])
    data.update(friends_stats())
    return data


def activate(pid):
    """Valide l'e-mail d'un PNID par la route du lien de confirmation, comme si on l'avait ouvert."""
    js = ("const p = db.getSiblingDB('pretendo_account').pnids.findOne({pid: %d});"
          "print(EJSON.stringify(p ? {validated: !!(p.email && p.email.validated),"
          " token: (p.identification && p.identification.email_token) || ''} : {missing: true}));" % pid)
    p = mongo_eval(js)
    if "error" in p:
        return {"ok": False, "error": p["error"]}
    if p.get("missing"):
        return {"ok": False, "error": "compte introuvable"}
    if p.get("validated"):
        return {"ok": True, "status": 200, "body": "déjà activé"}
    if not p.get("token"):
        return {"ok": False, "error": "ce compte n'a pas de jeton de confirmation"}
    r = open_local("https://api.pretendo.cc/v1/email/verify?token=" + quote(p["token"], safe=""))
    with _lock:
        _cache.pop("accounts", None)
    return {"ok": r["ok"], "status": r["status"], "body": r["body"][:300]}


# Textes d'accord affichés par la console à la création d'un compte, une entrée par langue proposée.
# Lus à chaque demande par le serveur de comptes (patches/account/textes-inscription.patch).
AGREEMENTS_FILE = os.path.join(INSTALL_DIR, "config", "accords", "accords-inscription.json")
AGREEMENT_FIELDS = {  # champ -> longueur maximale
    "main_title": 100, "main_text": 8000, "sub_title": 100, "sub_text": 8000, "agree_text": 40, "non_agree_text": 40,
}
# langues proposables, dans l'ordre d'affichage ; nom tel que la console l'affiche dans la liste
AGREEMENT_LANGUAGES = ["English", "Español", "Français", "Deutsch", "Italiano", "Nederlands", "Português", "Русский", "日本語"]
AGREEMENT_MAX = 4  # fenêtre de 4 boutons sur la Wii U ; avec 5 langues, elle se fige (essais du 05/11/2026)
_DEFAULT_TEXT = "Welcome to your selfhosted Pretendo server! Have fun! :)"
DEFAULT_AGREEMENTS = [{
    "language_name": name, "main_title": "Pretendo Network Services Agreement", "main_text": _DEFAULT_TEXT,
    "sub_title": "Privacy Policy", "sub_text": _DEFAULT_TEXT, "agree_text": "I Accept", "non_agree_text": "I Decline",
} for name in AGREEMENT_LANGUAGES[:3]]


def agreements():
    data = {"custom": False, "agreements": DEFAULT_AGREEMENTS, "languages": AGREEMENT_LANGUAGES, "max": AGREEMENT_MAX}
    try:
        with open(AGREEMENTS_FILE, encoding="utf-8") as fh:
            data.update(custom=True, agreements=json.load(fh)["agreements"])
    except (OSError, ValueError, KeyError, TypeError):
        pass
    return data


def save_agreements(items):
    names = [a.get("language_name") if isinstance(a, dict) else None for a in items] if isinstance(items, list) else []
    if not names or len(set(names)) != len(names) or any(n not in AGREEMENT_LANGUAGES for n in names):
        return {"ok": False, "error": "au moins une langue, chacune une seule fois, parmi : " + ", ".join(AGREEMENT_LANGUAGES)}
    if len(names) > AGREEMENT_MAX:
        return {"ok": False, "error": "%d langues au plus : la Wii U se fige au-delà" % AGREEMENT_MAX}
    items = sorted(items, key=lambda a: AGREEMENT_LANGUAGES.index(a["language_name"]))
    clean = []
    for a in items:
        entry = {"language_name": a["language_name"]}
        for field, size in AGREEMENT_FIELDS.items():
            value = a.get(field)
            if not isinstance(value, str) or not value.strip():
                return {"ok": False, "error": "%s (%s) : texte vide" % (field, a["language_name"])}
            if len(value) > size:
                return {"ok": False, "error": "%s (%s) : %d caractères au plus" % (field, a["language_name"], size)}
            entry[field] = value.replace("\r\n", "\n")
        clean.append(entry)
    os.makedirs(os.path.dirname(AGREEMENTS_FILE), mode=0o755, exist_ok=True)
    # écrit à côté puis remplace : le serveur de comptes ne lit jamais un fichier à moitié écrit
    fd, tmp = tempfile.mkstemp(dir=os.path.dirname(AGREEMENTS_FILE), prefix=".accords-")
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        json.dump({"agreements": clean}, fh, ensure_ascii=False, indent=1)
    os.chmod(tmp, 0o644)
    os.replace(tmp, AGREEMENTS_FILE)
    return {"ok": True}


def reset_agreements():
    try:
        os.remove(AGREEMENTS_FILE)
    except FileNotFoundError:
        pass
    return {"ok": True}


MAILPIT = "http://127.0.0.1:8084/api/v1"
MAIL_ID = re.compile(r"^[A-Za-z0-9_-]{1,64}$")
# Domaines servis par le nginx local (comptes, API, site, CDN…)
LOCAL_HOSTS = re.compile(r"^([a-z0-9-]+\.)*(pretendo\.cc|pretendo\.network|nintendo\.net|nintendowifi\.net)$")


def mailpit(path, method="GET"):
    req = urllib.request.Request(MAILPIT + path, method=method)
    with urllib.request.urlopen(req, timeout=5) as resp:
        body = resp.read()
    try:
        return json.loads(body) if body else {}
    except ValueError:  # DELETE répond "ok" en texte brut
        return {}


def mails():
    try:
        data = mailpit("/messages?limit=100")
    except Exception as exc:
        return {"error": "Mailpit injoignable (%s)" % exc.__class__.__name__, "rows": []}
    rows = [{
        "id": m.get("ID"), "subject": m.get("Subject", ""), "snippet": m.get("Snippet", ""),
        "to": ", ".join(t.get("Address", "") for t in (m.get("To") or [])),
        "date": (m.get("Created") or "")[:19].replace("T", " "), "read": m.get("Read", False),
    } for m in data.get("messages") or []]
    return {"error": None, "rows": rows}


def mail(mail_id):
    m = mailpit("/message/" + mail_id)
    text, html = m.get("Text", ""), m.get("HTML", "")
    links = sorted(set(re.findall(r"https?://[^\s\"'<>]+", text + " " + html)))
    return {"subject": m.get("Subject", ""), "text": text, "html": html,
            "links": [{"url": u, "local": bool(LOCAL_HOSTS.match(urlparse(u).hostname or ""))} for u in links]}


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def open_local(url):
    """Ouvre un lien Pretendo (ex. confirmation d'e-mail) via le nginx local, sans Internet."""
    u = urlparse(url)
    if u.scheme not in ("http", "https") or not LOCAL_HOSTS.match(u.hostname or ""):
        return {"ok": False, "status": 0, "body": "Lien refusé : ce domaine n'est pas servi par ce serveur."}
    path = (u.path or "/") + ("?" + u.query if u.query else "")
    req = urllib.request.Request("http://127.0.0.1:80" + path, headers={"Host": u.hostname, "User-Agent": "pretendo-admin"})
    opener = urllib.request.build_opener(_NoRedirect)
    try:
        with opener.open(req, timeout=15) as resp:
            status, body = resp.status, resp.read(8000)
    except urllib.error.HTTPError as err:
        status, body = err.code, err.read(8000)
    except Exception as exc:
        return {"ok": False, "status": 0, "body": "Erreur : %s" % exc}
    return {"ok": 200 <= status < 400, "status": status, "body": body.decode("utf-8", "replace")}


CERT_DIR = os.path.join(INSTALL_DIR, "certs")
INKAY_ZIP = os.path.join(INSTALL_DIR, "inkay", "inkay-carte-sd.zip")


INKAY = ["/usr/local/bin/pretendo", "inkay"]


def inkay_consoles():
    """Wii U vues par le serveur, avec leur façon de se connecter : le nom demandé pour le compte la donne."""
    seen = {}
    for r in web_requests(own_addresses()):
        kind = {"account.pretendo.cc": "inkay", "account.nintendo.net": "sssl"}.get(r["host"])
        c = seen.setdefault(r["client"], {"ip": r["client"], "vue": 0, "type": "", "compte": 0})
        c["vue"] = max(c["vue"], r["t"])
        if kind and r["t"] >= c["compte"]:
            c["type"], c["compte"] = kind, r["t"]
    return [c for c in seen.values() if c["type"]]


def inkay_info():
    code, out, err = run(INKAY + ["reglages"], timeout=30)
    if code:
        return {"error": _err(out, err)}
    d = json.loads(out)
    consoles = {c["ip"]: dict(c) for c in cached("inkay_consoles", 20, inkay_consoles)}
    for ip in d["envois"]:
        consoles.setdefault(ip, {"ip": ip, "vue": 0, "type": ""})
    d["consoles"] = sorted(consoles.values(), key=lambda c: tuple(int(x) for x in c["ip"].split(".")))
    d["serveur"] = next((x.split("=", 1)[1].strip() for x in open(os.path.join(INSTALL_DIR, ".env")) if x.startswith("SERVER_IP=")), "")
    return d


def inkay_action(action, body):
    if action == "reglages":
        p = subprocess.run(INKAY + ["reglages", "-"], cwd=INSTALL_DIR, input=json.dumps(body.get("reglages")), capture_output=True, text=True, timeout=30)
        return {"ok": p.returncode == 0, "message": "Réglages enregistrés.", "error": _err("", p.stderr) if p.returncode else ""}
    if action == "compiler":
        return lancer(INKAY + ["compiler"], "Compilation lancée. Vous pouvez quitter cette page.")
    ips = body.get("ips")
    if not isinstance(ips, list) or not 0 < len(ips) <= 20 or any(not isinstance(i, str) or not re.match(r"^(\d{1,3}\.){3}\d{1,3}$", i) for i in ips):
        return {"ok": False, "error": "adresse IP de Wii U attendue"}
    return lancer(INKAY + ["envoyer"] + (["--forcer"] if body.get("forcer") is True else []) + ips, "Envoi lancé.")


def cert_info():
    _, live, _ = run(["docker", "compose", "exec", "-T", "mitmproxy-pretendo", "cat",
                      "/home/mitmproxy/.mitmproxy/mitmproxy-ca-cert.pem"], timeout=20)

    def x509(pem, *args):
        p = subprocess.run(["openssl", "x509", "-noout", *args], input=pem, capture_output=True, text=True)
        return p.stdout.strip().split("=", 1)[-1] if p.returncode == 0 else ""

    def read(path):
        try:
            with open(path) as fh:
                return fh.read()
        except OSError:
            return ""

    fp = x509(live, "-fingerprint", "-sha256") if live else ""
    sssl = read(os.path.join(INSTALL_DIR, "console-files", "cert-chain.pem"))
    inkay_code, inkay_text, _ = run(["/usr/local/bin/pretendo", "inkay", "status"], timeout=20)
    return {
        "sssl": x509(sssl, "-enddate") if sssl else "",
        "running": bool(live), "fingerprint": fp, "subject": x509(live, "-subject") if live else "",
        "not_after": x509(live, "-enddate") if live else "",
        "inkay_ok": inkay_code == 0, "inkay_text": inkay_text.strip(), "inkay_zip": os.path.isfile(INKAY_ZIP),
        "backup_ok": bool(live) and read(os.path.join(CERT_DIR, "mitmproxy-ca-cert.pem")).strip() == live.strip(),
    }


BOSS_FILES = {"boss_keys.bin", "aes_keys.txt"}


def boss_status():
    _, out, _ = run(["/usr/local/bin/pretendo", "boss-keys", "status"], timeout=20)
    return dict(kv.split("=", 1) for kv in out.split() if "=" in kv)


def boss_import(name, data):
    tmp = tempfile.mkdtemp(prefix="boss-")
    try:
        path = os.path.join(tmp, name)
        with open(path, "wb") as fh:
            fh.write(data)
        code, out, err = run(["/usr/local/bin/pretendo", "boss-keys", path], timeout=120)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    return {"ok": code == 0, "output": (out + err).strip(), "status": boss_status()}


def restart(service):
    if service == "all":
        code, out, err = run(["/usr/local/bin/pretendo", "restart"], timeout=600)
    else:
        code, out, err = run(["/usr/local/bin/pretendo", "restart", service], timeout=300)
    with _lock:
        _cache.pop("services", None)
    return {"ok": code == 0, "output": (out + err)[-3000:]}


# ---------------------------------------------------------------- DHCP (outil pretendo-dhcp, commande pretendo dhcp)
DHCP_TOOL = "/usr/local/bin/pretendo-dhcp"
DHCP_FIELDS = ("subnet", "netmask", "gateway", "range_start", "range_end", "lease_hours", "reserve")


def _err(out, err):
    return re.sub(r"^ERREUR : ", "", (err or out).strip().splitlines()[-1] if (err or out).strip() else "échec")


def dhcp_info():
    code, out, err = run([DHCP_TOOL, "show"], timeout=20)
    if code:
        return {"error": _err(out, err)}
    d = json.loads(out)
    _, ps, _ = run(["docker", "compose", "ps", "-q", "--status", "running", "dhcp"], timeout=20)
    d["running"] = bool(ps.strip())
    return d


def dhcp_save(cfg):
    if not isinstance(cfg, dict):
        return {"ok": False, "error": "réglages attendus"}
    cfg = {k: cfg[k] for k in DHCP_FIELDS if k in cfg}
    try:
        p = subprocess.run([DHCP_TOOL, "save", "-"], cwd=INSTALL_DIR, input=json.dumps(cfg), capture_output=True, text=True, timeout=20)
    except subprocess.TimeoutExpired:
        return {"ok": False, "error": "délai dépassé"}
    if p.returncode:
        return {"ok": False, "error": _err(p.stdout, p.stderr)}
    if json.loads(p.stdout).get("enabled"):
        code, out, err = run(["/usr/local/bin/pretendo", "dhcp", "apply"], timeout=180)
        if code:
            return {"ok": False, "error": "enregistré, mais redémarrage du DHCP impossible : " + _err(out, err)}
        return {"ok": True, "message": "Enregistré, DHCP redémarré avec ces réglages."}
    return {"ok": True, "message": "Enregistré (DHCP désactivé)."}


def dhcp_enable(cfg, force):
    r = dhcp_save(cfg)
    if not r["ok"]:
        return r
    code, out, err = run(["/usr/local/bin/pretendo", "dhcp", "on"] + (["--force"] if force else []), timeout=180)
    if code:
        m = re.search(r"répond sur ce réseau \(([^)]*)\)", err + out)
        return {"ok": False, "error": _err(out, err), "other_dhcp": m.group(1) if m else ""}
    return {"ok": True, "message": "DHCP activé."}


def dhcp_disable():
    code, out, err = run(["/usr/local/bin/pretendo", "dhcp", "off"], timeout=120)
    return {"ok": code == 0, "message": "DHCP désactivé.", "error": _err(out, err) if code else ""}


def dhcp_reservation(body):
    mac = str(body.get("mac", "")).strip()
    if body.get("delete"):
        cmd = ["/usr/local/bin/pretendo", "dhcp", "forget", mac]
    else:
        cmd = ["/usr/local/bin/pretendo", "dhcp", "reserve", mac, str(body.get("ip", "")).strip(), str(body.get("name", "")).strip()[:40]]
    code, out, err = run(cmd, timeout=30)
    return {"ok": code == 0, "error": _err(out, err) if code else ""}


MAJ_ID = re.compile(r"^0005000[0Ee][0-9A-Fa-f]{8}$")
MAJ_VERSIONS_TTL = 86400
_maj_versions = {"essai": 0.0}


def maj_internet():
    """Le serveur joint-il Nintendo ? Demandé au relais nginx, qui le dit dans un en-tête."""
    req = urllib.request.Request("http://127.0.0.1/ccs/download/0005000E10176A00/tmd",
                                 headers={"Host": "ccs.cdn.wup.shop.nintendo.net", "User-Agent": "pretendo-maj"})
    try:
        with urllib.request.urlopen(req, timeout=12) as r:
            return r.headers.get("X-Pretendo-LAN-MAJ") not in ("hors-ligne", "STALE", None)
    except (OSError, urllib.error.URLError):
        return False


def maj_info():
    code, out, err = run(["/usr/local/bin/pretendo", "maj", "status", "--json"], timeout=60)
    if code:
        return {"error": _err(out, err)}
    d = json.loads(out)
    d["internet"] = cached("maj_internet", 30, maj_internet)
    # versions et tailles relues chez Nintendo une fois par jour, en arrière-plan (essai toutes les 10 minutes au plus)
    if d["internet"] and time.time() - (d["versions_du"] or 0) > MAJ_VERSIONS_TTL and time.time() - _maj_versions["essai"] > 600:
        _maj_versions["essai"] = time.time()
        threading.Thread(target=run, args=(["/usr/local/bin/pretendo", "maj", "versions"], 300), daemon=True).start()
    return d


def maj_action(action, titres):
    """precharger, retelecharger : lancés en arrière-plan (suivi : tache dans maj_info) ; vider : immédiat."""
    if not isinstance(titres, list) or not 0 < len(titres) <= 50 or any(not isinstance(t, str) or not MAJ_ID.match(t) for t in titres):
        return {"ok": False, "error": "Title ID attendu : 0005000E suivi de 8 chiffres hexadécimaux (celui du jeu, 00050000…, convient aussi)"}
    cmd = ["/usr/local/bin/pretendo", "maj", action] + titres
    if action == "vider":
        code, out, err = run(cmd, timeout=120)
        return {"ok": code == 0, "message": out.strip(), "error": _err(out, err) if code else ""}
    return lancer(cmd, "Téléchargement lancé. Il continue sur le serveur même si vous quittez cette page.")


def lancer(cmd, message):
    """Commande longue, à part du service de l'interface web : elle continue si celle-ci redémarre."""
    with tempfile.TemporaryFile() as sortie:
        p = subprocess.Popen(["systemd-run", "--scope", "--quiet", "--collect"] + cmd, cwd=INSTALL_DIR, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=sortie)
        try:
            code = p.wait(timeout=2)   # refus immédiat (déjà en cours, plus de place, Nintendo injoignable…)
        except subprocess.TimeoutExpired:
            threading.Thread(target=p.wait, daemon=True).start()
            return {"ok": True, "message": message}
        sortie.seek(0)
        erreur = sortie.read().decode("utf-8", "replace")
    return {"ok": code == 0, "message": "Terminé.", "error": _err("", erreur) if code else ""}


def maj_obligatoire(titre, valeur):
    if not isinstance(titre, str) or not MAJ_ID.match(titre) or valeur not in ("oui", "non", "inconnu"):
        return {"ok": False, "error": "valeur invalide"}
    code, out, err = run(["/usr/local/bin/pretendo", "maj", "obligatoire", titre, valeur], timeout=30)
    return {"ok": code == 0, "error": _err(out, err) if code else ""}


SPLATOON_TOOL = "/usr/local/bin/pretendo-splatoon"
GACHI_RULES = ("cVar", "cVlf", "cVgl")


def splatoon_status():
    code, out, err = run([SPLATOON_TOOL, "status", "--json"], timeout=40)
    if code:
        return {"error": _err(out, err)}
    return json.loads(out)


def splatoon_new(body):
    """Nouvelle rotation dès maintenant ; stages et mode du premier créneau facultatifs (-1 : au hasard)."""
    hours = body.get("hours")
    if type(hours) is not int or hours not in (1, 2, 4):
        return {"ok": False, "error": "durée de créneau : 1, 2 ou 4 heures"}
    cmd = ["/usr/local/bin/pretendo", "rotation", "new", "--hours=%d" % hours]
    for key in ("regular", "gachi"):
        stages = body.get(key) or []
        if not isinstance(stages, list) or len(stages) > 2 or any(type(s) is not int or not -1 <= s <= 15 for s in stages):
            return {"ok": False, "error": "stages invalides"}
        if any(s != -1 for s in stages):
            cmd.append("--%s=%s" % (key, ",".join(map(str, stages))))
    rule = body.get("rule") or ""
    if rule:
        if rule not in GACHI_RULES:
            return {"ok": False, "error": "mode pro invalide"}
        cmd.append("--rule=" + rule)
    code, out, err = run(cmd, timeout=180)
    return {"ok": code == 0, "output": (out + err).strip(), "error": _err(out, err) if code else ""}


def splatoon_regions(body):
    regions = body.get("regions")
    if not isinstance(regions, list) or not regions or any(r not in ("EUR", "USA", "JPN") for r in regions):
        return {"ok": False, "error": "régions invalides"}
    code, out, err = run(["/usr/local/bin/pretendo", "rotation", "regions"] + regions, timeout=180)
    return {"ok": code == 0, "output": (out + err).strip(), "error": _err(out, err) if code else ""}


# Images du Splatfest (HapTexture.bfres, PanelTexture.bfres) : obligatoires dans la tâche optdat2. Contenu de
# Nintendo, jamais livré : historique public de Pretendo, fichier, ou Wii U qui les a reçues (FTPiiU).
SPL_IMAGE_MAX = 4 * 1024 * 1024


def splatoon_images(args, timeout=180):
    code, out, err = run(["/usr/local/bin/pretendo", "rotation", "images"] + args, timeout=timeout)
    return {"ok": code == 0, "output": (out + err).strip(), "error": _err(out, err) if code else ""}


SPL_PREVIEWS = {"Panel_1020", "M_body_1020_TeamA_Alb", "M_body_1020_TeamB_Alb"}
SPL_MAKE_MAX = 24 * 1024 * 1024


def splatoon_image_make(body):
    """Fabrication : textes et couleurs, images fournies facultatives (base64 : panel, shirt_a, shirt_b)."""
    args = ["make"]
    for key, opt in (("title", "--title"), ("team_a", "--team-a"), ("color_a", "--color-a"),
                     ("team_b", "--team-b"), ("color_b", "--color-b")):
        v = body.get(key, "")
        if not isinstance(v, str) or len(v) > 200:
            return {"ok": False, "error": "champ invalide : " + key}
        args.append("%s=%s" % (opt, v))
    tmp = tempfile.mkdtemp(prefix="splatfest-")
    try:
        for key, opt in (("panel", "--panel"), ("shirt_a", "--shirt-a"), ("shirt_b", "--shirt-b")):
            v = body.get(key)
            if not v:
                continue
            try:
                data = base64.b64decode(v, validate=True)
            except (ValueError, TypeError):
                return {"ok": False, "error": "image illisible : " + key}
            if not 0 < len(data) <= SPL_IMAGE_MAX:
                return {"ok": False, "error": "image trop grosse (4 Mo au plus) : " + key}
            path = os.path.join(tmp, key)
            with open(path, "wb") as fh:
                fh.write(data)
            args.append("%s=%s" % (opt, path))
        return splatoon_images(args, timeout=300)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def splatoon_image_upload(name, data):
    # le nom compte sans les clés BOSS (Hap/Panel) : gardé, réduit à des caractères sûrs
    safe = re.sub(r"[^A-Za-z0-9._-]", "_", os.path.basename(name))[:64] or "image"
    tmp = tempfile.mkdtemp(prefix="splatfest-")
    try:
        path = os.path.join(tmp, safe)
        with open(path, "wb") as fh:
            fh.write(data)
        return splatoon_images(["import", path])
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


# Communautés Miiverse (expérimental). Un jeu qui publie sur Miiverse a besoin d'une communauté principale
# (type 0) portant son Title ID, en décimal dans la base. Les sous-communautés (tournois de MK8…) sont créées
# par les jeux eux-mêmes, avec des données de jeu (app_data) : jamais modifiées ici.
COMMUNITY_LIST = "/usr/local/lib/pretendo-lan/miiverse/communautes.txt"
COMMUNITY_PLATFORMS = {"wiiu": 0, "3ds": 1}
PLATFORM_LABELS = {0: "Wii U", 1: "3DS", 2: "Wii U et 3DS"}
TITLE_PREFIX = {"wiiu": "00050000", "3ds": "00040000"}
CUSTOM_COMMUNITY_START = 110100
_CTRL = re.compile(r"[\x00-\x1f\x7f]")


def community_presets():
    rows = []
    try:
        with open(COMMUNITY_LIST, encoding="utf-8") as fh:
            lines = fh.read().splitlines()
    except OSError:
        return rows
    for line in lines:
        f = [x.strip() for x in line.split("|")]
        if len(f) < 6 or not f[0].isdigit():
            continue
        titles = []
        for t in f[5].split():
            region, _, hexid = t.rpartition(":")
            titles.append({"region": region, "hex": hexid.upper()})
        servers = []  # serveurs annexes : « nex:<ID> » ou « service:<client_id>=<nom> »
        # le nom d'un service peut contenir des espaces (« RESIDENT EVIL.NET ») : il va jusqu'au serveur suivant
        for m in re.finditer(r"(nex|service):([^\s=]+)(?:=(.*?))?(?=\s+(?:nex|service):|\s*$)", f[7] if len(f) > 7 else ""):
            kind, sid, label = m.group(1), m.group(2), (m.group(3) or "").strip()
            servers.append({"kind": kind, "id": sid.upper() if kind == "nex" else sid.lower(), "label": label})
        rows.append({"id": f[0], "platform": f[1], "auto": f[2] == "oui" or f[0] in MODULE_COMMUNITIES,
                     "validated": f[3] == "validé", "state": f[3], "name": f[4], "titles": titles,
                     "note": f[6] if len(f) > 6 else "", "servers": servers, "module": MODULE_COMMUNITIES.get(f[0], "")})
    return rows


def _hex(dec):
    try:
        return "%016X" % int(dec)
    except (TypeError, ValueError):
        return str(dec)


def communities():
    js = (
        "const m = db.getSiblingDB('pretendo_miiverse'), posts = {};"
        "m.posts.aggregate([{$group: {_id: '$community_id', n: {$sum: 1}}}]).forEach(g => posts[g._id] = g.n);"
        "const c = m.communities.find({}, {_id: 0, community_id: 1, name: 1, description: 1, type: 1, parent: 1,"
        " platform_id: 1, title_id: 1, owner: 1, created_at: 1}).toArray();"
        "const s = db.getSiblingDB('pretendo_account').servers.find({access_mode: 'prod'},"
        " {_id: 0, game_server_id: 1, client_id: 1, service_name: 1}).toArray();"
        "print(EJSON.stringify({communities: c, posts: posts, servers: s}, {relaxed: true}));"
    )
    data = mongo_eval(js)
    if "error" in data:
        return data
    presets = community_presets()
    known = {}  # serveurs enregistrés dans le serveur de comptes : ID de jeu ou client_id -> nom
    for s in data.get("servers", []):
        if s.get("game_server_id"):
            known["nex:" + str(s["game_server_id"]).upper()] = s.get("service_name", "")
        if s.get("client_id"):
            known["service:" + str(s["client_id"]).lower()] = s.get("service_name", "")
    for p in presets:
        for srv in p["servers"]:
            key = srv["kind"] + ":" + srv["id"]
            srv["installed"] = key in known
            srv["name"] = known.get(key, "")
    by_id = {p["id"]: p for p in presets}
    region_of = {t["hex"]: t["region"] for p in presets for t in p["titles"]}
    posts = data.get("posts", {})
    allc = data.get("communities", [])
    names = {c.get("community_id"): c.get("name", "") for c in allc}
    subs = {}
    for c in allc:
        if c.get("type", 0) != 0 and c.get("parent"):
            subs[c["parent"]] = subs.get(c["parent"], 0) + 1
    main, sub = [], []
    for c in allc:
        cid = c.get("community_id")
        row = {"id": cid, "name": c.get("name", ""), "description": c.get("description", ""),
               "platform": PLATFORM_LABELS.get(c.get("platform_id"), str(c.get("platform_id", ""))),
               "posts": posts.get(cid, 0), "created_at": c.get("created_at", "")}
        if c.get("type", 0) == 0:
            preset = by_id.get(cid)
            row.update({"titles": [{"hex": _hex(t), "region": region_of.get(_hex(t), "")} for t in c.get("title_id") or []],
                        "subs": subs.get(cid, 0), "preset": bool(preset), "auto": bool(preset and preset["auto"]),
                        "fixed": [t["hex"] for t in preset["titles"]] if preset else []})
            row["deletable"] = not row["auto"] and row["posts"] == 0 and row["subs"] == 0
            main.append(row)
        else:
            row.update({"parent": c.get("parent") or "", "parent_name": names.get(c.get("parent"), "")})
            sub.append(row)
    main.sort(key=lambda r: int(r["id"]) if str(r["id"]).isdigit() else 0)
    sub.sort(key=lambda r: str(r["created_at"]), reverse=True)
    used = {t["hex"]: r for r in main for t in r["titles"]}
    for p in presets:
        exists = next((r for r in main if r["id"] == p["id"]), None)
        clash = next((used[t["hex"]] for t in p["titles"] if t["hex"] in used), None)
        p["created"] = bool(exists)
        p["taken_by"] = "" if exists or not clash else "%s (nº %s)" % (clash["name"], clash["id"])
    return {"presets": presets, "main": main, "sub": sub}


def _community_text(body):
    name = str(body.get("name", "")).strip()
    desc = str(body.get("description", "")).strip() or name
    if not 0 < len(name) <= 64 or len(desc) > 300 or _CTRL.search(name) or _CTRL.search(desc.replace("\n", " ")):
        return None, None, "nom (1 à 64 caractères) ou description (300 au plus) invalide"
    return name, desc, ""


def _community_titles(values, platform):
    if not isinstance(values, list) or not 0 < len(values) <= 12:
        return None, "de 1 à 12 Title ID"
    out = []
    for v in values:
        v = str(v).strip().upper().replace("-", "")
        if not re.match(r"^[0-9A-F]{16}$", v):
            return None, "Title ID invalide : %s (16 chiffres hexadécimaux)" % v
        if platform in TITLE_PREFIX and not v.startswith(TITLE_PREFIX[platform]):
            return None, "%s n'est pas un jeu %s (préfixe %s attendu)" % (v, "Wii U" if platform == "wiiu" else "3DS", TITLE_PREFIX[platform])
        if v not in out:
            out.append(v)
    return out, ""


def _community_write(js, data):
    r = mongo_eval("const d = %s, m = db.getSiblingDB('pretendo_miiverse');%s" % (json.dumps(data), js))
    if "error" in r:
        return {"ok": False, "error": r["error"]}
    return {"ok": not r.get("refused"), "error": r.get("refused", ""), "id": r.get("id", "")}


def _community_images(result):
    """Icône et images de l'application Miiverse d'une communauté créée ou renommée, sans attendre le prochain démarrage."""
    tool = "/usr/local/bin/pretendo-icones"
    if result.get("ok") and os.path.exists(tool):
        subprocess.Popen([tool, "apply", "--quiet", "--no-restart"], env=dict(os.environ, PRETENDO_DIR=INSTALL_DIR),
                         stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return result


# refus si une autre communauté principale porte déjà un de ces titres
_CLASH_JS = (
    "const clash = m.communities.findOne({type: 0, community_id: {$ne: d.id}, title_id: {$in: d.titles}});"
    "if (clash) { print(EJSON.stringify({refused: 'Title ID déjà dans la communauté ' + clash.name + ' (nº ' + clash.community_id + ')'})); quit(); }"
)


def community_create(body):
    name, desc, err = _community_text(body)
    if err:
        return {"ok": False, "error": err}
    preset = None
    if body.get("preset"):
        preset = next((p for p in community_presets() if p["id"] == str(body["preset"])), None)
        if not preset:
            return {"ok": False, "error": "jeu inconnu dans la liste"}
        platform, titles = preset["platform"], [t["hex"] for t in preset["titles"]]
    else:
        platform = body.get("platform")
        if platform not in COMMUNITY_PLATFORMS:
            return {"ok": False, "error": "console : Wii U ou 3DS"}
        titles, err = _community_titles(body.get("titles"), platform)
        if err:
            return {"ok": False, "error": err}
    data = {"id": preset["id"] if preset else "", "name": name, "description": desc,
            "platform_id": COMMUNITY_PLATFORMS.get(platform, 0), "titles": [str(int(t, 16)) for t in titles],
            "start": CUSTOM_COMMUNITY_START}
    js = (
        "if (!d.id) { const ids = new Set(m.communities.distinct('community_id')); let n = d.start;"
        " while (ids.has(String(n)) || n %% 5000 === 0) n += 100; d.id = String(n); }"  # pas un numéro de tournoi MK8
        "if (m.communities.findOne({community_id: d.id})) { print(EJSON.stringify({refused: 'le numéro ' + d.id + ' est déjà pris'})); quit(); }"
        "%s"
        "m.communities.insertOne({platform_id: d.platform_id, name: d.name, description: d.description, open: true,"
        " allows_comments: true, type: 0, parent: null, owner: 0, created_at: new Date(), empathy_count: 0, followers: 0,"
        " has_shop_page: 0, icon: '', title_id: d.titles, community_id: d.id, olive_community_id: d.id, is_recommended: 0,"
        " app_data: '', user_favorites: [], permissions: {open: true, minimum_new_post_access_level: 0,"
        " minimum_new_comment_access_level: 0, minimum_new_community_access_level: 0}});"
        "print(EJSON.stringify({id: d.id}));" % _CLASH_JS
    )
    return _community_images(_community_write(js, data))


def community_edit(body):
    cid = str(body.get("id", ""))
    if not cid.isdigit():
        return {"ok": False, "error": "numéro invalide"}
    name, desc, err = _community_text(body)
    if err:
        return {"ok": False, "error": err}
    titles, err = _community_titles(body.get("titles"), body.get("platform"))
    if err:
        return {"ok": False, "error": err}
    preset = next((p for p in community_presets() if p["id"] == cid), None)
    missing = [t["hex"] for t in (preset or {}).get("titles", []) if t["hex"] not in titles]
    if missing:
        return {"ok": False, "error": "les Title ID de la liste des jeux ne peuvent pas être retirés : %s" % ", ".join(missing)}
    data = {"id": cid, "name": name, "description": desc, "titles": [str(int(t, 16)) for t in titles]}
    js = (
        "if (!m.communities.findOne({type: 0, community_id: d.id})) { print(EJSON.stringify({refused: 'communauté principale introuvable'})); quit(); }"
        "%s"
        "m.communities.updateOne({type: 0, community_id: d.id}, {$set: {name: d.name, description: d.description, title_id: d.titles}});"
        "print(EJSON.stringify({id: d.id}));" % _CLASH_JS
    )
    return _community_images(_community_write(js, data))


def community_delete(body):
    cid = str(body.get("id", ""))
    if not cid.isdigit():
        return {"ok": False, "error": "numéro invalide"}
    if any(p["id"] == cid and p["auto"] for p in community_presets()):
        return {"ok": False, "error": "communauté recréée à chaque démarrage : elle ne se supprime pas"}
    js = (
        "if (m.posts.countDocuments({community_id: d.id}) || m.communities.countDocuments({parent: d.id})) {"
        " print(EJSON.stringify({refused: 'la communauté a des messages ou des sous-communautés'})); quit(); }"
        "const r = m.communities.deleteOne({type: 0, community_id: d.id});"
        "print(EJSON.stringify(r.deletedCount ? {id: d.id} : {refused: 'communauté principale introuvable'}));"
    )
    return _community_write(js, {"id": cid})


ACCESS_LEVELS = (0, 3)  # joueur, développeur


def set_access_level(pid, level):
    r = mongo_eval("const r = db.getSiblingDB('pretendo_account').pnids.updateOne({pid: %d}, {$set: {access_level: %d}});"
                   "print(EJSON.stringify({matched: r.matchedCount}));" % (pid, level))
    with _lock:
        _cache.pop("accounts", None)
    if "error" in r:
        return {"ok": False, "error": r["error"]}
    return {"ok": r.get("matched") == 1, "error": "" if r.get("matched") == 1 else "compte introuvable"}


# Exécuté dans le conteneur du serveur de comptes, qui a bcrypt et la base. Même calcul et mêmes jetons annulés que
# sa propre réinitialisation (services/grpc/api/v2/reset-password.ts). Mot de passe reçu sur l'entrée standard :
# il n'apparaît ni dans la liste des processus, ni dans un journal.
PASSWORD_JS = r"""
const crypto = require('crypto'), bcrypt = require('bcrypt'), mongoose = require('mongoose');
let input = '';
process.stdin.on('data', d => input += d).on('end', async () => {
  const end = async r => { console.log(JSON.stringify(r)); await mongoose.disconnect(); };
  try {
    const { pid, password } = JSON.parse(input);
    await mongoose.connect(process.env.PN_ACT_CONFIG_MONGO_CONNECTION_STRING, { serverSelectionTimeoutMS: 10000 });
    const db = mongoose.connection.db, pnids = db.collection('pnids');
    const p = await pnids.findOne({ pid }, { projection: { usernameLower: 1, deleted: 1 } });
    if (!p || p.deleted) return end({ error: 'compte introuvable' });
    if (p.usernameLower === password.toLowerCase()) return end({ error: "le mot de passe doit être différent du nom du compte" });
    const id = Buffer.alloc(4);
    id.writeUInt32LE(pid);
    const hash = crypto.createHash('sha256').update(Buffer.concat([id, Buffer.from('\x02\x65\x43\x46'), Buffer.from(password)])).digest('hex');
    const r = await pnids.updateOne({ pid }, { $set: { password: await bcrypt.hash(hash, 10) } });
    for (const c of ['independentservicetokens', 'nextokens', 'oauthtokens', 'passwordresettokens']) await db.collection(c).deleteMany({ pid });
    await end({ matched: r.matchedCount });
  } catch (e) { await end({ error: e.message }); }
});
"""


def password_problem(password):
    """Règles du serveur de comptes ; caractères limités à ceux qui se tapent sans peine sur une console."""
    if not re.fullmatch(r"[A-Za-z0-9._-]{6,16}", password):
        return "6 à 16 caractères : lettres sans accent, chiffres, point, tiret ou tiret bas"
    if sum(bool(re.search(c, password)) for c in ("[A-Za-z]", "[0-9]", "[._-]")) < 2:
        return "mélangez au moins deux sortes de caractères (lettres, chiffres, ponctuation)"
    if re.search(r"(.)\1\1", password):
        return "pas trois fois de suite le même caractère"
    return ""


def reset_password(pid, password):
    problem = password_problem(password)
    if problem:
        return {"ok": False, "error": problem}
    _, out, err = run(["docker", "compose", "exec", "-T", "account", "node", "-e", PASSWORD_JS], timeout=40,
                      data=json.dumps({"pid": pid, "password": password}))
    try:
        r = json.loads(out.strip().splitlines()[-1])
    except (ValueError, IndexError):
        return {"ok": False, "error": (err or "serveur de comptes injoignable").strip()[:300]}
    if r.get("error") or r.get("matched") != 1:
        return {"ok": False, "error": r.get("error") or "compte introuvable"}
    return {"ok": True}


def load_password():
    with open(PASSWORD_FILE) as fh:
        return fh.read().strip()


PAGE = r"""<!doctype html>
<html lang="fr"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Pretendo LAN</title>
<style>
:root{--bg:#f6f7f9;--card:#fff;--fg:#1d2330;--mut:#667085;--line:#e4e7ec;--ok:#12805c;--bad:#c4320a;--acc:#5b3fd6}
@media (prefers-color-scheme:dark){:root{--bg:#12141a;--card:#1b1e26;--fg:#e6e8ee;--mut:#98a2b3;--line:#2b303b;--ok:#3ccb8f;--bad:#ff7a59;--acc:#9b87ff}}
*{box-sizing:border-box}body{margin:0;font:14px/1.45 system-ui,sans-serif;background:var(--bg);color:var(--fg)}
header{display:flex;gap:16px;align-items:center;padding:12px 20px;border-bottom:1px solid var(--line);background:var(--card);flex-wrap:wrap}
h1{font-size:17px;margin:0}nav{display:flex;gap:4px;flex-wrap:wrap}
nav button{background:none;border:0;color:var(--mut);padding:7px 12px;border-radius:7px;cursor:pointer;font:inherit}
nav button.on{background:var(--bg);color:var(--fg);font-weight:600}
main{padding:20px;max-width:1300px;margin:auto}section{display:none}section.on{display:block}
.card{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:14px;margin-bottom:16px;overflow-x:auto}
table{border-collapse:collapse;width:100%}th,td{text-align:left;padding:6px 10px;border-bottom:1px solid var(--line);white-space:nowrap}
th{color:var(--mut);font-weight:500;font-size:12px}.ok{color:var(--ok)}.bad{color:var(--bad)}.mut{color:var(--mut)}
button.act{border:1px solid var(--line);background:var(--card);color:var(--fg);border-radius:6px;padding:3px 10px;cursor:pointer;font:inherit}
button.act:hover{border-color:var(--acc)}button.warn{color:var(--bad)}
pre{background:#0d1017;color:#d0d6e2;padding:12px;border-radius:8px;max-height:70vh;overflow:auto;font-size:12px;white-space:pre-wrap;word-break:break-all;margin:0}
.row{display:flex;gap:10px;align-items:center;flex-wrap:wrap;margin-bottom:10px}
select,input{font:inherit;padding:5px 8px;border:1px solid var(--line);border-radius:6px;background:var(--card);color:var(--fg)}
.kpis{display:flex;gap:12px;flex-wrap:wrap;margin-bottom:16px}.kpi{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:10px 16px;min-width:150px}
.kpi b{display:block;font-size:22px}.kpi span{color:var(--mut);font-size:12px}#msg{color:var(--mut)}
.pg{height:8px;background:var(--line);border-radius:4px;overflow:hidden;margin:6px 0;min-width:110px}.pg i{display:block;height:100%;background:var(--acc)}
input:disabled,button.act:disabled{opacity:.5;cursor:not-allowed}.frm th{vertical-align:top;width:200px;white-space:normal}.frm td{white-space:normal}textarea{border:1px solid var(--line);border-radius:6px;background:var(--card);color:var(--fg);padding:6px}
</style></head><body>
<header><h1>Pretendo LAN</h1><nav>
<button data-t="svc" class="on">Services</button><button data-t="cnx">Connexions</button>
<button data-t="log">Logs</button><button data-t="acc">Comptes</button><button data-t="mail">Mails</button>
<button data-t="ink">Inkay</button><button data-t="cert">Clés &amp; certificats</button><button data-t="dhcp">DHCP</button><button data-t="spl">Splatoon</button><button data-t="com">Communautés</button><button data-t="maj">Mises à jour des jeux</button></nav><span id="msg"></span></header>
<main>
<section id="svc" class="on">
 <div class="kpis" id="kpis"></div>
 <div class="card"><div class="row"><b>Conteneurs</b><span class="mut">rafraîchi toutes les 10 s</span>
 <span style="flex:1"></span><button class="act warn" onclick="restart('all')">Tout redémarrer</button></div>
 <table><thead><tr><th>Service</th><th>État</th><th>Statut</th><th>CPU</th><th>RAM</th><th>UDP</th><th></th></tr></thead><tbody id="svcb"></tbody></table></div>
</section>
<section id="cnx">
 <div class="card"><b>Consoles connectées aux serveurs de jeu (NEX / UDP)</b><p class="mut" id="nexerr"></p>
 <table><thead><tr><th>Console</th><th>Serveur</th><th>Ports</th></tr></thead><tbody id="nexb"></tbody></table></div>
 <div class="card"><b>Dernières requêtes HTTP des consoles</b><p class="mut" id="httperr"></p>
 <table><thead><tr><th>Heure</th><th>Console</th><th>Méthode</th><th>Hôte</th><th>Chemin</th><th>Code</th></tr></thead><tbody id="httpb"></tbody></table></div>
</section>
<section id="log">
 <div class="card"><div class="row"><select id="lsvc"></select>
 <select id="lnum"><option>100</option><option selected>300</option><option>1000</option></select>
 <input id="lfilter" placeholder="filtrer…"><label><input type="checkbox" id="lauto" checked> auto</label>
 <button class="act" onclick="loadLogs()">Rafraîchir</button></div><pre id="logs">…</pre></div>
</section>
<section id="acc">
 <div class="card"><b>PNID (comptes)</b> <span class="mut" id="accerr"></span>
 <table><thead><tr><th>PID</th><th>Nom</th><th>Mii</th><th>En ligne</th><th>Console</th><th>Jeu</th><th>E-mail</th><th>Activé</th><th>Créé le</th><th></th></tr></thead><tbody id="accb"></tbody></table>
 <p class="mut">En ligne : connecté au serveur d'amis (console allumée et en ligne). Dernière connexion en heure UTC.
 Activer un compte valide son e-mail, comme le lien du mail de confirmation, et envoie le mail « Email address confirmed ».</p></div>
 <div class="card" id="accview" style="display:none"><div class="row"><b id="acctitle"></b></div><table><tbody id="accinfo"></tbody></table>
 <div class="row" style="margin-top:14px"><b>Pays, région et fuseau horaire</b></div>
 <div class="row"><select id="lcountry"></select><select id="lregion"></select><select id="ltz"></select>
 <button class="act" onclick="saveLoc()">Enregistrer</button><span class="mut" id="locmsg"></span></div>
 <p class="mut">Mêmes listes que sur la console. Éteignez puis rallumez la console pour qu'elle relise le compte.</p>
 <div class="row" id="pwcard" style="margin-top:14px"><b>Réinitialiser le mot de passe</b></div>
 <div class="row"><input id="pwnew" size="18" maxlength="16" autocomplete="off" spellcheck="false" aria-label="Nouveau mot de passe">
 <button class="act" onclick="pwGen()">En proposer un autre</button><button class="act" onclick="savePw()">Réinitialiser</button><span class="mut" id="pwmsg"></span></div>
 <p class="mut">Pour un mot de passe oublié. Gardez celui qui est proposé ou tapez le vôtre (6 à 16 caractères), puis saisissez-le sur la console
 à la prochaine connexion. L'ancien ne fonctionnera plus. Notez-le : il ne pourra plus être affiché ensuite.</p>
 <div class="row" style="margin-top:14px"><b>Niveau d'accès</b></div>
 <div class="row"><select id="lacc"><option value="0">0 : joueur</option><option value="3">3 : développeur</option></select>
 <button class="act" onclick="saveAccess()">Enregistrer</button><span class="mut" id="accmsg"></span></div>
 <p class="mut">Le niveau 3 (développeur) donne au compte : un badge « officiel » sur ses messages Miiverse et ses messages privés ;
 l'accès à l'administration web de Juxtaposition (juxt.pretendo.network, depuis un PC réglé sur le proxy de ce serveur ; pas encore essayé avec Pretendo LAN) ;
 le choix des serveurs « test » et « dev » dans les réglages du compte. À réserver à un compte d'administration.
 Pris en compte à la prochaine connexion : éteignez puis rallumez la console.</p></div>
 <div class="card"><div class="row"><b>Textes de l'inscription sur la console</b><span class="mut" id="agrstate"></span></div>
 <p class="mut">Affichés après la création du Mii, une fois la langue choisie : d'abord le texte principal, puis le second. Appliqués aux prochaines inscriptions, sans redémarrage.</p>
 <div class="row"><label>Langue <select id="agrlang"></select></label><button class="act warn" onclick="delLang()">Retirer cette langue</button>
 <span style="flex:1"></span><select id="agradd"></select><button class="act" id="agraddb" onclick="addLang()">Ajouter la langue</button></div>
 <p class="mut">4 langues au plus, au choix : la Wii U les affiche dans une fenêtre de 4 boutons, et se fige avant de l'afficher s'il y en a davantage.</p>
 <div class="row"><label style="flex:1">Titre principal<br><input id="agr_main_title" maxlength="100" style="width:100%"></label></div>
 <div class="row"><label style="flex:1">Texte principal<br><textarea id="agr_main_text" maxlength="8000" rows="6" style="width:100%;font:inherit"></textarea></label></div>
 <div class="row"><label style="flex:1">Second titre<br><input id="agr_sub_title" maxlength="100" style="width:100%"></label></div>
 <div class="row"><label style="flex:1">Second texte<br><textarea id="agr_sub_text" maxlength="8000" rows="6" style="width:100%;font:inherit"></textarea></label></div>
 <div class="row"><label>Bouton accepter <input id="agr_agree_text" maxlength="40"></label><label>Bouton refuser <input id="agr_non_agree_text" maxlength="40"></label></div>
 <div class="row"><button class="act" onclick="saveAgr(false)">Enregistrer</button><button class="act" onclick="saveAgr(true)">Copier dans toutes les langues et enregistrer</button>
 <button class="act warn" onclick="resetAgr()">Revenir aux textes d'origine</button><span class="mut" id="agrmsg"></span></div></div>
</section>
<section id="mail">
 <div class="card"><div class="row"><b>Mails envoyés par le serveur (Mailpit)</b><span class="mut" id="mailerr"></span>
 <span style="flex:1"></span><button class="act warn" onclick="delMails()">Tout supprimer</button></div>
 <table><thead><tr><th>Date</th><th>Destinataire</th><th>Sujet</th></tr></thead><tbody id="mailb"></tbody></table></div>
 <div class="card" id="mailview" style="display:none"><div class="row"><b id="msubj"></b></div>
 <div id="mlinks"></div><pre id="mtext"></pre>
 <iframe id="mhtml" sandbox="" style="width:100%;height:420px;border:1px solid var(--line);border-radius:8px;margin-top:10px;background:#fff"></iframe></div>
</section>
<section id="ink">
 <div class="card"><div class="row"><b>Inkay de ce serveur</b><span id="inketat"></span></div>
 <p>Inkay connecte une Wii U équipée d'<b>Aroma</b> à ce serveur, application Miiverse comprise. Il contient le certificat de ce serveur : celui d'un autre serveur ne convient pas.</p>
 <div class="row"><button class="act" id="inkgo" onclick="inkCompile()">Compiler</button>
 <a class="act" id="inkzip" style="display:none;text-decoration:none;padding:3px 10px;border:1px solid var(--line);border-radius:6px;color:var(--fg)" href="/inkay/inkay-carte-sd.zip">Télécharger pour la carte SD (.zip)</a></div>
 <p id="inktache" style="white-space:pre-line"></p><p id="inkmsg"></p></div>
 <div class="card"><div class="row"><b>Affichage sur la Wii U</b></div>
 <table class="frm"><tbody>
 <tr><th>Nom du réseau</th><td><input id="ink_reseau" size="34" oninput="inkEdit()"><br><span class="mut">Utilisé dans le message de démarrage et dans le menu d'Aroma, traduit dans la langue de la console.</span></td></tr>
 <tr><th>Message au démarrage</th><td><input id="ink_message" size="50" oninput="inkEdit()"><br><span class="mut">Vide : message d'origine, dans la langue de la console. Sinon, votre texte pour toutes les langues. Aperçu : « <span id="inkapercu"></span> »</span></td></tr>
 <tr><th>Afficher ce message</th><td><label><input type="checkbox" id="ink_afficher" onchange="inkEdit()"> au démarrage de la console</label></td></tr>
 <tr><th>Langue d'Inkay</th><td><select id="ink_langue" onchange="inkEdit()"></select></td></tr>
 <tr><th>Nom dans le menu d'Aroma</th><td><input id="ink_plugin" size="34" oninput="inkEdit()"></td></tr>
 </tbody></table>
 <p class="mut">L'affichage du message et la langue sont des choix de départ : une Wii U qui a déjà lancé cet Inkay garde ceux de son menu d'Aroma (L + bas + SELECT).</p>
 <div class="row" style="margin-top:14px"><b>Connexion au serveur</b><button class="act" id="inkedit" onclick="inkUnlock()">Éditer</button>
 <button class="act" id="inkreset" style="display:none" onclick="inkServer()">Valeurs de ce serveur</button><span class="mut">Remplie d'après ce serveur : rien à changer en usage normal.</span></div>
 <table class="frm"><tbody>
 <tr><th>Domaine</th><td><input id="ink_domaine" size="20" disabled oninput="inkEdit()"> <span class="mut" id="inkdom"></span></td></tr>
 <tr><th>Certificat (CA)</th><td><code id="inkca" style="white-space:normal;word-break:break-all"></code>
 <textarea id="ink_ca" rows="6" style="display:none;width:100%;max-width:640px;font:12px monospace;margin-top:6px" placeholder="Vide : certificat de ce serveur. Sinon, collez un certificat (-----BEGIN CERTIFICATE-----)" oninput="inkEdit()"></textarea></td></tr>
 <tr><th>Version d'Inkay</th><td id="inkver"></td></tr>
 <tr><th>DNS à régler sur la Wii U</th><td id="inkdns"></td></tr>
 </tbody></table>
 <div class="row" style="margin-top:12px"><button class="act" onclick="inkSave(true)">Enregistrer et compiler</button><button class="act" onclick="inkSave(false)">Enregistrer</button>
 <button class="act" onclick="inkCancel()">Annuler les changements</button><button class="act warn" onclick="inkDefaults()">Réglages d'origine</button><span id="inkform"></span></div></div>
 <div class="card"><div class="row"><b>Envoyer vers les consoles</b></div>
 <p>Sur chaque Wii U : <b>Aroma d'avril 2026 ou plus récent</b> (à mettre à jour avec Aroma Updater) et <b>FTPiiU</b> lancé. Après l'envoi, éteignez puis rallumez la console.</p>
 <table><thead><tr><th></th><th>Wii U</th><th>Connexion</th><th>Vue par le serveur</th><th>Inkay envoyé</th><th></th></tr></thead><tbody id="inkb"></tbody></table>
 <div class="row" style="margin-top:10px"><button class="act" id="inksend" onclick="inkSend([...window._inkSel])">Envoyer aux consoles cochées</button>
 <span style="flex:1"></span><label>Autre Wii U, adresse IP <input id="inkip" size="15" maxlength="15" placeholder="192.168.0.102"></label><button class="act" id="inksend2" onclick="inkSend([$('#inkip').value.trim()])">Envoyer</button></div>
 <p><label><input type="checkbox" id="inkforce"> Envoyer même si la version d'Aroma n'est pas reconnue</label></p>
 <p class="mut">Chaque fichier est relu après la copie. Si Aroma est trop ancien ou si la copie échoue, la console garde son Inkay actuel.
 Une console indiquée « sans Inkay » n'est pas modifiée ou utilise SSSL : l'envoi n'a d'effet que si Aroma y est installé.</p></div>
</section>
<section id="cert">
 <div class="card"><b>Certificat mitmproxy (compilé dans Inkay)</b><table><tbody id="certb"></tbody></table>
 <div class="row" style="margin-top:12px"><button class="act" onclick="certExport()">Copier le CA sur l'hôte</button>
 <a class="act" style="text-decoration:none;padding:3px 10px;border:1px solid var(--line);border-radius:6px;color:var(--fg)" href="/cert/mitmproxy-ca-cert.pem">Télécharger le CA (.pem)</a>
 <a class="act" style="text-decoration:none;padding:3px 10px;border:1px solid var(--line);border-radius:6px;color:var(--fg)" href="/cert/mitmproxy-ca-cert.cer">Télécharger le CA (.cer)</a>
 <button class="act" onclick="document.querySelector('nav button[data-t=ink]').click()">Ouvrir l'onglet Inkay</button></div>
 <p class="mut">Le CA est généré une fois et valable 10 ans. S'il change, la Wii U ne peut plus se connecter tant qu'Inkay n'est pas recompilé et copié sur la carte SD.
 L'horloge de la Wii U doit être à l'heure : une date antérieure à la création du CA fait échouer le HTTPS.
 Pour ouvrir les pages Pretendo depuis un PC, installez ce CA dans le navigateur et réglez son proxy sur ce serveur, port 8080.</p>
 <pre id="certout" style="display:none"></pre></div>
 <div class="card"><b>SpotPass (clés BOSS)</b><table><tbody id="bossb"></tbody></table>
 <div class="row" style="margin-top:12px"><input type="file" id="bossfile" accept=".bin,.txt">
 <button class="act" onclick="bossUpload()">Importer le fichier</button>
 <button class="act" onclick="bossFtp()">Récupérer depuis la Wii U (FTP)</button></div>
 <p class="mut">Wii U : <code>boss_keys.bin</code> (racine de la SD après l'outil d'extraction). 3DS : <code>aes_keys.txt</code> (GodMode9).
 Les clés sont communes à toutes les consoles : un seul import suffit. Elles ne servent qu'à chiffrer du nouveau contenu SpotPass ; elles ne sont jamais affichées.</p>
 <pre id="bossout" style="display:none"></pre></div>
</section>
<section id="dhcp">
 <div class="card"><div class="row"><b>Serveur DHCP des consoles</b><span id="dhcpstate"></span></div>
 <p class="mut">Distribue les adresses IP aux Wii U, 3DS et autres machines, avec le DNS de ce serveur : rien à régler sur les consoles.
 À n'activer que sur un réseau <b>sans autre DHCP</b> (box ou routeur) : deux DHCP se disputeraient les machines. L'activation est refusée si un autre DHCP répond.</p>
 <div class="row"><label>Sous-réseau <input id="d_subnet" size="15"></label><label>Masque <input id="d_netmask" size="15"></label>
 <label>Passerelle <input id="d_gateway" size="15" placeholder="aucune"></label><span class="mut" id="d_dns"></span></div>
 <div class="row"><label>Première adresse <input id="d_range_start" size="15"></label><label>Dernière adresse <input id="d_range_end" size="15"></label>
 <span id="d_count" class="mut"></span><label>Durée du bail (heures) <input id="d_lease_hours" type="number" min="1" max="8760" style="width:90px"></label></div>
 <div class="row"><label>Réservation automatique à la première connexion <select id="d_reserve"><option value="all">toutes les machines</option>
 <option value="nintendo">Wii U et 3DS seulement (adresses MAC Nintendo)</option></select></label></div>
 <div class="row"><button class="act" onclick="dhcpSave()">Enregistrer</button><button class="act" id="d_on" onclick="dhcpOn()">Activer le DHCP</button>
 <button class="act warn" id="d_off" onclick="dhcpOff()">Désactiver le DHCP</button><span id="dhcpmsg" class="mut"></span></div>
 <p class="mut">Chaque machine garde l'adresse reçue à sa première connexion (réservation permanente, modifiable ci-dessous). La plage doit éviter l'IP du serveur et celle du test NAT.</p></div>
 <div class="card"><div class="row"><b>Réservations</b><span class="mut" id="rescount"></span></div>
 <table><thead><tr><th>Adresse MAC</th><th>IP</th><th>Nom</th><th>Type</th><th>Première connexion (UTC)</th><th>Bail jusqu'au (UTC)</th><th></th></tr></thead><tbody id="resb"></tbody></table>
 <div class="row" style="margin-top:12px"><input id="r_mac" placeholder="aa:bb:cc:dd:ee:ff" size="17"><input id="r_ip" placeholder="IP" size="15">
 <input id="r_name" placeholder="nom (facultatif)" maxlength="40"><button class="act" onclick="resSave()">Ajouter ou modifier</button><span class="mut" id="resmsg"></span></div>
 <p class="mut">Une nouvelle adresse est prise par la console à son prochain bail : éteignez-la et rallumez-la.</p></div>
 <div class="card"><b>Baux sans réservation</b><table><thead><tr><th>Adresse MAC</th><th>IP</th><th>Nom de la machine</th><th>Bail jusqu'au (UTC)</th></tr></thead><tbody id="leaseb"></tbody></table></div>
</section>
<section id="spl">
 <div class="card"><div class="row"><b>Splatoon : rotation des stages (SpotPass)</b><span id="splstate"></span>
 <span style="flex:1"></span><button class="act" onclick="loadSpl()">Rafraîchir</button></div>
 <table><tbody id="splinfo"></tbody></table>
 <p class="mut">Le jeu télécharge la rotation et le fichier Splatfest à son lancement : sans eux, pas de mode en ligne (erreur 104-0265).
 Une nouvelle rotation est prise par chaque console au prochain lancement de Splatoon ; tant qu'une console n'a pas relancé le jeu, elle garde l'ancienne.</p></div>
 <div class="card"><div class="row"><b>Images du Splatfest (obligatoires)</b><span id="splimgstate"></span></div>
 <table><tbody id="splimg"></tbody></table>
 <div class="row" id="splprev" style="margin-top:8px;flex-wrap:wrap;gap:8px"></div>
 <p class="mut">Splatoon les télécharge avec le fichier Splatfest : <code>HapTexture.bfres</code> (t-shirts des équipes) et <code>PanelTexture.bfres</code> (panneau d'annonce).
 <b>Sans elles, aucun message d'erreur</b>, mais la console n'affiche ni l'annonce des stages ni les joueurs sur la place, et les salons renvoient sur la place.
 Une console qui les a déjà reçues les garde : leur absence ne se voit que sur un profil neuf ou après l'effacement des données de Splatoon.
 Les images d'origine sont des fichiers de Nintendo, non livrés : l'installation les récupère dans l'historique public du serveur SpotPass de Pretendo,
 et à défaut met en service des images fabriquées par Pretendo LAN, livrées avec lui et validées sur console. Elles sont gardées sur ce serveur (comprises dans les sauvegardes).</p>
 <div class="row" style="margin-top:10px"><button class="act" onclick="splImgFetch()">Récupérer depuis l'historique de Pretendo (Internet)</button>
 <button class="act" onclick="splImgDefault()">Revenir aux images livrées avec Pretendo LAN</button></div>
 <div class="row"><input type="file" id="splimgfile" multiple accept=".bfres,.boss,application/octet-stream">
 <button class="act" onclick="splImgUpload()">Importer les fichiers</button></div>
 <div class="row"><label>IP de la Wii U <input id="splimgip" size="15" placeholder="192.168.0.x"></label>
 <button class="act" id="splimgftpb" onclick="splImgFtp()">Importer depuis la Wii U (FTP)</button><span id="splimgftpno" class="bad"></span></div>
 <p class="mut">Fichiers : en clair (BFRES, comme sur la console) ou chiffrés pour la Wii U ; en clair, il faut les clés BOSS de la Wii U (onglet <i>Clés &amp; certificats</i>) pour les chiffrer.
 Depuis une Wii U : elle doit avoir déjà reçu les images par SpotPass (Splatoon lancé au moins une fois sur un serveur qui les sert, celui de Pretendo par exemple), sans effacement des données de Splatoon depuis.
 Lancez FTPiiU sur la console (plugin d'Aroma), avec l'accès aux fichiers système autorisé dans ses réglages : les images sont lues dans son stockage SpotPass (<code>/storage_mlc/usr/boss</code>), en clair, puis chiffrées avec les clés BOSS.</p>
 <pre id="splimgout" style="display:none"></pre></div>
 <div class="card"><div class="row"><b>Fabriquer nos propres images du Splatfest</b><span id="splmkstate"></span></div>
 <p class="mut">Sans images à fournir : couleurs unies des deux équipes et textes de votre choix (panneau : équipe A à gauche, équipe B à droite, titre en haut ; t-shirts : couleur de l'équipe et son nom, devant et dos).
 Pour personnaliser davantage, fournissez vos propres images, qui remplacent celles dessinées : <b>PNG ou JPEG, aux tailles exactes</b> ci-dessous.
 Les images fabriquées sont chiffrées avec les <b>clés BOSS de la Wii U</b> (onglet <i>Clés &amp; certificats</i>) : sans elles, la fabrication est bloquée.</p>
 <div id="splmkform"><div class="row" style="margin-top:10px"><label>Titre (facultatif) <input id="mk_title" maxlength="40" size="30"></label></div>
 <div class="row"><label>Équipe A <input id="mk_ta" maxlength="24" size="18"></label><input type="color" id="mk_ca" value="#e6289f">
 <label>Équipe B <input id="mk_tb" maxlength="24" size="18"></label><input type="color" id="mk_cb" value="#78c814"></div>
 <div class="row"><label>Panneau, 960×540 <input type="file" id="mk_panel" accept="image/png,image/jpeg"></label></div>
 <div class="row"><label>T-shirt A, 512×512 <input type="file" id="mk_sa" accept="image/png,image/jpeg"></label>
 <label>T-shirt B, 512×512 <input type="file" id="mk_sb" accept="image/png,image/jpeg"></label></div>
 <div class="row"><button class="act" id="mk_btn" onclick="splMake()">Générer et publier</button><span id="mkmsg" class="mut"></span></div></div>
 <p class="mut">Le t-shirt est un patron déplié du vêtement (devant et dos en haut à gauche de l'image, le reste couvre les autres parties) : une couleur unie avec un texte donne un résultat propre ; une image fournie doit suivre ce patron.
 Le Splatfest servi est terminé (2016) : la console ne montre sans doute pas ces images, mais elles doivent être présentes. Elles serviront aussi à nos propres Splatfests.
 <b>Images jamais essayées sur console : essayez-les d'abord avec un compte jetable</b>, une image refusée par le jeu pouvant effacer la sauvegarde de Splatoon.
 Pour revenir aux images d'origine : <i>Récupérer depuis l'historique de Pretendo</i>.</p></div>
 <div class="card"><b>Créneaux</b> <span class="mut">(heure de ce navigateur)</span>
 <table><thead><tr><th>Début</th><th>Durée</th><th>Match classique : Guerre de territoire</th><th>Match pro</th><th></th></tr></thead><tbody id="splslots"></tbody></table></div>
 <div class="card"><b>Nouvelle rotation, à partir de maintenant</b>
 <p class="mut" id="splnokey" style="display:none">Il faut les clés BOSS de la Wii U (onglet <i>Clés &amp; certificats</i>) : sans elles, la rotation livrée avec Pretendo LAN est servie, et elle se fige au bout de son planning.</p>
 <div id="splform"><div class="row" style="margin-top:10px"><label>Durée des créneaux <select id="s_hours"></select></label></div>
 <div class="row"><span>Premier créneau, facultatif :</span><label>classique <select id="s_r1"></select> <select id="s_r2"></select></label>
 <label>pro <select id="s_rule"></select> <select id="s_g1"></select> <select id="s_g2"></select></label></div>
 <div class="row"><button class="act" onclick="splNew()">Générer et publier</button><span id="splmsg" class="mut"></span></div>
 <p class="mut">Les créneaux suivants sont tirés selon les règles du jeu : 4 stages différents par créneau, aucun stage du créneau précédent, mode pro différent à chaque créneau.
 La rotation couvre 256 créneaux au plus (21 jours en créneaux de 2 h, 10 jours en créneaux d'1 h) et se prolonge chaque nuit à 5 h sans changer les créneaux déjà annoncés.</p></div>
 <pre id="splout" style="display:none"></pre></div>
 <div class="card"><b>Régions servies</b><div class="row" style="margin-top:10px" id="splreg"></div>
 <p class="mut">Chaque région de Splatoon a sa propre tâche SpotPass. Toutes reçoivent les mêmes fichiers. Europe : validée sur consoles. États-Unis et Japon : non essayés sur console, à essayer d'abord avec un compte jetable.</p></div>
</section>
<section id="com">
 <div class="card"><div class="row"><b>Communautés Miiverse</b><span class="bad">expérimental</span>
 <span style="flex:1"></span><button class="act" onclick="loadCom()">Rafraîchir</button></div>
 <p><b>Fonction expérimentale</b> : elle doit encore être testée plus largement avec les jeux. Communautés validées sur console : Mario Kart 8, Splatoon,
 Star Fox Zero, Mario Party 10, Rayman Legends et Resident Evil: Revelations. Les autres jeux de la liste et le Miiverse de la 3DS restent à essayer avec Pretendo LAN.</p>
 <p class="mut">Erreur <b>115-2004</b> en publiant depuis un jeu : le jeu n'a pas de communauté. Créez-la ci-dessous, puis renvoyez le message.</p>
 <p class="mut">Un jeu qui publie sur Miiverse (messages, dessins, place centrale de Splatoon, tournois de Mario Kart 8…) a besoin de la communauté de son titre :
 sans elle, le serveur Miiverse répond 404 au jeu. Une communauté n'apporte pas le jeu en ligne : il faut aussi un serveur de jeu, ce qu'ont Mario Kart 8 et Splatoon.
 Les messages des joueurs ne se modifient pas ici.</p></div>
 <div class="card"><b>Publication Miiverse avec serveur annexe</b>
 <p class="mut">Jeux dont la publication sur Miiverse demande d'abord un autre serveur : leur serveur de jeu (module <code>games/</code>,
 voir <code>GAMES=</code> dans <code>versions.env</code>), voire un service web de l'éditeur. Sans lui, le jeu grise ses fonctions Miiverse ou affiche une erreur.</p>
 <table><thead><tr><th>Jeu</th><th>Serveur requis</th><th>Sur ce serveur</th></tr></thead><tbody id="comsrv"></tbody></table></div>
 <div class="card"><b>Jeux connus</b>
 <table><thead><tr><th>Jeu</th><th>Console</th><th>Title ID</th><th>État</th><th>Communauté</th></tr></thead><tbody id="comp"></tbody></table>
 <p class="mut">Title ID relevés dans les listes publiques de WiiUBrew (Wii U) et de 3dsdb (3DS). Un jeu absent de la liste se crée avec « Autre jeu » ci-dessous.</p></div>
 <div class="card"><b id="comftitle">Nouvelle communauté</b>
 <div class="row" style="margin-top:10px"><label>Jeu <select id="c_preset"></select></label>
 <label>Console <select id="c_plat"><option value="wiiu">Wii U</option><option value="3ds">3DS</option></select></label></div>
 <div class="row"><label>Nom <input id="c_name" maxlength="64" size="40"></label>
 <label style="flex:1">Description <input id="c_desc" maxlength="300" style="width:100%"></label></div>
 <div class="row"><label style="flex:1">Title ID (hexadécimal, séparés par des espaces)
 <input id="c_titles" style="width:100%" placeholder="0005000010176A00 0005000010176900 0005000010162B00"></label></div>
 <div class="row"><button class="act" id="c_save" onclick="comSave()">Créer</button><button class="act" id="c_cancel" onclick="comForm()" style="display:none">Annuler</button>
 <span class="mut" id="commsg"></span></div><p class="mut" id="cnote"></p></div>
 <div class="card"><b>Communautés du serveur</b>
 <table><thead><tr><th>Nº</th><th>Nom</th><th>Description</th><th>Console</th><th>Title ID</th><th>Messages</th><th>Sous-communautés</th><th></th></tr></thead><tbody id="comm"></tbody></table>
 <p class="mut">Seules les communautés sans message ni sous-communauté, hors celles recréées à chaque démarrage (Mario Kart 8, Splatoon et les jeux qui ont leur module de serveur), peuvent être supprimées.</p></div>
 <div class="card"><b>Sous-communautés créées par les jeux</b> <span class="mut">(lecture seule : elles contiennent des données de jeu)</span>
 <table><thead><tr><th>Nº</th><th>Nom</th><th>Communauté parente</th><th>Messages</th><th>Créée le (UTC)</th></tr></thead><tbody id="comsub"></tbody></table></div>
</section>
<section id="maj">
 <div class="card"><div class="row"><b>Mises à jour des jeux Wii U</b><span id="majnet"></span>
 <span style="flex:1"></span><button class="act" onclick="loadMaj()">Rafraîchir</button></div>
 <p>La première console qui demande une mise à jour la fait télécharger chez Nintendo ; ce serveur la garde, puis la sert aux autres, <b>même sans Internet</b>.
 Avant une période hors ligne, téléchargez ici celles des jeux prévus.</p>
 <p class="mut">Aucune clé BOSS n'est nécessaire : elles ne servent qu'à SpotPass. Il faut seulement qu'Internet soit joignable pendant le téléchargement.</p>
 <p id="majplace"></p><p class="bad" id="majplein"></p><p id="majtache"></p><p id="majmsg"></p></div>
 <div class="card"><b>Gardées sur ce serveur</b>
 <table><thead><tr><th>Jeu</th><th>Version</th><th>Taille</th><th>État</th><th>Obligatoire</th><th>Premier téléchargement</th><th>Servie par ce serveur</th><th>Dernière demande</th><th></th></tr></thead><tbody id="majb"></tbody></table>
 <p class="mut"><b>Servie par ce serveur</b> : téléchargements des consoles sans rien demander à Nintendo. <b>État</b> : présence et taille de chaque fichier, et empreinte des tables de contrôle ;
 les contenus sont chiffrés par Nintendo, seule la console les vérifie entièrement. Si une console refuse une mise à jour « complète », choisissez <i>Retélécharger</i> :
 chaque fichier est repris chez Nintendo, et l'ancien n'est effacé qu'une fois le nouveau reçu.</p></div>
 <div class="card"><div class="row"><b>À télécharger à l'avance</b><span class="mut" id="majver"></span></div>
 <table><thead><tr><th></th><th>Jeu</th><th>Région</th><th>Version</th><th>Taille</th><th>Obligatoire</th><th>Title ID</th></tr></thead><tbody id="majd"></tbody></table>
 <div class="row" style="margin-top:10px"><button class="act" id="majgo" onclick="majGo()">Télécharger la sélection</button><span class="mut" id="majsel"></span>
 <span style="flex:1"></span><label>Autre jeu, Title ID <input id="majid" maxlength="16" size="18" placeholder="0005000010176A00"></label><button class="act" id="majgo2" onclick="majGoId()">Télécharger</button></div>
 <p class="mut"><b>Obligatoire</b> : le jeu refuse de démarrer sans sa mise à jour. Nintendo ne publie pas cette information : <i>oui</i> d'office pour Splatoon et Call of Duty: Ghosts, constaté pendant les essais ;
 indiquez-la pour les autres quand vous l'avez vérifié sur une console. Jeux de la liste des communautés qui ont une mise à jour chez Nintendo ; le bon choix de région est celui du jeu, pas de la console.
 Call of Duty: Ghosts a été vendu en Europe en deux éditions, selon les langues : prenez celle de votre disque.</p></div>
</section>
</main>
<script>
const $=s=>document.querySelector(s), esc=s=>String(s??'').replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
let tab='svc', rawLogs='';
async function api(p,opt={}){opt.headers={'X-Requested-With':'pretendo',...(opt.headers||{})};const r=await fetch(p,opt);if(!r.ok)throw new Error(r.status);return r.json();}
document.querySelectorAll('nav button').forEach(b=>b.onclick=()=>{tab=b.dataset.t;
 document.querySelectorAll('nav button').forEach(x=>x.classList.toggle('on',x===b));
 document.querySelectorAll('section').forEach(s=>s.classList.toggle('on',s.id===tab));refresh();});
async function loadSvc(){const d=await api('/api/services');const up=d.filter(r=>r.state==='running').length;
 $('#svcb').innerHTML=d.map(r=>`<tr><td><b>${esc(r.service)}</b></td><td class="${r.state==='running'?'ok':'bad'}">${esc(r.state)}</td>
 <td class="mut">${esc(r.status)}</td><td>${esc(r.cpu)}</td><td>${esc(r.mem)}</td><td class="mut">${r.udp.join(', ')}</td>
 <td><button class="act" onclick="restart('${esc(r.service)}')">Redémarrer</button> <button class="act" onclick="showLogs('${esc(r.service)}')">Logs</button></td></tr>`).join('');
 const sel=$('#lsvc'),cur=sel.value;sel.innerHTML=d.map(r=>`<option${r.service===cur?' selected':''}>${esc(r.service)}</option>`).join('');
 if(!cur&&d.some(r=>r.service==='mario-kart-8'))sel.value='mario-kart-8';
 return {up,total:d.length};}
async function loadKpis(s){let n={rows:[]},a={};try{n=await api('/api/nex');}catch(e){}try{a=await api('/api/accounts');}catch(e){}
 const consoles=new Set(n.rows.map(r=>r.console)).size;
 $('#kpis').innerHTML=[[`${s.up}/${s.total}`,'conteneurs actifs'],[consoles,'consoles connectées (NEX)'],
 [(a.pnids||[]).length,'PNID'],[a.online??'–','joueurs en ligne'],[a.friendships??'–','amitiés'],[a.friend_requests??'–','demandes d\'amis en attente'],
 [a.mk8_gatherings??'–','salons MK8'],[a.mk8_tournaments??'–','tournois MK8']]
 .map(([v,l])=>`<div class="kpi"><b>${esc(v)}</b><span>${l}</span></div>`).join('');}
async function loadCnx(){const n=await api('/api/nex');$('#nexerr').textContent=n.error||(n.rows.length?'':'Aucune console connectée.');
 $('#nexb').innerHTML=n.rows.map(r=>`<tr><td>${esc(r.console)}</td><td><b>${esc(r.service)}</b></td><td class="mut">${r.ports.join(', ')}</td></tr>`).join('');
 const h=await api('/api/http');$('#httperr').textContent=h.error||(h.rows.length?'':'Aucune requête récente.');
 $('#httpb').innerHTML=h.rows.map(r=>`<tr><td class="mut">${esc(r.time)}</td><td>${esc(r.client)}</td><td>${esc(r.method)}</td><td>${esc(r.host)}</td>
 <td class="mut">${esc(r.path)}</td><td class="${String(r.status).startsWith('2')?'ok':'bad'}">${esc(r.status)}</td></tr>`).join('');}
async function loadLogs(){const s=$('#lsvc').value;if(!s)return;const d=await api(`/api/logs?service=${encodeURIComponent(s)}&lines=${$('#lnum').value}`);rawLogs=d.logs;renderLogs();}
function renderLogs(){const f=$('#lfilter').value.toLowerCase(),el=$('#logs'),atEnd=el.scrollTop+el.clientHeight>=el.scrollHeight-30;
 el.textContent=f?rawLogs.split('\n').filter(l=>l.toLowerCase().includes(f)).join('\n'):rawLogs;if(atEnd)el.scrollTop=el.scrollHeight;}
$('#lfilter').oninput=renderLogs;$('#lsvc').onchange=loadLogs;$('#lnum').onchange=loadLogs;
const day=d=>(d||'').toString().replace('T',' ').slice(0,19);
async function loadAcc(){const a=await api('/api/accounts');$('#accerr').textContent=a.error||a.presence_error||'';window._acc=a.pnids||[];
 $('#accb').innerHTML=window._acc.map((p,i)=>`<tr><td>${esc(p.pid)}</td><td><b>${esc(p.username)}</b></td><td>${esc(p.mii)}</td>
 <td>${p.online?'<span class="ok">oui</span>':`<span class="mut" title="dernière connexion ${esc(p.last_online)}">non</span>`}</td>
 <td${p.online?'':' class="mut"'}>${esc(p.online?p.platform:p.consoles.join(', '))}</td><td>${esc(p.game)}</td>
 <td class="mut">${esc(p.email)}</td><td>${p.validated?'<span class="ok">oui</span>':`<span class="bad">non</span> <button class="act" onclick="activate(${Number(p.pid)})">Activer</button>`}</td>
 <td class="mut">${esc(day(p.creation_date))}</td><td><button class="act" onclick="accInfo(${i})">Détails</button> <button class="act" onclick="accInfo(${i},'pwcard')">Mot de passe</button></td></tr>`).join('');
 const open=window._accOpen;if(open!==undefined){const j=window._acc.findIndex(p=>p.pid===open);if(j>=0)accTable(window._acc[j]);}}
function accTable(p){$('#acctitle').textContent=p.username;
 $('#accinfo').innerHTML=[['PID',p.pid],['Nom (PNID)',p.username],['Nom du Mii',p.mii],['E-mail',p.email],
 ['Activé (e-mail validé)',p.validated?'oui'+(p.validated_date?', le '+p.validated_date:''):'non'],
 ['En ligne',p.online?`oui, sur ${p.platform}`+(p.game?` : ${p.game}`:'')+(p.title_id?` (${p.title_id})`:''):'non'],
 ['Dernière connexion (UTC)',p.last_online],['Consoles liées',p.devices+(p.consoles.length?' ('+p.consoles.join(', ')+')':'')],
 ['Date de naissance',p.birthdate],['Genre',p.gender],['Pays',`${p.country_name} (${p.country})`],['Région',p.region_name||p.region],
 ['Fuseau horaire',p.timezone],['Langue',p.language],
 ['Niveau d\'accès',p.access_level],['Accès aux serveurs',p.server_access_level],['Créé le',day(p.creation_date)],['Modifié le',day(p.updated)],
 ['Supprimé',p.deleted?'oui':'non']].map(([k,v])=>`<tr><th>${k}</th><td>${esc(v)}</td></tr>`).join('');}
function accInfo(i,at){const p=window._acc[i];window._accOpen=p.pid;$('#accview').style.display='block';$('#locmsg').textContent='';
 accTable(p);accLevel(p);pwGen();locOptions(p.country,{region:p.region,tz:p.timezone});$('#'+(at||'accview')).scrollIntoView({behavior:'smooth'});}
// mot de passe facile à taper sur une console : trois syllabes et trois chiffres différents
function pwGen(){const n=m=>crypto.getRandomValues(new Uint32Array(1))[0]%m,c='bcdfgjklmnprstvz',v='aeiou',d=[...'23456789'];
 let s='';for(let k=0;k<3;k++)s+=c[n(c.length)]+v[n(v.length)];for(let k=0;k<3;k++)s+=d.splice(n(d.length),1)[0];
 $('#pwnew').value=s;$('#pwmsg').textContent='';}
async function savePw(){const pid=window._accOpen,password=$('#pwnew').value.trim(),name=$('#acctitle').textContent,m=$('#pwmsg');
 if(!confirm(`Remplacer le mot de passe du compte ${name} par « ${password} » ? L'ancien ne fonctionnera plus.`))return;
 m.className='mut';m.textContent='…';let r;try{r=await jpost('/api/accounts/password',{pid,password});}catch(e){r={ok:false,error:e.message};}
 if(window._accOpen!==pid)return;
 m.className=r.ok?'ok':'bad';m.textContent=r.ok?`Mot de passe de ${name} : ${password}. Saisissez-le sur la console.`:'Échec : '+(r.error||'?');}
const fmtOff=s=>{const n=Math.abs(s),h=Math.floor(n/3600),m=Math.floor(n%3600/60);return(s<0?'-':'+')+String(h).padStart(2,'0')+':'+String(m).padStart(2,'0');};
async function locOptions(country,sel){const p=window._acc.find(x=>x.pid===window._accOpen)||{};
 const o=await api(`/api/locations?country=${encodeURIComponent(country)}&language=${encodeURIComponent(p.language||'')}`);
 $('#lcountry').innerHTML=o.countries.map(c=>`<option value="${esc(c.code)}"${c.code===country?' selected':''}>${esc(c.name)}</option>`).join('');
 $('#lregion').innerHTML=o.regions.map(r=>`<option value="${Number(r.id)}"${r.id===sel.region?' selected':''}>${esc(r.name)}</option>`).join('');
 $('#ltz').innerHTML=o.timezones.map(t=>`<option value="${esc(t.area)}"${t.area===sel.tz?' selected':''}>${esc(t.name)} (UTC${fmtOff(t.offset)})</option>`).join('');}
$('#lcountry').onchange=()=>locOptions($('#lcountry').value,{});
async function saveLoc(){const pid=window._accOpen,body={pid,country:$('#lcountry').value,region:Number($('#lregion').value),tz_name:$('#ltz').value};
 if(!confirm(`Changer le pays, la région et le fuseau du compte ${pid} ?`))return;
 try{const r=await api('/api/accounts/location',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});
 $('#locmsg').className=r.ok?'ok':'bad';$('#locmsg').textContent=r.ok?'Enregistré.':'Échec : '+(r.error||'?');}
 catch(e){$('#locmsg').className='bad';$('#locmsg').textContent='Erreur : '+e.message;}loadAcc();}
async function activate(pid){if(!confirm(`Activer le compte ${pid} ? Son e-mail sera validé comme par le lien du mail de confirmation.`))return;
 try{const r=await api('/api/accounts/activate',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({pid})});
 $('#msg').textContent=r.ok?`Compte ${pid} activé.`:`Échec : ${r.error||('HTTP '+r.status+' '+(r.body||''))}`;}catch(e){$('#msg').textContent='Erreur : '+e.message;}loadAcc();}
async function loadMails(){const d=await api('/api/mails');$('#mailerr').textContent=d.error||(d.rows.length?'':'Aucun mail.');
 $('#mailb').innerHTML=d.rows.map(m=>`<tr style="cursor:pointer" onclick="openMail('${esc(m.id)}')"><td class="mut">${esc(m.date)}</td><td>${esc(m.to)}</td>
 <td${m.read?'':' style="font-weight:600"'}>${esc(m.subject)}</td></tr>`).join('');}
async function openMail(id){const m=await api('/api/mail?id='+encodeURIComponent(id));$('#mailview').style.display='block';
 $('#msubj').textContent=m.subject;$('#mtext').textContent=m.text||'(pas de version texte)';$('#mhtml').srcdoc=m.html||'';
 $('#mlinks').innerHTML=m.links.map((l,i)=>`<div class="row"><a href="${esc(l.url)}" target="_blank" rel="noopener noreferrer"><code style="word-break:break-all">${esc(l.url)}</code></a>
 ${l.local?`<button class="act" onclick="openLocal(${i})">Ouvrir via le serveur local</button><span class="mut" id="lr${i}"></span>`:''}</div>`).join('');
 window._links=m.links;$('#mailview').scrollIntoView({behavior:'smooth'});}
async function openLocal(i){const el=$('#lr'+i);el.textContent='…';
 const r=await api('/api/open-local',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({url:window._links[i].url})});
 el.className=r.ok?'ok':'bad';el.textContent=`HTTP ${r.status} : ${r.body.replace(/<[^>]+>/g,' ').replace(/\s+/g,' ').slice(0,200)}`;}
const AGR=['main_title','main_text','sub_title','sub_text','agree_text','non_agree_text'];
// window._agr : textes de toutes les langues, modifiés ici tant qu'on n'a pas enregistré ; _agrIdx : langue affichée
function agrShow(){const a=window._agr[window._agrIdx];AGR.forEach(f=>$('#agr_'+f).value=a[f]);}
function agrKeep(){const a=window._agr[window._agrIdx];if(a)AGR.forEach(f=>a[f]=$('#agr_'+f).value);}
function agrLists(){$('#agrlang').innerHTML=window._agr.map((a,i)=>`<option${i===window._agrIdx?' selected':''}>${esc(a.language_name)}</option>`).join('');
 const used=window._agr.map(a=>a.language_name),free=window._agrLangs.filter(n=>!used.includes(n));
 const full=window._agr.length>=window._agrMax;
 $('#agradd').innerHTML=full?`<option>${window._agrMax} langues au plus</option>`:free.map(n=>`<option>${esc(n)}</option>`).join('');
 $('#agradd').disabled=full||!free.length;$('#agraddb').disabled=full||!free.length;agrShow();}
async function loadAgr(){const d=await api('/api/agreements');window._agr=d.agreements;window._agrLangs=d.languages;window._agrMax=d.max;
 $('#agrstate').textContent=d.custom?'(textes personnalisés)':'(textes d\'origine)';
 window._agrIdx=Math.min(window._agrIdx||0,d.agreements.length-1);agrLists();}
$('#agrlang').onchange=()=>{agrKeep();window._agrIdx=$('#agrlang').selectedIndex;agrShow();};
function addLang(){const name=$('#agradd').value;if(!name||window._agr.length>=window._agrMax)return;agrKeep();
 window._agr.push({...window._agr[window._agrIdx],language_name:name});
 window._agr.sort((a,b)=>window._agrLangs.indexOf(a.language_name)-window._agrLangs.indexOf(b.language_name));
 window._agrIdx=window._agr.findIndex(a=>a.language_name===name);agrLists();
 $('#agrmsg').className='mut';$('#agrmsg').textContent=`${name} ajoutée avec les textes de la langue affichée : modifiez-les puis enregistrez.`;}
function delLang(){if(window._agr.length<2){alert('Il faut garder au moins une langue.');return;}
 const name=window._agr[window._agrIdx].language_name;if(!confirm(`Retirer ${name} ? (appliqué à l'enregistrement)`))return;
 window._agr.splice(window._agrIdx,1);window._agrIdx=0;agrLists();
 $('#agrmsg').className='mut';$('#agrmsg').textContent=`${name} retirée : enregistrez pour l'appliquer.`;}
async function saveAgr(all){agrKeep();const cur=window._agr[window._agrIdx];
 const items=window._agr.map(a=>all?{...a,...Object.fromEntries(AGR.map(f=>[f,cur[f]]))}:a);
 if(!confirm(all?`Copier ces textes dans les ${items.length} langues et enregistrer ?`:`Enregistrer les textes des ${items.length} langues (${items.map(a=>a.language_name).join(', ')}) ?`))return;
 const r=await api('/api/agreements',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({agreements:items})});
 $('#agrmsg').className=r.ok?'ok':'bad';$('#agrmsg').textContent=r.ok?'Enregistré.':'Échec : '+r.error;if(r.ok)loadAgr();}
async function resetAgr(){if(!confirm('Revenir aux textes d\'origine (English, Español, Français) ?'))return;
 const r=await api('/api/agreements/reset',{method:'POST'});$('#agrmsg').className=r.ok?'ok':'bad';$('#agrmsg').textContent=r.ok?'Textes d\'origine rétablis.':'Échec';loadAgr();}
async function delMails(){if(!confirm('Supprimer tous les mails ?'))return;await api('/api/mails/delete',{method:'POST'});$('#mailview').style.display='none';loadMails();}
async function loadCert(){const c=await api('/api/cert');const yn=(b,ok,ko)=>`<span class="${b?'ok':'bad'}">${b?ok:ko}</span>`;
 $('#certb').innerHTML=c.running?[['Sujet',esc(c.subject)],['Expire le',esc(c.not_after)],['Empreinte SHA-256',`<code style="white-space:normal;word-break:break-all">${esc(c.fingerprint)}</code>`],
 ['Inkay de ce serveur',yn(c.inkay_ok,esc(c.inkay_text),esc(c.inkay_text||'état inconnu')+' : voir l\'onglet Inkay')],
 ['Copie de sauvegarde',yn(c.backup_ok,'à jour','absente ou différente')],
 ['SSSL (Wii U sans Inkay)',yn(!!c.sssl,'actif, certificat valable jusqu\'au '+esc(c.sssl),'inactif')]].map(([k,v])=>`<tr><th>${k}</th><td style="white-space:normal">${v}</td></tr>`).join('')
 :'<tr><td class="bad">mitmproxy ne tourne pas</td></tr>';}
function showBoss(s){const st=v=>`<span class="${v==='ok'?'ok':'bad'}">${v==='ok'?'valide':esc(v||'?')}</span>`;
 $('#bossb').innerHTML=[['Wii U – clé AES',s.wiiu_aes],['Wii U – clé HMAC',s.wiiu_hmac],['3DS – clé AES',s.ds_aes]]
 .map(([k,v])=>`<tr><th>${k}</th><td>${st(v)}</td></tr>`).join('');}
async function loadBoss(){showBoss(await api('/api/boss'));}
function bossResult(r){const o=$('#bossout');o.style.display='block';o.textContent=r.output||r.error||'';if(r.status)showBoss(r.status);}
async function bossUpload(){const f=$('#bossfile').files[0];if(!f){alert('Choisissez boss_keys.bin ou aes_keys.txt');return;}
 try{bossResult(await api('/api/boss/upload',{method:'POST',headers:{'X-Filename':f.name},body:await f.arrayBuffer()}));}
 catch(e){bossResult({error:'Refusé : le fichier doit s\'appeler boss_keys.bin ou aes_keys.txt'});}}
async function bossFtp(){if(!confirm('Lancez FTPiiU sur la Wii U. Récupérer SD:/boss_keys.bin ?'))return;
 bossResult({output:'Connexion FTP…'});bossResult(await api('/api/boss/ftp',{method:'POST'}));}
async function certExport(){const r=await api('/api/cert/export',{method:'POST'});$('#msg').textContent=r.ok?'CA copié sur l\'hôte.':'Échec : '+r.output;loadCert();}
const INK=['reseau','message','plugin','domaine','ca'];window._inkSel=new Set();
const inkD=s=>s?new Date(s*1000).toLocaleString('fr-FR',{day:'2-digit',month:'2-digit',year:'numeric',hour:'2-digit',minute:'2-digit'}):'';
function inkFill(r,d){INK.forEach(k=>$('#ink_'+k).value=k==='domaine'?(r[k]||d.domaine):r[k]);$('#ink_afficher').checked=r.afficher;$('#ink_langue').value=r.langue;
 $('#inkca').textContent=r.ca?'Certificat choisi : '+(r.ca===d.reglages.ca?d.ca_choisi:'à vérifier en enregistrant'):'Certificat de ce serveur : '+(d.ca_serveur||'absent');inkPreview();}
function inkRead(){const r={};INK.forEach(k=>r[k]=$('#ink_'+k).value);r.afficher=$('#ink_afficher').checked;r.langue=+$('#ink_langue').value;return r;}
function inkPreview(){$('#inkapercu').textContent=$('#ink_message').value.trim()||'Réseau sélectionné : '+$('#ink_reseau').value.trim();}
function inkForm(c,x){$('#inkform').className=c;$('#inkform').textContent=x;}
function inkEdit(){window._inkDirty=true;inkPreview();inkForm('mut','Changements non enregistrés.');}
function inkLock(on){$('#ink_domaine').disabled=on;$('#ink_ca').style.display=on?'none':'block';$('#inkedit').style.display=on?'':'none';$('#inkreset').style.display=on?'none':'';}
function inkUnlock(){if(confirm('Ces valeurs viennent de ce serveur. Avec un autre domaine ou un autre certificat, les Wii U ne pourront plus utiliser ce serveur ou son application Miiverse. Les modifier quand même ?'))inkLock(false);}
function inkServer(){$('#ink_domaine').value=window._ink.domaine;$('#ink_ca').value='';inkLock(true);inkEdit();}
function inkCancel(){window._inkDirty=false;inkLock(true);inkForm('','');inkFill(window._ink.reglages,window._ink);}
function inkDefaults(){if(!confirm('Remettre tous les réglages d\'origine, y compris le domaine et le certificat de ce serveur ?'))return;inkFill(window._ink.defauts,window._ink);inkLock(true);inkEdit();}
async function loadInk(){const d=await api('/api/inkay');if(d.error){$('#inkmsg').className='bad';$('#inkmsg').textContent=d.error;return;}
 window._ink=d;const t=d.tache,run=!!t&&!t.fin,c=d.compile;
 if(!$('#ink_langue').options.length){$('#ink_langue').innerHTML=d.langues.map(l=>`<option value="${l[0]}">${esc(l[1])}</option>`).join('');
  Object.entries(d.longueurs).forEach(([k,v])=>$('#ink_'+k).maxLength=v[1]);$('#ink_domaine').maxLength=d.domaine_max;}
 if(!window._inkDirty)inkFill(d.reglages,d);
 $('#inketat').className=d.a_refaire?'bad':'ok';$('#inketat').textContent=d.a_refaire?'À compiler : '+d.a_refaire+'.':`${c.version}, compilé le ${c.date}, prêt à envoyer`;
 $('#inkzip').style.display=d.zip&&!d.a_refaire?'':'none';$('#inkgo').textContent=d.a_refaire?'Compiler':'Recompiler';
 $('#inkdom').textContent=d.reglages.domaine?`Ce serveur répond à ${d.domaine} seulement.`:'';
 $('#inkver').textContent=`${d.code}${d.source?' (code '+d.source+')':''}. Elle change avec les mises à jour de Pretendo LAN.`;$('#inkdns').textContent=`${d.serveur} en primaire et en secondaire, sans proxy (automatique si le DHCP de ce serveur est actif).`;
 $('#inktache').className=t&&t.erreur?'bad':run?'':'mut';
 $('#inktache').textContent=!t?'':run?'⏳ '+(t.etape||'Préparation…'):`${t.action==='envoi'?'Envoi':'Compilation'} du ${inkD(t.fin)} : ${t.erreur?'échec. '+t.erreur:t.message}`;
 if(window._inkRun&&!run)$('#inkmsg').textContent='';window._inkRun=run;
 $('#inkgo').disabled=run;const off=run||!!d.a_refaire,why=run?'opération en cours':'Inkay est à compiler';
 ['#inksend','#inksend2'].forEach(s=>{$(s).disabled=off;$(s).title=off?why:'';});
 $('#inkb').innerHTML=d.consoles.length?d.consoles.map(x=>{const e=d.envois[x.ip],ip=esc(x.ip);
  const s=!e?'<span class="mut">jamais par ce serveur</span>':(e.id?`${esc(e.version)} ${e.id===c.id&&!d.a_refaire?'<span class="ok">à jour</span>':'<span class="bad">à renvoyer</span>'}`:'')+(e.erreur?`<div class="bad" style="white-space:normal;max-width:420px">Échec du ${inkD(e.date)} : ${esc(e.erreur)}</div>`:`<br><span class="mut">${inkD(e.date)}</span>`);
  return `<tr><td><input type="checkbox" value="${ip}" onchange="window._inkSel[this.checked?'add':'delete'](this.value)"${window._inkSel.has(x.ip)?' checked':''}></td><td><b>${ip}</b></td>
  <td>${x.type==='inkay'?'<span class="ok">avec Inkay</span>':x.type==='sssl'?'sans Inkay (SSSL)':'<span class="mut">inconnue</span>'}</td><td>${inkD(x.vue)||'<span class="mut">pas récemment</span>'}</td><td>${s}</td>
  <td><button class="act" onclick="inkSend(['${ip}'])"${off?` disabled title="${why}"`:''}>Envoyer</button></td></tr>`;}).join(''):'<tr><td colspan="6" class="mut">Aucune Wii U vue récemment : indiquez son adresse IP ci-dessous.</td></tr>';
 clearTimeout(window._inkTimer);if(run&&tab==='ink')window._inkTimer=setTimeout(()=>loadInk().catch(()=>{}),2000);}
async function inkDo(a,b,m='#inkmsg'){const o=$(m);o.className='mut';o.textContent='…';let r;try{r=await jpost('/api/inkay/'+a,b);}catch(e){r={ok:false,error:'Échec : '+e.message};}
 o.className=r.ok?'ok':'bad';o.textContent=r.ok?r.message:r.error;return r.ok;}
async function inkCompile(){if(window._inkDirty){$('#inkmsg').className='bad';$('#inkmsg').textContent='Des réglages ne sont pas enregistrés : enregistrez-les ou annulez-les.';return;}await inkDo('compiler',{});await loadInk();}
async function inkSave(go){if(!await inkDo('reglages',{reglages:inkRead()},'#inkform'))return;window._inkDirty=false;inkLock(true);if(go)await inkDo('compiler',{});await loadInk();}
async function inkSend(ips){if(!ips.length||!ips[0]){$('#inkmsg').className='bad';$('#inkmsg').textContent='Cochez au moins une console, ou indiquez son adresse IP.';return;}
 if(!confirm(`FTPiiU est-il lancé sur ${ips.join(', ')} ? Inkay y sera remplacé par celui de ce serveur.`))return;if(await inkDo('envoyer',{ips,forcer:$('#inkforce').checked})){$('#inkip').value='';$('#inkforce').checked=false;}await loadInk();}
const DF=['subnet','netmask','gateway','range_start','range_end','lease_hours','reserve'];
const ip2n=s=>{const p=String(s).trim().split('.').map(Number);return p.length===4&&p.every(x=>Number.isInteger(x)&&x>=0&&x<256)?((p[0]<<24)>>>0)+(p[1]<<16)+(p[2]<<8)+p[3]:NaN;};
function dhcpCount(){const n=ip2n($('#d_range_end').value)-ip2n($('#d_range_start').value)+1;
 $('#d_count').textContent=Number.isFinite(n)&&n>0?`${n} adresses`+(n<window._dmin?` (moins de ${window._dmin})`:''):'';}
['d_range_start','d_range_end'].forEach(i=>document.getElementById(i).oninput=dhcpCount);
async function loadDhcp(force){const d=await api('/api/dhcp');const c=d.config;window._dmin=d.min_size;
 if(force||!window._dhcpForm){window._dhcpForm=1;DF.forEach(f=>$('#d_'+f).value=c[f]??'');dhcpCount();}
 $('#d_dns').textContent=`DNS donné aux consoles : ${d.server_ip} (ce serveur), interface ${d.interface||'?'} (${d.cidr||'?'})`;
 $('#dhcpstate').innerHTML=c.enabled?(d.running?'<span class="ok">actif</span>':'<span class="bad">activé, mais le conteneur ne tourne pas</span>'):'<span class="mut">désactivé</span>';
 $('#d_on').disabled=c.enabled;$('#d_off').disabled=!c.enabled;
 if(d.errors.length){$('#dhcpmsg').className='bad';$('#dhcpmsg').textContent=d.errors.join(' ; ');}
 $('#rescount').textContent=`${d.reservations.length} machine(s)`;
 $('#resb').innerHTML=d.reservations.map(r=>`<tr><td><code>${esc(r.mac)}</code></td><td${r.outside?' class="bad" title="hors du sous-réseau"':''}>${esc(r.ip)}</td>
 <td>${esc(r.name)}</td><td>${r.nintendo?'Nintendo':'<span class="mut">autre</span>'}</td><td class="mut">${esc(r.first.replace('T',' ').replace('Z',''))}</td>
 <td class="mut">${esc(r.lease||'–')}</td><td><button class="act" onclick="resEdit('${esc(r.mac)}')">Modifier</button>
 <button class="act warn" onclick="resDel('${esc(r.mac)}')">Supprimer</button></td></tr>`).join('');
 window._res=d.reservations;
 $('#leaseb').innerHTML=d.leases.length?d.leases.map(l=>`<tr><td><code>${esc(l.mac)}</code></td><td>${esc(l.ip)}</td><td>${esc(l.hostname)}</td><td class="mut">${esc(l.expires)}</td></tr>`).join('')
 :'<tr><td class="mut" colspan="4">aucun</td></tr>';}
function dhcpForm(){const c={};DF.forEach(f=>c[f]=$('#d_'+f).value.trim());c.lease_hours=Number(c.lease_hours);return c;}
function dhcpMsg(r){$('#dhcpmsg').className=r.ok?'ok':'bad';$('#dhcpmsg').textContent=r.ok?(r.message||'Enregistré.'):'Échec : '+(r.error||r.output||'?');}
async function dhcpSave(){const r=await api('/api/dhcp/config',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({config:dhcpForm()})});
 dhcpMsg(r);if(r.ok)loadDhcp(true);}
async function dhcpOn(){if(!confirm('Activer le DHCP ? Seulement sur un réseau sans autre DHCP (box coupée ou absente).'))return;
 $('#dhcpmsg').className='mut';$('#dhcpmsg').textContent='Vérification du réseau…';
 let r=await api('/api/dhcp/enable',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({config:dhcpForm(),force:false})});
 if(!r.ok&&r.other_dhcp&&confirm(`Un autre serveur DHCP répond (${r.other_dhcp}). Activer quand même ? Les machines recevront l'adresse de l'un ou de l'autre.`))
  r=await api('/api/dhcp/enable',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({config:dhcpForm(),force:true})});
 dhcpMsg(r);loadDhcp(true);}
async function dhcpOff(){if(!confirm('Désactiver le DHCP ? Les consoles garderont leur adresse jusqu\'à la fin de leur bail, puis n\'en auront plus.'))return;
 const r=await api('/api/dhcp/disable',{method:'POST'});dhcpMsg(r);loadDhcp(true);}
function resEdit(mac){const r=window._res.find(x=>x.mac===mac);$('#r_mac').value=r.mac;$('#r_ip').value=r.ip;$('#r_name').value=r.name;$('#r_ip').focus();}
async function resSave(){const body={mac:$('#r_mac').value.trim(),ip:$('#r_ip').value.trim(),name:$('#r_name').value.trim()};
 const r=await api('/api/dhcp/reservation',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});
 $('#resmsg').className=r.ok?'ok':'bad';$('#resmsg').textContent=r.ok?'Enregistré.':'Échec : '+r.error;if(r.ok){['r_mac','r_ip','r_name'].forEach(i=>$('#'+i).value='');loadDhcp();}}
async function resDel(mac){if(!confirm(`Supprimer la réservation de ${mac} ? À sa prochaine connexion, la machine recevra une adresse libre, réservée à son tour.`))return;
 const r=await api('/api/dhcp/reservation',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({mac,delete:true})});
 $('#resmsg').className=r.ok?'ok':'bad';$('#resmsg').textContent=r.ok?'Supprimée.':'Échec : '+r.error;loadDhcp();}
const REGION_NAMES={EUR:'Europe',USA:'États-Unis',JPN:'Japon'};
const fdate=t=>new Date(t).toLocaleString('fr-FR',{weekday:'short',day:'2-digit',month:'2-digit',year:'numeric',hour:'2-digit',minute:'2-digit'});
async function loadSpl(){const d=await api('/api/splatoon');
 if(d.error){$('#splstate').innerHTML=`<span class="bad">${esc(d.error)}</span>`;return;}
 const S=d.stages,R=d.rules,r=d.rotation,f=d.festival,st=a=>a.map(i=>esc(S[i])).join(', ');
 $('#splstate').innerHTML=d.keys?'<span class="ok">clés BOSS présentes : rotation neuve, prolongée chaque nuit</span>':'<span class="mut">sans clés BOSS : rotation livrée avec Pretendo LAN</span>';
 $('#splinfo').innerHTML=r?[['Rotation',`${r.source==='générée'?'générée sur ce serveur':'livrée avec Pretendo LAN'}, créneaux de ${esc(r.phase_hours||'?')} h, DataId ${esc(r.data_id)}, publiée le ${esc(fdate(r.published_at))}`],
  ['Planning',r.frozen?`<span class="bad">terminé : rotation figée depuis le ${esc(fdate(r.frozen_from))} (dernier créneau de 10 ans)</span>`:`jusqu'au ${esc(fdate(r.frozen_from))}, puis dernier créneau figé`+(d.keys?' (prolongé chaque nuit)':'')],
  ['Splatfest',f?`aucun Splatfest en cours (fichier livré, DataId ${esc(f.data_id)})`+(d.festival_images.served&&d.festival_images.ready?', avec ses images':' — <span class="bad">images absentes : voir ci-dessous</span>'):'<span class="bad">non publié</span>'],
  ['Régions',d.regions.map(x=>esc(REGION_NAMES[x]||x)).join(', ')]].map(([k,v])=>`<tr><th>${k}</th><td style="white-space:normal">${v}</td></tr>`).join('')
  :'<tr><td class="bad">aucune rotation publiée : sudo pretendo rotation apply</td></tr>';
 const im=d.festival_images;
 $('#splimgstate').innerHTML=im.served&&im.ready?'<span class="ok">servies</span>':'<span class="bad">absentes ou incomplètes : annonce, place et salons hors service sur les profils neufs</span>';
 $('#splimg').innerHTML=Object.entries(im.files).map(([n,x])=>`<tr><th>${esc(n)}</th><td style="white-space:normal">${x.regions.length?
  `${esc(x.source||'?')}, le ${esc(fdate(x.imported_at))}`+(x.validated===true?' — version validée sur console':x.validated===false?' — <span class="bad">version différente de celle validée sur console</span>':'')
  +` ; ${x.data_id?'servie, DataId '+esc(x.data_id):'<span class="bad">non servie</span>'}`
  +(d.regions.every(r=>x.regions.includes(r))?'':` ; <span class="bad">manque pour ${d.regions.filter(r=>!x.regions.includes(r)).map(r=>esc(REGION_NAMES[r]||r)).join(', ')}</span>`)
  :'<span class="bad">absente</span>'}</td></tr>`).join('');
 if(!$('#splimgip').value)$('#splimgip').value=im.wiiu_ip||'';
 const pv=Object.values(im.files).flatMap(x=>x.previews||[]);
 $('#splprev').innerHTML=pv.map(n=>`<figure style="margin:0"><img src="/api/splatoon/images/preview/${esc(n)}.png?t=${Date.now()}" style="max-height:140px;border:1px solid #8884" alt="${esc(n)}"><figcaption class="mut" style="font-size:.8em">${esc(n)}</figcaption></figure>`).join('');
 $('#splimgftpb').disabled=!im.keys;$('#splimgftpno').textContent=im.keys?'':'clés BOSS Wii U requises';
 const mk=im.maker;
 $('#splmkstate').innerHTML=mk.ok?'<span class="ok">possible</span>':`<span class="bad">bloquée : manque ${esc(mk.missing.join(', '))}</span>`;
 document.querySelectorAll('#splmkform input,#splmkform button').forEach(e=>e.disabled=!mk.ok);
 const made=Object.values(im.files).map(x=>x.made).find(x=>x);
 if(made&&!window._mkFilled){window._mkFilled=1;$('#mk_title').value=made.title||'';$('#mk_ta').value=made.team_a||'';$('#mk_tb').value=made.team_b||'';
  if(made.color_a)$('#mk_ca').value=made.color_a;if(made.color_b)$('#mk_cb').value=made.color_b;}
 $('#splslots').innerHTML=r?r.slots.map(s=>`<tr${s.current?' style="font-weight:600"':''}><td>${esc(fdate(s.start))}</td><td>${s.hours?esc(s.hours)+' h':'figé'}</td>
  <td>${st(s.regular)}</td><td>${esc(R[s.rule]||s.rule)} : ${st(s.gachi)}</td><td class="ok">${s.current?'en cours':''}</td></tr>`).join(''):'';
 $('#splnokey').style.display=d.keys?'none':'block';$('#splform').style.display=d.keys?'block':'none';
 if(!window._splForm){window._splForm=1;
  $('#s_hours').innerHTML=d.phase_choices.map(h=>`<option value="${h}"${h===d.phase_hours?' selected':''}>${h} h</option>`).join('');
  const so='<option value="-1">au hasard</option>'+S.map((n,i)=>`<option value="${i}">${esc(n)}</option>`).join('');
  ['s_r1','s_r2','s_g1','s_g2'].forEach(i=>$('#'+i).innerHTML=so);
  $('#s_rule').innerHTML='<option value="">mode au hasard</option>'+['cVar','cVlf','cVgl'].map(k=>`<option value="${k}">${esc(R[k])}</option>`).join('');
  $('#s_rule').onchange=splBanned;}
 window._splBanned=d.banned;splBanned();
 $('#splreg').innerHTML=d.all_regions.map(x=>`<label><input type="checkbox" class="sreg" value="${x}"${d.regions.includes(x)?' checked':''}> ${esc(REGION_NAMES[x]||x)}</label>`).join(' ')
  +' <button class="act" onclick="splRegions()">Enregistrer</button>';}
function splBanned(){const b=(window._splBanned||{})[$('#s_rule').value]||[];
 ['s_g1','s_g2'].forEach(i=>{[...$('#'+i).options].forEach(o=>{o.disabled=b.includes(Number(o.value));if(o.disabled&&o.selected)$('#'+i).value='-1';});});}
function splOut(r){const o=$('#splout');o.style.display='block';o.textContent=r.output||r.error||'';
 $('#splmsg').className=r.ok?'ok':'bad';$('#splmsg').textContent=r.ok?'Publiée.':'Échec : '+(r.error||'?');}
async function splNew(){const v=i=>Number($('#'+i).value);
 if(!confirm('Remplacer la rotation en service par une nouvelle, à partir de maintenant ? Les consoles la prennent au prochain lancement de Splatoon.'))return;
 $('#splmsg').className='mut';$('#splmsg').textContent='Génération et chiffrement…';
 const body={hours:v('s_hours'),regular:[v('s_r1'),v('s_r2')],rule:$('#s_rule').value,gachi:[v('s_g1'),v('s_g2')]};
 splOut(await api('/api/splatoon/new',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)}));loadSpl();}
function splImgOut(r,reload=true){const o=$('#splimgout');o.style.display='block';o.textContent=r.output||r.error||'';if(reload)loadSpl();}
async function splImgFetch(){
 if(!confirm('Télécharger les images du Splatfest depuis l\'historique public du serveur SpotPass de Pretendo (GitHub, 2,5 Mo pour les 3 régions) ?'))return;
 splImgOut({output:'Téléchargement et vérification…'},false);
 try{splImgOut(await api('/api/splatoon/images/fetch',{method:'POST',headers:{'Content-Type':'application/json'},body:'{}'}));}catch(e){splImgOut({error:'Échec : '+e.message});}}
async function splImgDefault(){
 if(!confirm('Mettre en service les images livrées avec Pretendo LAN (fabriquées, validées sur console) ? Elles remplacent les images servies.'))return;
 splImgOut({output:'Publication…'},false);
 try{splImgOut(await api('/api/splatoon/images/default',{method:'POST',headers:{'Content-Type':'application/json'},body:'{}'}));}catch(e){splImgOut({error:'Échec : '+e.message});}}
async function splImgUpload(){const fs=[...$('#splimgfile').files];if(!fs.length){alert('Choisissez HapTexture.bfres et/ou PanelTexture.bfres');return;}
 let out=[];splImgOut({output:'Import…'},false);
 for(const f of fs){try{const r=await api('/api/splatoon/images/upload',{method:'POST',headers:{'X-Filename':f.name},body:await f.arrayBuffer()});out.push(r.output||r.error||'');}
  catch(e){out.push(f.name+' : refusé (4 Mo au plus)');}}
 splImgOut({output:out.join('\n')});}
async function splImgFtp(){const ip=$('#splimgip').value.trim();if(!/^\d{1,3}(\.\d{1,3}){3}$/.test(ip)){alert('IP de la Wii U ?');return;}
 if(!confirm(`Lire les images du Splatfest sur la Wii U ${ip} (FTPiiU lancé, accès aux fichiers système autorisé) ?`))return;
 splImgOut({output:`Connexion FTP à ${ip}… (une minute au plus)`},false);
 try{splImgOut(await api('/api/splatoon/images/ftp',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({ip})}));}catch(e){splImgOut({error:'Échec : '+e.message});}}
const b64=f=>new Promise((ok,ko)=>{const r=new FileReader();r.onload=()=>ok(String(r.result).split(',')[1]||'');r.onerror=ko;r.readAsDataURL(f);});
async function splMake(){const body={title:$('#mk_title').value.trim(),team_a:$('#mk_ta').value.trim(),color_a:$('#mk_ca').value,team_b:$('#mk_tb').value.trim(),color_b:$('#mk_cb').value};
 const files={panel:'#mk_panel',shirt_a:'#mk_sa',shirt_b:'#mk_sb'};
 for(const[k,s]of Object.entries(files)){const f=$(s).files[0];if(f){if(f.size>4*1024*1024){alert(f.name+' : 4 Mo au plus');return;}body[k]=await b64(f);}}
 if(!(body.team_a&&body.team_b)&&!(body.panel&&body.shirt_a&&body.shirt_b)){alert('Noms des deux équipes ?');return;}
 if(!confirm('Fabriquer et publier ces images du Splatfest ? Elles remplacent les images servies. Jamais essayées sur console : essayez d\'abord avec un compte jetable (une image refusée peut effacer la sauvegarde de Splatoon).'))return;
 $('#mkmsg').className='mut';$('#mkmsg').textContent='Fabrication et chiffrement… (jusqu\'à une minute)';
 let r;try{r=await api('/api/splatoon/images/make',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});}catch(e){r={error:'Échec : '+e.message};}
 $('#mkmsg').className=r.ok?'ok':'bad';$('#mkmsg').textContent=r.ok?'Publiées.':'Échec : '+(r.error||'?');splImgOut(r);}
async function splRegions(){const regions=[...document.querySelectorAll('.sreg:checked')].map(c=>c.value);
 if(!regions.length){alert('Au moins une région.');return;}
 if(regions.some(x=>x!=='EUR')&&!confirm('Les régions États-Unis et Japon n\'ont pas été essayées sur console. Un fichier refusé par le jeu peut effacer la sauvegarde : essayez d\'abord avec un compte jetable. Continuer ?'))return;
 splOut(await api('/api/splatoon/regions',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({regions})}));loadSpl();}
const majT=n=>n==null?'?':n>=1e9?(n/1e9).toFixed(1).replace('.',',')+' Go':Math.round(n/1e6)+' Mo';
const majD=t=>t?new Date(t*1000).toLocaleString('fr-FR',{dateStyle:'short',timeStyle:'short'}):'–';
const majN=d=>d.nom?`<b>${esc(d.nom)}</b>${d.edition?` <span class="mut">(${esc(d.edition)})</span>`:''}`:'<span class="mut">jeu inconnu</span>';
const majO=d=>`<select onchange="majOb('${esc(d.tid)}',this.value)">${[['oui','oui'],['non','non'],['inconnu','?']].map(([v,l])=>`<option value="${v}"${v===d.obligatoire?' selected':''}>${l}</option>`).join('')}</select>`;
window._majSel=new Set();
async function loadMaj(){const d=await api('/api/maj');if(d.error){$('#majmsg').className='bad';$('#majmsg').textContent=d.error;return;}
 window._maj=d;const t=d.tache,run=t&&!t.fin;
 $('#majnet').innerHTML=d.internet?'<span class="ok">Internet joignable</span>':'<span class="bad">Internet injoignable : téléchargements grisés</span>';
 $('#majplace').textContent=`Place occupée : ${majT(d.titres.reduce((s,x)=>s+x.octets,0))} ; libre sur le disque : ${majT(d.libre)} (${majT(d.min_libre)} toujours gardés).`;
 $('#majplein').textContent=d.disque_plein?'Disque presque plein : plus de nouvelle mise à jour téléchargée. Celles déjà gardées restent servies.':'';
 const act={telechargement:'Téléchargement',retelechargement:'Retéléchargement',effacement:'Effacement'};
 $('#majtache').className=t&&t.erreur?'bad':run?'':'mut';
 const pc=run&&t.total?Math.min(100,Math.floor(t.fait*100/t.total)):0,neuf=run?t.fait-t.deja:0,sec=run?Date.now()/1000-t.debut_titre:0;
 const eta=neuf>5e6&&sec>4?Math.ceil((t.total-t.fait)*sec/neuf/60):0;
 $('#majtache').innerHTML=!t?'':run?`<b>${act[t.action]||esc(t.action)} en cours : ${esc(t.nom||t.tid)}${t.total?`, ${pc} %`:', préparation…'}</b>${t.nombre>1?` <span class="mut">(mise à jour ${t.numero} sur ${t.nombre})</span>`:''}<div class="pg"><i style="width:${pc}%"></i></div>`
  +(t.total?`<span class="mut">${majT(t.fait)} sur ${majT(t.total)}${eta?`, reste environ ${eta} min`:''}. Vous pouvez quitter cette page : le téléchargement continue sur le serveur.</span>`:'')
  :`${act[t.action]||esc(t.action)} du ${majD(t.debut)} : ${t.erreur?'échec. '+esc(t.erreur):esc(t.message)}`;
 if(window._majRun&&!run)$('#majmsg').textContent='';window._majRun=run;
 const off=run?' disabled title="opération en cours"':'',net=off||(d.internet?'':' disabled title="Internet injoignable"');
 // une liste ouverte ou un choix en cours ne doit pas être effacé par le rafraîchissement
 if(!(document.activeElement&&document.activeElement.tagName==='SELECT'&&document.activeElement.closest('#maj'))){
 $('#majb').innerHTML=d.titres.length?d.titres.map(x=>{const nv=x.derniere_version>x.version;
  return `<tr><td>${majN(x)}${x.region?' <span class="mut">'+esc(x.region)+'</span>':''}<br><span class="mut">${esc(x.tid)}</span></td>
  <td>${x.version==null?'?':'v'+x.version}${nv?`<br><span class="bad">v${x.derniere_version} disponible</span>`:''}</td><td>${majT(x.octets)}${x.complete||!x.attendus?'':'<br><span class="mut">sur '+majT(x.attendus)+'</span>'}</td>
  <td style="white-space:normal;min-width:110px" class="${run&&t.tid===x.tid?'':x.complete?'ok':'bad'}">${run&&t.tid===x.tid?`téléchargement, ${pc} %<div class="pg"><i style="width:${pc}%"></i></div>`:x.complete?'complète':'incomplète<br>'+esc(x.probleme)}</td><td>${majO(x)}</td>
  <td>${majD(x.premiere)}<br><span class="mut">${x.par==='serveur'?'à l\'avance, par ce serveur':x.par?'par '+esc(x.par):''}${x.retelechargee?'<br>reprise le '+majD(x.retelechargee):''}</span></td>
  <td>${x.du_serveur} fois</td><td>${majD(x.derniere)}${x.consoles.length?`<br><span class="mut" title="${x.consoles.map(esc).join(', ')}">${x.consoles.length} adresse${x.consoles.length>1?'s':''} de console</span>`:''}</td>
  <td>${x.complete&&!nv||run&&t.tid===x.tid?'':`<button class="act" onclick="majDo('telecharger',['${esc(x.tid)}'])"${net}>${nv?'Mettre à jour':'Compléter'}</button> `}<button class="act" onclick="majRe('${esc(x.tid)}')"${net}>Retélécharger</button> <button class="act warn" onclick="majDel('${esc(x.tid)}')"${off}>Effacer</button></td></tr>`;}).join('')
  :'<tr><td class="mut" colspan="9">Aucune pour l\'instant.</td></tr>';
 $('#majd').innerHTML=d.a_prendre.length?d.a_prendre.map(x=>`<tr><td><input type="checkbox" value="${esc(x.tid)}"${window._majSel.has(x.tid)?' checked':''} onchange="majCoche(this)"></td>
  <td>${majN(x)}</td><td>${esc(REG[x.region]||x.region)}</td><td>v${x.version}</td><td>${majT(x.octets)}</td><td>${majO(x)}</td><td class="mut">${esc(x.tid)}</td></tr>`).join('')
  :`<tr><td class="mut" colspan="7">${d.versions_du?'Toutes sont gardées.':'Liste pas encore reçue de Nintendo (Internet requis une première fois).'}</td></tr>`;}
 for(const k of [...window._majSel])if(!d.a_prendre.some(x=>x.tid===k))window._majSel.delete(k);
 $('#majver').textContent=d.versions_du?`versions relevées chez Nintendo le ${majD(d.versions_du)}`:'';
 for(const b of ['#majgo','#majgo2']){$(b).disabled=run||!d.internet;$(b).title=run?'opération en cours':d.internet?'':'Internet injoignable';}
 majTotal();clearTimeout(window._majTimer);if(run&&tab==='maj')window._majTimer=setTimeout(()=>loadMaj().catch(()=>{}),2000);}
function majTotal(){const s=window._maj.a_prendre.filter(x=>window._majSel.has(x.tid));$('#majsel').textContent=s.length?`${s.length} mise(s) à jour, ${majT(s.reduce((n,x)=>n+(x.octets||0),0))}`:'';}
function majCoche(c){window._majSel[c.checked?'add':'delete'](c.value);majTotal();}
async function majDo(a,titres){const m=$('#majmsg');m.className='mut';m.textContent='…';let r;
 try{r=await jpost('/api/maj/'+a,{titres});}catch(e){r={ok:false,error:'Échec : '+e.message};}
 m.className=r.ok?'ok':'bad';m.textContent=r.ok?r.message:r.error;await loadMaj();return r.ok;}
async function majGo(){const s=[...window._majSel];if(!s.length){$('#majmsg').className='bad';$('#majmsg').textContent='Cochez au moins une mise à jour.';return;}
 if(await majDo('telecharger',s))window._majSel.clear();}
async function majGoId(){if(await majDo('telecharger',[$('#majid').value.trim()]))$('#majid').value='';}
const majNom=tid=>(window._maj.titres.find(x=>x.tid===tid)||{}).nom||tid;
function majRe(tid){if(confirm(`Reprendre tous les fichiers de la mise à jour de ${majNom(tid)} chez Nintendo ? Elle reste servie aux consoles pendant ce temps.`))majDo('retelecharger',[tid]);}
function majDel(tid){const d=window._maj;if(confirm(`Effacer la mise à jour de ${majNom(tid)} ? `+(d.internet?'Elle sera reprise chez Nintendo à la prochaine demande.':'ATTENTION : Internet est injoignable, elle ne pourra pas être reprise pour l\'instant.')))majDo('effacer',[tid]);}
async function majOb(titre,valeur){let r;try{r=await jpost('/api/maj/obligatoire',{titre,valeur});}catch(e){r={ok:false,error:e.message};}
 if(!r.ok){$('#majmsg').className='bad';$('#majmsg').textContent=r.error;}if(document.activeElement)document.activeElement.blur();loadMaj();}
const PLAT={wiiu:'Wii U','3ds':'3DS'},REG={EUR:'Europe',USA:'États-Unis',JPN:'Japon',MONDE:'toutes les régions'};
const tlist=ts=>ts.map(t=>`<span title="${esc(REG[t.region]||'région inconnue')}">${esc(t.hex)}${t.region?' <span class="mut">'+esc(t.region)+'</span>':''}</span>`).join('<br>');
const jpost=(p,b)=>api(p,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(b)});
async function loadCom(){const d=await api('/api/communities');
 if(d.error){$('#comm').innerHTML=`<tr><td class="bad">${esc(d.error)}</td></tr>`;return;}
 window._com=d;
 const sl=s=>s.kind==='nex'?`serveur de jeu ${esc(s.id)}`:`service ${esc(s.label||s.id.slice(0,8)+'…')}`;
 $('#comsrv').innerHTML=d.presets.filter(p=>p.servers.length).map(p=>`<tr><td><b>${esc(p.name)}</b>${p.module?` <span class="mut">(module ${esc(p.module)})</span>`:''}</td>
  <td>${p.servers.map(sl).join('<br>')}</td>
  <td>${p.servers.map(s=>s.installed?`<span class="ok">présent</span>${s.name?' <span class="mut">('+esc(s.name)+')</span>':''}`
   :`<span class="bad">absent</span>`).join('<br>')}</td></tr>`).join('')||'<tr><td class="mut">aucun</td></tr>';
 $('#comp').innerHTML=d.presets.map(p=>`<tr><td><b>${esc(p.name)}</b>${p.note?`<br><span class="mut" style="white-space:normal">${esc(p.note)}</span>`:''}</td>
  <td>${esc(PLAT[p.platform]||p.platform)}</td><td>${tlist(p.titles)}</td>
  <td>${p.validated?'<span class="ok">validé sur console</span>':p.servers.length?'<span class="bad">serveur annexe requis</span>':'<span class="mut">non essayé</span>'}</td>
  <td>${p.created?`<span class="ok">créée (nº ${esc(p.id)})</span>`:p.taken_by?`<span class="bad">Title ID déjà dans ${esc(p.taken_by)}</span>`
  :`<button class="act" onclick="comPick('${esc(p.id)}')">Créer…</button>`}</td></tr>`).join('');
 $('#comm').innerHTML=d.main.map((c,i)=>`<tr><td>${esc(c.id)}</td><td><b>${esc(c.name)}</b></td><td class="mut" style="white-space:normal">${esc(c.description)}</td>
  <td>${esc(c.platform)}</td><td>${tlist(c.titles)}</td><td>${esc(c.posts)}</td><td>${esc(c.subs)}</td>
  <td><button class="act" onclick="comEdit(${i})">Modifier</button>${c.deletable?` <button class="act warn" onclick="comDel('${esc(c.id)}')">Supprimer</button>`:''}</td></tr>`).join('')
  ||'<tr><td class="mut">aucune</td></tr>';
 $('#comsub').innerHTML=d.sub.map(c=>`<tr><td>${esc(c.id)}</td><td>${esc(c.name)}</td><td>${esc(c.parent_name)} <span class="mut">(nº ${esc(c.parent)})</span></td>
  <td>${esc(c.posts)}</td><td class="mut">${esc(day(c.created_at))}</td></tr>`).join('')||'<tr><td class="mut">aucune</td></tr>';
 if(!window._comForm){window._comForm=1;comForm();}}
function comForm(sel){window._comEditing=null;const d=window._com||{presets:[]},free=d.presets.filter(p=>!p.created&&!p.taken_by);
 $('#comftitle').textContent='Nouvelle communauté';$('#c_save').textContent='Créer';$('#c_cancel').style.display='none';$('#c_preset').disabled=false;
 $('#c_preset').innerHTML=free.map(p=>`<option value="${esc(p.id)}">${esc(p.name)} (${esc(PLAT[p.platform]||p.platform)})</option>`).join('')
  +'<option value="">Autre jeu (saisie libre)</option>';
 if(sel!==undefined&&[...$('#c_preset').options].some(o=>o.value===sel))$('#c_preset').value=sel;comPreset();}
function comPreset(){const id=$('#c_preset').value,p=((window._com||{}).presets||[]).find(x=>x.id===id);
 $('#c_plat').disabled=!!p;$('#c_titles').readOnly=!!p;
 if(p){$('#c_plat').value=p.platform;$('#c_name').value=p.name;$('#c_desc').value=p.name;$('#c_titles').value=p.titles.map(t=>t.hex).join(' ');
  $('#cnote').textContent=p.validated?'':'Jeu non essayé avec Pretendo LAN : vérifiez ensuite sur console que le jeu publie bien dans cette communauté.';}
 else{$('#c_name').value='';$('#c_desc').value='';$('#c_titles').value='';
  $('#cnote').textContent='Title ID du jeu en hexadécimal, 16 chiffres (00050000… pour la Wii U, 00040000… pour la 3DS), un par région. La communauté reçoit un numéro libre à partir de 110100.';}
 $('#commsg').textContent='';}
$('#c_preset').onchange=comPreset;
function comPick(id){comForm(id);$('#c_name').scrollIntoView({behavior:'smooth',block:'center'});$('#c_name').focus();}
function comEdit(i){const c=window._com.main[i];window._comEditing=c;
 $('#comftitle').textContent=`Modifier la communauté nº ${c.id}`;$('#c_save').textContent='Enregistrer';$('#c_cancel').style.display='';
 $('#c_preset').innerHTML='<option>—</option>';$('#c_preset').disabled=true;$('#c_plat').disabled=true;$('#c_plat').value=c.platform==='3DS'?'3ds':'wiiu';
 $('#c_titles').readOnly=false;$('#c_name').value=c.name;$('#c_desc').value=c.description;$('#c_titles').value=c.titles.map(t=>t.hex).join(' ');
 $('#cnote').textContent=c.fixed.length?'Les Title ID de la liste des jeux ne peuvent pas être retirés ; on peut en ajouter (autre édition du jeu, autre région).':'';
 $('#commsg').textContent='';$('#c_name').scrollIntoView({behavior:'smooth',block:'center'});}
function comMsg(r,ok){$('#commsg').className=r.ok?'ok':'bad';$('#commsg').textContent=r.ok?ok:'Échec : '+(r.error||'?');}
async function comSave(){const c=window._comEditing,titles=$('#c_titles').value.split(/[\s,;]+/).filter(Boolean),
 body={name:$('#c_name').value,description:$('#c_desc').value};let r;
 try{if(c){if(!confirm(`Enregistrer les changements de la communauté nº ${c.id} ?`))return;
   r=await jpost('/api/communities/edit',{...body,id:c.id,titles,platform:$('#c_plat').value});}
  else{const preset=$('#c_preset').value;
   if(!confirm(`Créer la communauté « ${body.name} » ? Fonction expérimentale : vérifiez ensuite sur console que le jeu y accède.`))return;
   r=await jpost('/api/communities/create',preset?{...body,preset}:{...body,platform:$('#c_plat').value,titles});}}
 catch(e){r={ok:false,error:e.message};}
 if(r.ok){await loadCom();comForm();}comMsg(r,c?'Enregistré.':`Créée (nº ${r.id}).`);}
async function comDel(id){if(!confirm(`Supprimer la communauté nº ${id} ?`))return;let r;
 try{r=await jpost('/api/communities/delete',{id});}catch(e){r={ok:false,error:e.message};}
 if(r.ok){await loadCom();comForm();}comMsg(r,'Supprimée.');}
function accLevel(p){const s=$('#lacc'),v=String(p.access_level??0);
 if(![...s.options].some(o=>o.value===v))s.insertAdjacentHTML('beforeend',`<option value="${esc(v)}">${esc(v)}</option>`);s.value=v;$('#accmsg').textContent='';}
async function saveAccess(){const pid=window._accOpen,level=Number($('#lacc').value);
 if(level!==0&&level!==3){alert('Niveau 0 ou 3 seulement.');return;}
 if(!confirm(level===3?`Passer le compte ${pid} au niveau 3 (développeur) ? Ses messages Miiverse porteront le badge officiel.`:`Repasser le compte ${pid} au niveau 0 (joueur) ?`))return;
 let r;try{r=await jpost('/api/accounts/access',{pid,level});}catch(e){r={ok:false,error:e.message};}
 $('#accmsg').className=r.ok?'ok':'bad';$('#accmsg').textContent=r.ok?'Enregistré. Éteignez puis rallumez la console.':'Échec : '+(r.error||'?');loadAcc();}
function showLogs(s){document.querySelector('nav button[data-t=log]').click();$('#lsvc').value=s;loadLogs();}
async function restart(s){if(!confirm(s==='all'?'Redémarrer tous les services ?':`Redémarrer ${s} ?`))return;
 $('#msg').textContent=`Redémarrage de ${s}…`;try{const r=await api('/api/restart',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({service:s})});
 $('#msg').textContent=r.ok?`${s} redémarré.`:`Échec : ${r.output}`;}catch(e){$('#msg').textContent='Erreur : '+e.message;}refresh();}
async function refresh(){try{if(tab==='svc'){const s=await loadSvc();loadKpis(s);}else if(tab==='cnx')await loadCnx();
 else if(tab==='log'){if(!$('#lsvc').options.length)await loadSvc();if($('#lauto').checked||!rawLogs)await loadLogs();}else if(tab==='acc'){await loadAcc();if(!window._agrLoaded){window._agrLoaded=1;await loadAgr();}}
 else if(tab==='mail')await loadMails();else if(tab==='dhcp')await loadDhcp();else if(tab==='cert'&&!window._certLoaded){window._certLoaded=1;await loadCert();await loadBoss();}
 else if(tab==='spl'&&!window._splLoaded){window._splLoaded=1;await loadSpl();}
 else if(tab==='com'&&!window._comLoaded){window._comLoaded=1;await loadCom();}else if(tab==='maj')await loadMaj();else if(tab==='ink')await loadInk();}
 catch(e){$('#msg').textContent='Erreur : '+e.message;}}
refresh();setInterval(refresh,10000);
</script></body></html>"""


class Handler(BaseHTTPRequestHandler):
    server_version = "pretendo-admin"

    def log_message(self, fmt, *args):
        pass

    def _authed(self):
        hdr = self.headers.get("Authorization", "")
        if hdr.startswith("Basic "):
            try:
                user, _, pw = base64.b64decode(hdr[6:]).decode().partition(":")
                if hmac.compare_digest(user, USER) and hmac.compare_digest(pw, load_password()):
                    return True
            except (ValueError, UnicodeDecodeError):
                pass
        self.send_response(401)
        self.send_header("WWW-Authenticate", 'Basic realm="Pretendo LAN", charset="UTF-8"')
        self.end_headers()
        return False

    def _send(self, body, ctype="application/json; charset=utf-8", code=200):
        data = body.encode() if isinstance(body, str) else json.dumps(body, ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        if not self._authed():
            return
        url = urlparse(self.path)
        q = parse_qs(url.query)
        if url.path == "/":
            return self._send(PAGE, "text/html; charset=utf-8")
        if url.path == "/api/services":
            return self._send(services())
        if url.path == "/api/nex":
            return self._send(nex_connections())
        if url.path == "/api/http":
            return self._send(cached("http", 4, http_requests))
        if url.path == "/api/accounts":
            return self._send(cached("accounts", 10, accounts))
        if url.path == "/api/agreements":
            return self._send(agreements())
        if url.path == "/api/locations":
            country = q.get("country", [""])[0]
            if not re.match(r"^[A-Z]{2}$", country):
                return self._send({"error": "pays invalide"}, code=400)
            return self._send(location_options(country, q.get("language", [""])[0]))
        if url.path == "/api/mails":
            return self._send(mails())
        if url.path == "/api/mail":
            mid = q.get("id", [""])[0]
            if not MAIL_ID.match(mid):
                return self._send({"error": "identifiant invalide"}, code=400)
            try:
                return self._send(mail(mid))
            except Exception as exc:
                return self._send({"error": "Mailpit : %s" % exc}, code=502)
        if url.path == "/api/cert":
            return self._send(cert_info())
        if url.path == "/api/boss":
            return self._send(boss_status())
        if url.path == "/api/dhcp":
            return self._send(dhcp_info())
        if url.path == "/api/splatoon":
            return self._send(splatoon_status())
        if url.path == "/api/maj":
            return self._send(maj_info())
        if url.path == "/api/communities":
            return self._send(communities())
        m = re.match(r"^/api/splatoon/images/preview/([A-Za-z0-9_]+)\.png$", url.path)
        if m:
            path = os.path.join(INSTALL_DIR, "config", "splatoon", "festival", "apercus", m.group(1) + ".png")
            if m.group(1) not in SPL_PREVIEWS or not os.path.exists(path):
                return self._send({"error": "aperçu absent"}, code=404)
            with open(path, "rb") as fh:
                data = fh.read()
            self.send_response(200)
            self.send_header("Content-Type", "image/png")
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(data)
            return
        if url.path in ("/cert/mitmproxy-ca-cert.pem", "/cert/mitmproxy-ca-cert.cer"):
            path = os.path.join(CERT_DIR, os.path.basename(url.path))
            if not os.path.exists(path):
                return self._send({"error": "lancez d'abord : pretendo cert export"}, code=404)
            with open(path) as fh:
                data = fh.read()
            self.send_response(200)
            self.send_header("Content-Type", "application/x-x509-ca-cert")
            self.send_header("Content-Disposition", 'attachment; filename="%s"' % os.path.basename(path))
            self.end_headers()
            self.wfile.write(data.encode())
            return
        if url.path == "/api/inkay":
            return self._send(inkay_info())
        if url.path == "/inkay/inkay-carte-sd.zip":
            if not os.path.isfile(INKAY_ZIP):
                return self._send({"error": "Inkay n'est pas encore compilé : sudo pretendo inkay compiler"}, code=404)
            with open(INKAY_ZIP, "rb") as fh:
                data = fh.read()
            self.send_response(200)
            self.send_header("Content-Type", "application/zip")
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Content-Disposition", 'attachment; filename="inkay-carte-sd.zip"')
            self.end_headers()
            self.wfile.write(data)
            return
        if url.path == "/api/logs":
            svc = q.get("service", [""])[0]
            if svc not in service_names():
                return self._send({"error": "service inconnu"}, code=400)
            lines = max(10, min(int(q.get("lines", ["300"])[0] or 300), 5000))
            return self._send({"logs": logs(svc, lines)})
        self._send({"error": "introuvable"}, code=404)

    def do_POST(self):
        if not self._authed():
            return
        # en-tête impossible à poser depuis un formulaire d'un autre site (anti-CSRF)
        if self.headers.get("X-Requested-With") != "pretendo":
            return self._send({"error": "requête refusée"}, code=403)
        length = int(self.headers.get("Content-Length") or 0)
        path = urlparse(self.path).path
        if path == "/api/boss/upload":  # corps brut : le fichier lui-même
            name = self.headers.get("X-Filename", "")
            if name not in BOSS_FILES or not 0 < length <= 65536:
                return self._send({"error": "fichier attendu : boss_keys.bin ou aes_keys.txt (64 Ko max)"}, code=400)
            return self._send(boss_import(name, self.rfile.read(length)))
        if path == "/api/splatoon/images/upload":  # corps brut : l'image elle-même
            if not 0 < length <= SPL_IMAGE_MAX:
                return self._send({"error": "image du Splatfest attendue (4 Mo max)"}, code=400)
            return self._send(splatoon_image_upload(self.headers.get("X-Filename", ""), self.rfile.read(length)))
        if length > (SPL_MAKE_MAX if path == "/api/splatoon/images/make" else 1024 * 1024):
            return self._send({"error": "requête trop grosse"}, code=413)
        try:
            body = json.loads(self.rfile.read(length) or b"{}")
        except ValueError:
            return self._send({"error": "JSON invalide"}, code=400)
        if path == "/api/boss/ftp":
            code, out, err = run(["/usr/local/bin/pretendo", "boss-keys", "ftp"], timeout=90)
            return self._send({"ok": code == 0, "output": (out + err).strip(), "status": boss_status()})
        if path == "/api/restart":
            svc = body.get("service", "")
            if svc != "all" and svc not in service_names():
                return self._send({"error": "service inconnu"}, code=400)
            return self._send(restart(svc))
        if path == "/api/open-local":
            return self._send(open_local(str(body.get("url", ""))))
        if path == "/api/accounts/activate":
            pid = body.get("pid")
            if type(pid) is not int or not 0 < pid < 2 ** 32:
                return self._send({"error": "PID invalide"}, code=400)
            return self._send(activate(pid))
        if path == "/api/agreements":
            return self._send(save_agreements(body.get("agreements")))
        if path == "/api/agreements/reset":
            return self._send(reset_agreements())
        if path == "/api/accounts/location":
            pid, region = body.get("pid"), body.get("region")
            if type(pid) is not int or not 0 < pid < 2 ** 32 or type(region) is not int:
                return self._send({"error": "PID ou région invalide"}, code=400)
            country, tz_name = str(body.get("country", "")), str(body.get("tz_name", ""))
            if not re.match(r"^[A-Z]{2}$", country):
                return self._send({"error": "pays invalide"}, code=400)
            return self._send(set_location(pid, country, region, tz_name))
        if path == "/api/mails/delete":
            try:
                mailpit("/messages", method="DELETE")
                return self._send({"ok": True})
            except Exception as exc:
                return self._send({"ok": False, "error": str(exc)}, code=502)
        if path == "/api/cert/export":
            code, out, err = run(["/usr/local/bin/pretendo", "cert", "export"], timeout=60)
            return self._send({"ok": code == 0, "output": out + err})
        if path == "/api/dhcp/config":
            return self._send(dhcp_save(body.get("config")))
        if path == "/api/dhcp/enable":
            return self._send(dhcp_enable(body.get("config"), body.get("force") is True))
        if path == "/api/dhcp/disable":
            return self._send(dhcp_disable())
        if path == "/api/dhcp/reservation":
            return self._send(dhcp_reservation(body))
        if path == "/api/splatoon/new":
            return self._send(splatoon_new(body))
        if path == "/api/splatoon/regions":
            return self._send(splatoon_regions(body))
        if path == "/api/splatoon/images/fetch":
            return self._send(splatoon_images(["fetch", "--force"], timeout=300))
        if path == "/api/splatoon/images/ftp":
            ip = str(body.get("ip", "")).strip()
            if not re.match(r"^\d{1,3}(\.\d{1,3}){3}$", ip):
                return self._send({"error": "IP invalide"}, code=400)
            return self._send(splatoon_images(["ftp", ip], timeout=240))
        if path == "/api/splatoon/images/make":
            return self._send(splatoon_image_make(body))
        if path == "/api/splatoon/images/default":
            return self._send(splatoon_images(["default"], timeout=180))
        if path in ("/api/maj/telecharger", "/api/maj/retelecharger", "/api/maj/effacer"):
            return self._send(maj_action({"telecharger": "precharger", "effacer": "vider"}.get(path[9:], path[9:]), body.get("titres")))
        if path == "/api/maj/obligatoire":
            return self._send(maj_obligatoire(body.get("titre"), body.get("valeur")))
        if path == "/api/communities/create":
            return self._send(community_create(body))
        if path == "/api/communities/edit":
            return self._send(community_edit(body))
        if path == "/api/communities/delete":
            return self._send(community_delete(body))
        if path == "/api/accounts/access":
            pid, level = body.get("pid"), body.get("level")
            if type(pid) is not int or not 0 < pid < 2 ** 32 or type(level) is not int or level not in ACCESS_LEVELS:
                return self._send({"error": "PID ou niveau invalide"}, code=400)
            return self._send(set_access_level(pid, level))
        if path == "/api/accounts/password":
            pid, password = body.get("pid"), body.get("password")
            if type(pid) is not int or not 0 < pid < 2 ** 32 or type(password) is not str:
                return self._send({"error": "PID ou mot de passe invalide"}, code=400)
            return self._send(reset_password(pid, password))
        if path in ("/api/inkay/reglages", "/api/inkay/compiler", "/api/inkay/envoyer"):
            return self._send(inkay_action(path[11:], body))
        self._send({"error": "introuvable"}, code=404)


if __name__ == "__main__":
    load_password()
    print("Pretendo admin sur le port %d" % PORT, flush=True)
    ThreadingHTTPServer(("0.0.0.0", PORT), Handler).serve_forever()
