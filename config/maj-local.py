#!/usr/bin/env python3
"""Pretendo LAN : services de mise à jour de Nintendo imités, pour que les jeux Wii U se mettent à jour depuis ce serveur.

Avant de télécharger une mise à jour, la Wii U s'identifie auprès de Nintendo, qui exige le certificat de la console :
ce serveur ne peut pas relayer la demande, il y répond lui-même, avec ou sans Internet.
  ECS  /ecs/services/ECommerceSOAP               GetAccountStatus : compte actif, adresses des serveurs
  IAS  /ias/services/IdentityAuthenticationSOAP  SetIVSData : accusé de réception
  NUS  /nus/services/NetUpdateSOAP               GetSystemTitleHash, GetSystemUpdate, GetSystemCommonETicket
Suite de demandes et réponses validées sur deux Wii U européennes le 28/12/2026 (Splatoon v288).

GetSystemUpdate n'annonce JAMAIS de titre système : une console ne peut pas mettre son système à jour d'ici.
TitleHash : valeur au hasard, gardée dans .etat/titlehash.txt. La console l'accepte (sans elle : erreur 105-5001).

Les fichiers (ccs) sont servis par nginx (config/nginx-maj.conf). Ce service demande en plus le ticket et la liste
de chaque mise à jour gardée : une console qui les réclame plus tard, sans Internet, les trouve aussi.

Il compte aussi les téléchargements des consoles, à partir du journal que nginx écrit dans .demandes.log :
résultat dans .etat/telechargements.json, montré par « pretendo maj » et l'interface web.

Journal : une ligne par demande (pretendo logs maj). Demandes et réponses entières dans .etat/soap.log si le fichier
.etat/journal-complet existe ; elles contiennent les numéros de la console : ne pas les publier.

Réponses d'après nusserver d'ihaveamac (MIT, https://github.com/ihaveamac/nusserver) et le wiki de NintendoClients.
Usage : maj-local.py [PORT] (8080). Dossier des mises à jour : /donnees, état : /donnees/.etat.
"""
import base64
import fcntl
import glob
import http.server
import json
import os
import re
import sys
import threading
import time
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
from xml.sax.saxutils import escape

PORT = int(sys.argv[1]) if len(sys.argv) > 1 else 8080
DONNEES = os.environ.get("MAJ_DONNEES", "/donnees")
ETAT = os.path.join(DONNEES, ".etat")
RELAIS = os.environ.get("MAJ_RELAIS", "http://nginx")
TAILLE_MAX = 1 << 20
CDN = "http://ccs.cdn.wup.shop.nintendo.net/ccs/download"
NUS_CDN = "http://nus.cdn.wup.shop.nintendo.net/ccs/download"
UNCACHED = "https://ccs.wup.shop.nintendo.net/ccs/download"
ADRESSES = (
    ("ContentPrefixURL", CDN),
    ("UncachedContentPrefixURL", UNCACHED),
    ("SystemContentPrefixURL", NUS_CDN),
    ("SystemUncachedContentPrefixURL", UNCACHED),
    ("EcsURL", "https://ecs.wup.shop.nintendo.net/ecs/services/ECommerceSOAP"),
    ("IasURL", "https://ias.wup.shop.nintendo.net/ias/services/IdentityAuthenticationSOAP"),
    ("CasURL", "https://cas.wup.shop.nintendo.net/cas/services/CatalogingSOAP"),
    ("NusURL", "https://nus.wup.shop.nintendo.net/nus/services/NetUpdateSOAP"),
)
SERVICES = {"/nus/": "nus", "/ecs/": "ecs", "/ias/": "ias", "/cas/": "cas"}
MISE_A_JOUR = re.compile(r"0005000E[0-9A-F]{8}")

ENTETE = ('<?xml version="1.0" encoding="utf-8"?>\n'
          '<soapenv:Envelope xmlns:soapenv="http://schemas.xmlsoap.org/soap/envelope/" '
          'xmlns:xsd="http://www.w3.org/2001/XMLSchema" xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">'
          '<soapenv:Body>')
PIED = '</soapenv:Body></soapenv:Envelope>'
VERROU = threading.Lock()


def balise(nom, valeur):
    """<nom>valeur</nom>, valeur protégée (elle peut venir de la console)."""
    return "<%s>%s</%s>" % (nom, escape(str(valeur)), nom)


def titlehash():
    fichier = os.path.join(ETAT, "titlehash.txt")
    with VERROU:
        try:
            with open(fichier, encoding="ascii") as fh:
                valeur = fh.read().strip()
            if re.fullmatch(r"[0-9A-F]{32}", valeur):
                return valeur
        except (OSError, ValueError):
            pass
        valeur = os.urandom(16).hex().upper()
        os.makedirs(ETAT, exist_ok=True)
        with open(fichier, "w", encoding="ascii") as fh:
            fh.write(valeur + "\n")
        return valeur


def titres_gardes():
    return sorted(t for t in map(os.path.basename, glob.glob(os.path.join(DONNEES, "ccs", "download", "*")))
                  if MISE_A_JOUR.fullmatch(t))


def du_relais(tid, nom):
    """Fichier « tmd » ou « cetk » demandé au relais nginx, qui le garde ; None s'il est introuvable."""
    demande = urllib.request.Request("%s/ccs/download/%s/%s" % (RELAIS, tid, nom),
                                     headers={"Host": "ccs.cdn.wup.shop.nintendo.net"})
    try:
        with urllib.request.urlopen(demande, timeout=25) as r:
            return r.read()
    except (urllib.error.URLError, OSError):
        return None


def certificats():
    """Chaîne des tickets (XS 0x300 octets, CA 0x400), la même pour tous : prise dans le ticket d'un titre gardé."""
    for tid in titres_gardes():
        t = du_relais(tid, "cetk")
        if t and len(t) >= 0xA50:
            return [base64.b64encode(t[0x350:0x650]).decode(), base64.b64encode(t[0x650:0xA50]).decode()]
    return []


def completer():
    """Fait garder par le relais le ticket et la liste de chaque mise à jour téléchargée par une console."""
    faits, prochain = set(), {}
    while True:
        try:
            for tid in titres_gardes():
                if tid in faits or time.monotonic() < prochain.get(tid, 0):
                    continue
                if du_relais(tid, "cetk") is not None and du_relais(tid, "tmd") is not None:
                    faits.add(tid)
                    print("%s : ticket et liste gardés" % tid, flush=True)
                else:
                    prochain[tid] = time.monotonic() + 600
        except Exception as e:   # ce fil ne doit jamais s'arrêter
            print("tickets : %r" % e, flush=True)
        time.sleep(30)


class Compteur:
    """Téléchargements des consoles, d'après .demandes.log (une ligne par fichier servi).

    Un téléchargement = les fichiers d'une mise à jour demandés par une console, sans arrêt de plus de 30 minutes. Un
    fichier déjà reçu en entier et redemandé en commence un autre (mise à jour effacée puis reprise). Il est compté
    « de_nintendo » dès qu'un de ses fichiers vient de chez Nintendo, sinon « du_serveur »."""
    PAUSE = 1800
    JOURNAL_MAX = 5 << 20

    def __init__(self, etat=ETAT, donnees=DONNEES):
        self.journal = os.path.join(donnees, ".demandes.log")
        self.fichier = os.path.join(etat, "telechargements.json")
        self.titres_dir = os.path.join(donnees, "ccs", "download")
        self.recus = {}   # (console, titre) -> fichiers reçus en entier pendant le téléchargement en cours
        try:
            with open(self.fichier, encoding="utf-8") as fh:
                self.d = json.load(fh)
            self.d["position"] + 0, self.d["titres"].items()
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            self.d = {"position": 0, "titres": {}}

    def ligne(self, ligne):
        m = re.fullmatch(r"([0-9.]+) ([0-9a-fA-F.:]+) /ccs/download/([0-9A-Fa-f]{16})/([0-9A-Fa-f]{8}(?:\.h3)?) (200|206) (\d+) (.*)", ligne)
        if not m:
            return
        quand, console, tid, nom, code, octets, amont = m.groups()
        quand, tid = float(quand), tid.upper()
        t = self.d["titres"].setdefault(tid, {"premiere": quand, "par": None, "du_serveur": 0, "de_nintendo": 0, "consoles": {}})
        c = t["consoles"].get(console)
        recus = self.recus.setdefault((console, tid), set())
        if c is None or quand - c["derniere"] > self.PAUSE or (nom in recus and code == "200"):
            recus.clear()
            c = t["consoles"][console] = {"nombre": (c or {}).get("nombre", 0) + 1, "derniere": quand, "nintendo": False}
            t["du_serveur"] += 1
        if re.search(r"\d", amont) and not c["nintendo"]:
            c["nintendo"] = True
            t["du_serveur"] -= 1
            t["de_nintendo"] += 1
            if t["par"] is None and t["de_nintendo"] == 1:
                t["par"] = console
        c["derniere"] = max(c["derniere"], quand)
        try:
            if code == "200" and int(octets) >= os.path.getsize(os.path.join(self.titres_dir, tid, nom)):
                recus.add(nom)
        except OSError:
            pass

    def lire(self):
        """Lit les nouvelles lignes complètes ; vrai si quelque chose a changé."""
        try:
            if os.path.getsize(self.journal) < self.d["position"]:
                self.d["position"] = 0   # journal vidé
            with open(self.journal, "rb") as fh:
                fh.seek(self.d["position"])
                nouveau = fh.read(self.JOURNAL_MAX)
        except OSError:
            return False
        fin = nouveau.rfind(b"\n") + 1
        for l in nouveau[:fin].decode("ascii", "replace").splitlines():
            self.ligne(l)
        self.d["position"] += fin
        return fin > 0

    def titres(self):
        """Note les mises à jour apparues (téléchargées à l'avance) ou effacées."""
        presents = {t for t in (os.listdir(self.titres_dir) if os.path.isdir(self.titres_dir) else []) if MISE_A_JOUR.fullmatch(t)}
        change = False
        for tid in presents - set(self.d["titres"]):
            self.d["titres"][tid] = {"premiere": time.time(), "par": "serveur", "du_serveur": 0, "de_nintendo": 0, "consoles": {}}
            change = True
        for tid in set(self.d["titres"]) - presents:
            del self.d["titres"][tid]
            self.recus = {k: v for k, v in self.recus.items() if k[1] != tid}
            change = True
        return change

    def ecrire(self):
        with open(self.fichier + ".tmp", "w", encoding="utf-8") as fh:
            json.dump(self.d, fh)
        os.replace(self.fichier + ".tmp", self.fichier)

    def tourner(self):
        while True:
            try:
                change = self.lire()
                if self.titres() or change:
                    self.ecrire()
                if self.d["position"] > self.JOURNAL_MAX:
                    os.truncate(self.journal, 0)   # nginx écrit à la fin du fichier (O_APPEND)
                    self.d["position"] = 0
                    self.ecrire()
            except Exception as e:   # ce fil ne doit jamais s'arrêter
                print("comptage : %r" % e, flush=True)
            time.sleep(5)


def ranger():
    """Après un arrêt brutal pendant « pretendo maj retelecharger » : remet le fichier mis de côté."""
    try:
        with open(os.path.join(ETAT, "tache.lock"), "a") as fh:
            fcntl.flock(fh, fcntl.LOCK_EX | fcntl.LOCK_NB)   # échoue si la commande tourne
            for p in glob.glob(os.path.join(DONNEES, "ccs", "download", "*", "*.avant")):
                if os.path.exists(p[:-6]):
                    os.remove(p)
                else:
                    os.rename(p, p[:-6])
                    print("%s : ancien fichier remis" % p[:-6], flush=True)
    except OSError:
        pass


class Gestion(http.server.BaseHTTPRequestHandler):
    server_version = "PretendoLAN-maj"
    sys_version = ""
    timeout = 30

    def log_message(self, fmt, *args):
        pass   # une seule ligne par demande SOAP, écrite par do_POST

    def envoyer(self, code, corps=b"", type_="text/xml;charset=utf-8"):
        self.send_response(code)
        self.send_header("Content-Type", type_)
        self.send_header("Content-Length", str(len(corps)))
        self.end_headers()
        self.wfile.write(corps)

    def do_GET(self):
        self.envoyer(404)

    def lire_corps(self):
        if (self.headers.get("Transfer-Encoding") or "").lower() == "chunked":
            data = b""
            while True:
                taille = int(self.rfile.readline(64).split(b";")[0].strip() or b"0", 16)
                if taille < 0 or len(data) + taille > TAILLE_MAX:
                    raise ValueError("demande trop longue")
                if taille == 0:
                    self.rfile.readline(1024)
                    return data
                data += self.rfile.read(taille)
                self.rfile.readline(64)
        taille = int(self.headers.get("Content-Length") or 0)
        if not 0 <= taille <= TAILLE_MAX:
            raise ValueError("demande trop longue")
        return self.rfile.read(taille)

    def do_POST(self):
        console = self.headers.get("X-Real-IP", self.client_address[0])
        service = next((s for p, s in SERVICES.items() if self.path.startswith(p)), None)
        try:
            demande = self.lire_corps()
            if service is None or b"<!DOCTYPE" in demande:
                raise ValueError("adresse ou demande refusée")
            corps = next(e for e in ET.fromstring(demande) if e.tag.rsplit("}", 1)[-1] == "Body")
            element = corps[0]
        except (ET.ParseError, StopIteration, IndexError, ValueError) as e:
            # vu sur une console avec Aroma et Inkay pour GetSystemUpdate : la mise à jour du jeu se fait quand même
            action = re.sub(r"[^\w]", "", (self.headers.get("SOAPAction") or "").rsplit("/", 1)[-1])[:40]
            print("%s %s %s : demande illisible (%s)" % (console, service, action or "?", e), flush=True)
            self.close_connection = True
            self.envoyer(400)
            return
        ns, _, nom = element.tag[1:].partition("}") if element.tag.startswith("{") else ("", "", element.tag)
        action = nom[:-7] if nom.endswith("Request") else nom
        champs = {}
        for e in element:
            champs.setdefault(e.tag.rsplit("}", 1)[-1], []).append((e.text or "").strip())
        reponse, code = self.repondre(service, action, champs)
        premier = lambda cle, defaut: champs.get(cle, [defaut])[0]
        xml = (ENTETE + '<%sResponse xmlns="%s">' % (action, escape(ns or "urn:%s.wsapi.broadon.com" % service, {'"': "&quot;"}))
               + balise("Version", premier("Version", "1.0")) + balise("DeviceId", premier("DeviceId", "0"))
               + balise("MessageId", premier("MessageId", "0")) + balise("TimeStamp", int(time.time() * 1000))
               + balise("ErrorCode", code) + reponse + "</%sResponse>" % action + PIED)
        if not self.path.endswith("?sonde"):   # surveillance du serveur, chaque minute
            print("%s %s %s : ErrorCode %s" % (console, service, action, code), flush=True)
        if os.path.exists(os.path.join(ETAT, "journal-complet")):
            with VERROU, open(os.path.join(ETAT, "soap.log"), "a", encoding="utf-8") as fh:
                fh.write("=== %s %s %s %s\n--- demande\n%s\n--- réponse\n%s\n\n" % (
                    time.strftime("%Y-%m-%dT%H:%M:%S%z"), console, service, action, demande.decode("utf-8", "replace"), xml))
        self.envoyer(200, xml.encode())

    def repondre(self, service, action, champs):
        """(XML à ajouter après ErrorCode, ErrorCode)"""
        if service == "nus" and action == "GetSystemTitleHash":
            return balise("TitleHash", titlehash()), 0
        if service == "nus" and action == "GetSystemUpdate":
            return (balise("ContentPrefixURL", NUS_CDN) + balise("UncachedContentPrefixURL", UNCACHED)
                    + balise("UploadAuditData", 1) + balise("TitleHash", titlehash())), 0
        if service == "nus" and action == "GetSystemCommonETicket":
            r, code = "", 0
            for tid in champs.get("TitleId", []):
                t = du_relais(tid.upper(), "cetk") if MISE_A_JOUR.fullmatch(tid.upper()) else None
                if t is None:
                    code = 1
                else:
                    r += balise("CommonETicket", base64.b64encode(t[:0x350]).decode())
            return r + "".join(balise("Certs", c) for c in certificats()), code
        if service == "ecs" and action == "GetAccountStatus":
            return (balise("ServiceStandbyMode", "false") + balise("AccountStatus", "R")
                    + "".join("<ServiceURLs>" + balise("Name", n) + balise("URI", u) + "</ServiceURLs>" for n, u in ADRESSES)), 0
        # SetIVSData, et toute méthode non rencontrée jusqu'ici : accusé de réception sans erreur
        return "", 0


if __name__ == "__main__":
    ranger()
    threading.Thread(target=completer, daemon=True).start()
    threading.Thread(target=Compteur().tourner, daemon=True).start()
    print("services de mise à jour imités, port", PORT, flush=True)
    http.server.ThreadingHTTPServer(("", PORT), Gestion).serve_forever()
