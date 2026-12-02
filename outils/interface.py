"""Interface de traduction FFXI : petit serveur local + page web.

Lancement : double-clic sur Lancer_Traduction.bat (ou python -I outils\\interface.py).
Écoute uniquement sur 127.0.0.1 (rien n'est accessible depuis le réseau).
L'installation Horizon n'est jamais modifiée.
"""
import difflib
import json
import os
import re
import signal
import subprocess
import unicodedata
import sys
import threading
import time
import webbrowser
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import config  # noqa: E402
from build_overlay import lire_alignement, ligne_se, valider_texte  # noqa: E402
from dat_lookup import load_tables, resolve  # noqa: E402
from ffxi_dialog import decode, read_dialog, read_raw_entries  # noqa: E402
import communs as communs_mod  # noqa: E402
import missions  # noqa: E402
import fusion_perso  # noqa: E402
import menus  # noqa: E402
from traiter_zones import EN_BASE, FR_BASE, is_dialog, signature  # noqa: E402
from traiter_zones import build as build_dat  # noqa: E402
from traiter_zones import empreinte as empreinte_dat  # noqa: E402
from traiter_zones import journal  # noqa: E402

PORT = 8777
WEB = os.path.join(HERE, "web")
LOCK = threading.Lock()


# Chemins relus à chaque appel : ils peuvent changer depuis l'onglet Réglages.
def FFXI():
    return config.jeu()


def ROOT():
    return config.sortie()


def PERSO_DIR():
    return os.path.join(ROOT(), "traductions_perso")


def NOMS_P():
    return os.path.join(ROOT(), "zones_noms.json")


def LOG_P():
    return os.path.join(ROOT(), "zones", "lot.log")


# ---------------------------------------------------------------- zones
_zones = None


def noms_zones():
    """Noms par défaut (outils/zones_noms_defaut.json, source : Windower Resources),
    remplacés par ceux saisis dans l'interface (zones_noms.json du dossier de travail)."""
    noms = {}
    for p in (os.path.join(HERE, "zones_noms_defaut.json"), NOMS_P()):
        try:
            noms.update({k: v for k, v in json.load(open(p, encoding="utf-8")).items() if v})
        except (OSError, ValueError):
            pass
    return noms


def zones_base():
    global _zones
    jeu = FFXI()
    if not config.est_dossier_ffxi(jeu):
        raise KeyError("Dossier du jeu non réglé : ouvrez l'onglet Réglages.")
    if _zones is None or _zones[0] != jeu:
        t = load_tables(jeu)
        z = []
        for n in range(256):
            en = (resolve(jeu, EN_BASE + n, t) or [None])[-1]
            fr = (resolve(jeu, FR_BASE + n, t) or [None])[-1]
            if is_dialog(en) and is_dialog(fr):
                z.append({"zone": n, "en": en, "fr": fr})
        _zones = (jeu, z)
        _cache.clear()
    return _zones[1]


def choisir_dossier(titre, initial):
    """Ouvre le sélecteur de dossier Windows (sur ce PC) et renvoie le chemin choisi."""
    import tkinter
    from tkinter import filedialog
    root = tkinter.Tk()
    root.withdraw()
    root.attributes("-topmost", True)
    try:
        p = filedialog.askdirectory(title=titre, initialdir=initial if initial and os.path.isdir(initial) else None,
                                    mustexist=False, parent=root)
    finally:
        root.destroy()
    return os.path.normpath(p) if p else ""


def zdir(n):
    return os.path.join(ROOT(), "zones", f"{n:03d}")


def perso_path(n):
    return os.path.join(PERSO_DIR(), f"{n:03d}.json")


def lire_perso_zone(n):
    try:
        return json.load(open(perso_path(n), encoding="utf-8"))
    except (OSError, ValueError):
        return {"lignes": {}}


def ecrire_perso_zone(n, data):
    os.makedirs(PERSO_DIR(), exist_ok=True)
    tmp = perso_path(n) + ".tmp"
    json.dump(data, open(tmp, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    os.replace(tmp, perso_path(n))


def zone_info(z):
    n = z["zone"]
    etat_p = os.path.join(zdir(n), "etat.json")
    info = {"zone": n, "nom": noms_zones().get(str(n), ""), "dat": os.path.relpath(z["en"], FFXI()),
            "statut": "a_faire", "francais": None, "total": None, "sans_vf": None, "refus": None,
            "perso": len(lire_perso_zone(n)["lignes"])}
    if os.path.exists(etat_p):
        try:
            e = json.load(open(etat_p, encoding="utf-8"))
            same = e.get("en") == signature(z["en"], FFXI()) and e.get("fr") == signature(z["fr"], FFXI())
            info["statut"] = "fait" if (same and e.get("fini")) else "modifie"
            ov = e.get("overlay", {})
            info["francais"] = ov.get("francais", 0) + ov.get("perso", 0)
            info["total"] = e.get("entrees_en")
            info["sans_vf"] = ov.get("sans_vf", 0)
            info["refus"] = sum(v for k, v in ov.items() if k.startswith("refus_"))
        except (OSError, ValueError):
            pass
    # dates lues sur les fichiers eux-mêmes (valables aussi pour les zones traitées avant ce suivi)
    def date(p):
        return int(os.path.getmtime(p)) if os.path.exists(p) else None
    info["date_jeu"] = date(z["en"])
    info["date_traitement"] = date(os.path.join(zdir(n), "alignement.csv"))
    info["date_dat"] = date(os.path.join(ROOT(), "overlays", "traduction_fr", info["dat"]))
    return info


# ---------------------------------------------------------------- lignes (cache par zone)
_cache = {}


def lignes_zone(n):
    z = next((x for x in zones_base() if x["zone"] == n), None)
    if not z:
        raise KeyError("zone inconnue")
    al_p = os.path.join(zdir(n), "alignement.csv")
    if not os.path.exists(al_p):
        raise KeyError("zone pas encore traitée : lancez le traitement dans l'onglet Zones")
    key = os.path.getmtime(al_p)
    c = _cache.get(n)
    if c and c["key"] == key:
        return c
    en_raw, fr_raw = read_raw_entries(z["en"]), read_raw_entries(z["fr"])
    al = lire_alignement(al_p)
    rows = []
    for i, raw in enumerate(en_raw):
        r = al.get(i)
        b, why, _ = ligne_se(raw, fr_raw, r)
        rows.append({
            "id": i,
            "en": decode(raw),
            "se_brut": decode(fr_raw[int(r["fr_id"])]) if r and r["fr_id"] else "",
            "se": decode(b) if b is not None else "",
            "raison": why or "",
            "confiance": r["confiance"] if r else "sans_vf",
            "technique": est_technique(decode(raw)),
        })
    c = {"key": key, "rows": rows, "en_raw": en_raw, "zone": z}
    _cache[n] = c
    return c


# kana et kanji seulement (0x82-0x9F, 0xE0-0xEA) : ni la ponctuation pleine largeur (0x81),
# ni les icônes d'éléments du jeu (0xEF xx)
_SJIS = re.compile(r"<\$(8[2-9A-F]|9[0-9A-F]|E[0-9A])[0-9A-F]{2}>")


def est_technique(en):
    """Ligne sans texte à traduire : debug, japonais de test, codes seuls, vide."""
    plain = re.sub(r"<[^>]+>", " ", en)
    mots3 = [m for m in re.findall(r"[A-Za-z]+", plain) if len(m) >= 3]
    jp = len(_SJIS.findall(en))
    if not mots3:                              # « no: #0 id: #1 », codes seuls, vide…
        return True
    if jp >= 3 and jp > len(mots3):            # texte japonais (lignes de test/debug)
        return True
    if re.search(r"^\s*(DEBUG\b|TEST!)|addr\.\(", plain):
        return True
    return False


def vue_ligne(row, perso, fin_commun=0):
    com, zone = perso
    p = zone.get(row["en"]) or (com.get(row["en"]) if row["id"] < fin_commun else None)
    if p:
        origine = p.get("origine", "perso")
    elif row["se"]:
        origine = "se"
    else:
        origine = "anglais"
    return dict(row, origine=origine, perso=p["texte"] if p else "", commun=row["id"] < fin_commun)


def filtrer(n, filtre, q, offset, limit, masquer_communs=True):
    c = lignes_zone(n)
    perso = perso_fusion(n)
    cs = fin_bloc_commun(n)
    ql = q.lower().strip()
    out = []
    for row in c["rows"]:
        v = vue_ligne(row, perso, cs)
        if filtre == "commun":
            if not v["commun"]:
                continue
        elif masquer_communs and v["commun"]:
            continue
        if filtre == "anglais" and v["origine"] != "anglais":
            continue
        # « à traduire » : pas de VF officielle, pas encore traduite par vous, et du vrai texte
        if filtre == "sans_vf" and not (v["raison"] == "sans_vf" and v["origine"] == "anglais" and not v["technique"]):
            continue
        # VF officielle refusée par sécurité (structure différente), pas encore reprise à la main
        if filtre == "refus" and not (v["raison"] and v["raison"] != "sans_vf" and v["origine"] == "anglais"
                                      and not v["technique"]):
            continue
        if filtre == "technique" and not v["technique"]:
            continue
        if filtre == "faible" and v["confiance"] != "faible":
            continue
        if filtre in ("se", "se_modifiee", "perso") and v["origine"] != filtre:
            continue
        if ql and ql not in v["en"].lower() and ql not in v["se"].lower() and ql not in v["perso"].lower():
            continue
        out.append(v)
    return {"total": len(out), "lignes": out[offset:offset + limit]}


def contexte(n, i, avant=4, apres=4):
    c = lignes_zone(n)
    perso, cs = perso_fusion(n), fin_bloc_commun(n)
    return [vue_ligne(r, perso, cs) for r in c["rows"][max(0, i - avant):i + apres + 1]]


def ligne(n, i):
    c = lignes_zone(n)
    return vue_ligne(c["rows"][i], perso_fusion(n), fin_bloc_commun(n))


# ---------------------------------------------------------------- recherche approximative
_TAGS = re.compile(r"<[^>]+>|\[[^\]]*/[^\]]*\]")


def _norm(s):
    s = _TAGS.sub(" ", s or "").lower()
    s = unicodedata.normalize("NFD", s)
    s = "".join(ch for ch in s if unicodedata.category(ch) != "Mn")
    return " ".join(re.findall(r"[a-z0-9']+", s))


def recherche_floue(n, q, limite=15):
    """Trouve les lignes les plus proches d'une phrase approximative (anglais ou français),
    ex. recopiée d'une vidéo. Score 0..100."""
    c = lignes_zone(n)
    perso, cs = perso_fusion(n), fin_bloc_commun(n)
    qn = _norm(q)
    qt = set(qn.split())
    if not qt:
        return []
    cands = []
    for row in c["rows"]:
        best = 0.0
        for txt in (row["en"], row["se"] or row["se_brut"], (perso[1].get(row["en"]) or {}).get("texte", "")):
            tn = _norm(txt)
            if not tn:
                continue
            tt = set(tn.split())
            cont = len(qt & tt) / len(qt)
            if cont > best:
                best = cont
                bt = tn
        if best >= 0.3:
            cands.append((best, row["id"], bt))
    cands.sort(reverse=True)
    out = []
    for cont, i, tn in cands[:200]:
        sm = difflib.SequenceMatcher(None, qn, tn, autojunk=False)
        # proximité de la meilleure portion du texte (la phrase cherchée peut n'être qu'un extrait)
        blocs = sum(b.size for b in sm.get_matching_blocks())
        part = blocs / max(1, len(qn))
        out.append((round(100 * (0.5 * cont + 0.5 * min(1.0, part))), i))
    out.sort(reverse=True)
    return [dict(vue_ligne(c["rows"][i], perso, cs), score=s) for s, i in out[:limite]]


# ---------------------------------------------------------------- lignes communes
# Textes EN présents dans plusieurs zones de référence = bloc commun (tablettes mog, Kupo Power,
# messages système...). Traduits une seule fois dans traductions_perso/commun.json.
def communs():
    return communs_mod.textes_communs(FFXI())


def fin_bloc_commun(n):
    """Index de la 1re ligne propre à la zone : seules les lignes AVANT sont « communes »
    (bloc du début de fichier). Plus loin, une ligne identique à d'autres zones reste
    traitée comme une ligne de la zone : aucun risque de toucher un dialogue."""
    c = lignes_zone(n)
    if "fin_commun" not in c:
        cs = communs()
        c["fin_commun"] = next((r["id"] for r in c["rows"] if r["en"] not in cs), len(c["rows"]))
    return c["fin_commun"]


def commun_path():
    return os.path.join(PERSO_DIR(), "commun.json")


def lire_commun():
    try:
        return json.load(open(commun_path(), encoding="utf-8"))
    except (OSError, ValueError):
        return {"lignes": {}}


def perso_fusion(n):
    """(traductions communes, traductions de la zone) ; les communes ne valent que
    pour le bloc du début de fichier (voir vue_ligne)."""
    return lire_commun()["lignes"], lire_perso_zone(n)["lignes"]


# ---------------------------------------------------------------- missions
_textes = {}


def textes_en(n):
    z = next((x for x in zones_base() if x["zone"] == n), None)
    if not z:
        return []
    key = (z["en"], os.path.getmtime(z["en"]))
    if _textes.get(n, (None,))[0] != key:
        _textes[n] = (key, read_dialog(z["en"]))
    return _textes[n][1]


def _cle_nat(s):
    """Tri « naturel » : ZM2 avant ZM10 (les nombres sont comparés comme des nombres)."""
    return [int(t) if t.isdigit() else t.lower() for t in re.split(r"(\d+)", s or "")]


def missions_liste():
    out = []
    noms = noms_zones()
    for m in missions.lire():
        r = missions.resoudre(m, textes_en(int(m["zone"])))
        out.append(dict(m, zone_nom=noms.get(str(m["zone"]), ""), plage=list(r) if r else None,
                        lignes=(r[1] - r[0] + 1) if r else 0))
    out.sort(key=lambda m: (m.get("extension", ""), _cle_nat(m["nom"])))
    return out


def enregistrer(n, i, texte):
    c = lignes_zone(n)
    row = c["rows"][i]
    est_commun = i < fin_bloc_commun(n)
    data = lire_perso_zone(n)
    com = lire_commun()
    if not texte.strip():
        data["lignes"].pop(row["en"], None)
        ecrire_perso_zone(n, data)
        if com["lignes"].pop(row["en"], None) is not None:
            _ecrire_json(commun_path(), com)
        return {"ok": True, "supprime": True}
    b, why = valider_texte(c["en_raw"][i], texte)
    if b is None:
        return {"ok": False, "erreur": why}
    if est_commun:
        # ligne commune : une seule traduction, appliquée à toutes les zones
        data["lignes"].pop(row["en"], None)
        ecrire_perso_zone(n, data)
        data, n_cible = com, None
    else:
        n_cible = n
    data["lignes"][row["en"]] = {
        "texte": texte.replace("\r", ""),
        "origine": "se_modifiee" if row["se"] else "perso",
        "texte_se": row["se"],
        "en_id": i,
        "date": datetime.now().strftime("%Y-%m-%d %H:%M"),
    }
    if n_cible is None:
        _ecrire_json(commun_path(), data)
    else:
        ecrire_perso_zone(n, data)
    return {"ok": True, "commun": est_commun}


def _ecrire_json(p, data):
    os.makedirs(os.path.dirname(p), exist_ok=True)
    json.dump(data, open(p + ".tmp", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    os.replace(p + ".tmp", p)


def generer(n, forcer=True):
    """Écrit le DAT d'une zone. forcer=False : saute la zone si rien n'a changé depuis
    la dernière génération (même empreinte et DAT présent)."""
    z = next(x for x in zones_base() if x["zone"] == n)
    al_p = os.path.join(zdir(n), "alignement.csv")
    dat_out = os.path.join(ROOT(), "overlays", "traduction_fr", os.path.relpath(z["en"], FFXI()))
    etat_p = os.path.join(zdir(n), "etat.json")
    try:
        e = json.load(open(etat_p, encoding="utf-8"))
    except (OSError, ValueError):
        e = None
    emp = empreinte_dat(z["en"], z["fr"], al_p, ROOT())
    if not forcer and e and e.get("empreinte_dat") == emp:
        sans_mission = bool(e.get("overlay", {}).get("aucune_mission"))
        if sans_mission or os.path.exists(dat_out):
            return {"ok": True, "inchange": True,
                    "fichier": None if sans_mission else os.path.relpath(dat_out, ROOT())}
    try:
        st = build_dat(z["en"], z["fr"], al_p, dat_out, os.path.join(zdir(n), "refus.csv"), ROOT())
    except RuntimeError as err:
        return {"ok": False, "erreur": str(err)[-800:]}
    # garder etat.json à jour (onglet Zones, et empreinte pour la prochaine génération)
    if e is not None:
        e["overlay"] = st
        e["empreinte_dat"] = emp
        _ecrire_json(etat_p, e)
    journal(ROOT(), "dat", n, noms_zones().get(str(n), ""),
            "aucune mission (pas de DAT)" if st.get("aucune_mission")
            else f"{st.get('francais', 0) + st.get('perso', 0)} lignes FR, mode {missions.mode()}")
    if st.get("aucune_mission"):
        return {"ok": True, "stats": st, "fichier": None,
                "message": "Mode « missions seulement » : aucune mission dans cette zone, pas de DAT (anglais)."}
    return {"ok": True, "stats": st, "fichier": os.path.relpath(dat_out, ROOT())}


def generer_toutes():
    """DAT de toutes les zones déjà traitées. Les zones dont rien n'a changé (jeu, alignement,
    traductions perso et communes, missions, mode, version de l'outil) sont sautées."""
    res = {"zones": 0, "avec_dat": 0, "reecrits": 0, "inchanges": 0, "erreurs": 0}
    for z in zones_base():
        if os.path.exists(os.path.join(zdir(z["zone"]), "alignement.csv")):
            r = generer(z["zone"], forcer=False)
            res["zones"] += 1
            res["avec_dat"] += bool(r.get("fichier"))
            if not r.get("ok"):
                res["erreurs"] += 1
            elif r.get("inchange"):
                res["inchanges"] += 1
            else:
                res["reecrits"] += 1
    return res


# ---------------------------------------------------------------- lot
_lot = {"proc": None, "debut": None}


def lot_demarrer(zones, max_heures, processus=1):
    with LOCK:
        if _lot["proc"] and _lot["proc"].poll() is None:
            return {"ok": False, "erreur": "un traitement est déjà en cours"}
        os.makedirs(os.path.dirname(LOG_P()), exist_ok=True)
        cmd = [sys.executable, "-I", "-u", os.path.join(HERE, "traiter_zones.py")]
        if zones:
            cmd += ["--zones", zones]
        if max_heures:
            cmd += ["--max-heures", str(max_heures)]
        processus = max(1, min(16, int(processus or 1)))
        if processus > 1:
            cmd += ["--processus", str(processus)]
        log = open(LOG_P(), "w", encoding="utf-8")
        flags = subprocess.CREATE_NEW_PROCESS_GROUP if os.name == "nt" else 0
        _lot["proc"] = subprocess.Popen(cmd, stdout=log, stderr=subprocess.STDOUT, cwd=ROOT(),
                                        creationflags=flags, start_new_session=(os.name != "nt"),
                                        env=dict(os.environ, PYTHONIOENCODING="utf-8"))
        _lot["debut"] = time.time()
        return {"ok": True}


def _tuer_arbre(p):
    """Arrête le traitement ET ses processus de travail (zones en parallèle)."""
    try:
        if os.name == "nt":
            subprocess.run(["taskkill", "/F", "/T", "/PID", str(p.pid)], capture_output=True)
        else:
            os.killpg(p.pid, signal.SIGKILL)
    except Exception:  # noqa: BLE001
        pass
    if p.poll() is None:
        p.kill()


def lot_arreter():
    with LOCK:
        p = _lot["proc"]
        if p and p.poll() is None:
            _tuer_arbre(p)  # sans risque : les zones finies sont gardées, les zones en cours seront refaites
            p.wait()
            with open(LOG_P(), "a", encoding="utf-8") as h:
                h.write("\nArrêté depuis l'interface. Les zones terminées sont gardées.\n")
        return {"ok": True}


def lot_etat():
    p = _lot["proc"]
    actif = bool(p and p.poll() is None)
    try:
        log = open(LOG_P(), encoding="utf-8", errors="replace").read()[-6000:]
    except OSError:
        log = ""
    return {"actif": actif, "log": log}


# ---------------------------------------------------------------- HTTP
class H(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _json(self, obj, code=200):
        b = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(b)))
        self.end_headers()
        self.wfile.write(b)

    def _body(self):
        n = int(self.headers.get("Content-Length") or 0)
        return json.loads(self.rfile.read(n) or b"{}")

    def do_GET(self):
        u = urlparse(self.path)
        q = {k: v[0] for k, v in parse_qs(u.query).items()}
        try:
            if u.path in ("/", "/index.html"):
                b = open(os.path.join(WEB, "index.html"), "rb").read()
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(b)))
                self.end_headers()
                self.wfile.write(b)
            elif u.path == "/api/zones":
                self._json([zone_info(z) for z in zones_base()])
            elif u.path == "/api/lignes":
                self._json(filtrer(int(q["zone"]), q.get("filtre", "tout"), q.get("q", ""),
                                   int(q.get("offset", 0)), int(q.get("limit", 50)),
                                   q.get("communs", "masquer") == "masquer"))
            elif u.path == "/api/ligne":
                self._json(ligne(int(q["zone"]), int(q["id"])))
            elif u.path == "/api/contexte":
                self._json(contexte(int(q["zone"]), int(q["id"]), int(q.get("avant", 4)), int(q.get("apres", 4))))
            elif u.path == "/api/floue":
                self._json(recherche_floue(int(q["zone"]), q.get("q", "")))
            elif u.path == "/api/missions":
                self._json({"missions": missions_liste(), "mode": missions.mode(),
                            "extensions": missions.EXTENSIONS,
                            "sauvegardes": os.path.join(ROOT(), "sauvegardes")})
            elif u.path == "/api/missions/export":
                self._json({"format": "traduction-ffxi-missions", "version": 1,
                            "date": datetime.now().strftime("%Y-%m-%d %H:%M"), "missions": missions.lire()})
            elif u.path == "/api/menus":
                self._json(menus.lister_paires())
            elif u.path == "/api/menus/lignes":
                self._json(menus.lignes(q.get("nom", ""), q.get("filtre", "tous")))
            elif u.path == "/api/fusion/conflits":
                self._json(fusion_perso.lister(PERSO_DIR(), os.path.join(ROOT(), "fusion"),
                                               int(q.get("offset", 0)), int(q.get("limit", 20)), q.get("cible", "")))
            elif u.path == "/api/lot":
                self._json(lot_etat())
            elif u.path == "/api/config":
                self._json(config.etat())
            else:
                self._json({"erreur": "introuvable"}, 404)
        except KeyError as e:
            self._json({"erreur": str(e).strip("'\"")}, 400)
        except ValueError as e:  # erreurs de saisie : message tel quel
            self._json({"erreur": str(e)}, 400)
        except Exception as e:  # noqa: BLE001
            self._json({"erreur": f"{type(e).__name__}: {e}"}, 500)

    def do_POST(self):
        u = urlparse(self.path)
        try:
            d = self._body()
            if u.path == "/api/ligne":
                self._json(enregistrer(int(d["zone"]), int(d["id"]), d.get("texte", "")))
            elif u.path == "/api/menus/paire":
                menus.ajouter_paire(d.get("nom", ""), d.get("en", ""), d.get("fr", ""), d.get("ancien"))
                self._json({"ok": True})
            elif u.path == "/api/menus/paire/supprimer":
                menus.supprimer_paire(d.get("nom", ""))
                self._json({"ok": True})
            elif u.path == "/api/menus/enregistrer":
                menus.enregistrer(d.get("nom", ""), d.get("cle", ""), d.get("titre", ""), d.get("desc", ""))
                self._json({"ok": True})
            elif u.path == "/api/menus/retablir":
                menus.retablir(d.get("nom", ""), d.get("cle", ""))
                self._json({"ok": True})
            elif u.path == "/api/menus/reglage":
                menus.regler_largeur(d.get("largeur", 34))
                self._json({"ok": True})
            elif u.path == "/api/menus/generer":
                self._json(menus.generer())
            elif u.path == "/api/fusion/importer":
                self._json(fusion_perso.importer(PERSO_DIR(), os.path.join(ROOT(), "fusion"),
                                                 os.path.join(ROOT(), "sauvegardes"), d.get("fichiers", [])))
            elif u.path == "/api/fusion/resoudre":
                self._json(fusion_perso.resoudre(PERSO_DIR(), os.path.join(ROOT(), "fusion"),
                                                 os.path.join(ROOT(), "sauvegardes"), d.get("choix", ""),
                                                 d.get("ids"), d.get("cible", "")))
            elif u.path == "/api/generer":
                self._json(generer(int(d["zone"])))
            elif u.path == "/api/lot/demarrer":
                self._json(lot_demarrer(d.get("zones", ""), d.get("max_heures", 0), d.get("processus", 1)))
            elif u.path == "/api/lot/arreter":
                self._json(lot_arreter())
            elif u.path == "/api/config":
                if _lot["proc"] and _lot["proc"].poll() is None:
                    self._json({"erreur": "Arrêtez le traitement en cours avant de changer les dossiers."})
                    return
                st, err = config.regler(d.get("jeu"), d.get("sortie"))
                self._json(dict(st, erreur=err) if err else st)
            elif u.path == "/api/parcourir":
                quoi = d.get("quoi")
                st = config.etat()
                with LOCK:
                    p = choisir_dossier(
                        "Dossier du jeu (FINAL FANTASY XI ou dossier d'installation)" if quoi == "jeu"
                        else "Dossier de travail (traductions et overlay)",
                        st["jeu"] if quoi == "jeu" else st["sortie"])
                if p and quoi == "jeu":
                    p = config.detecter_ffxi(p) or p
                self._json({"chemin": p})
            elif u.path == "/api/missions":
                n = int(d["zone"])
                m = missions.enregistrer(n, int(d["debut"]), int(d["fin"]), d.get("nom", ""),
                                         d.get("extension", "Autre"), textes_en(n), d.get("id"), d.get("note", ""))
                self._json({"ok": True, "mission": m})
            elif u.path == "/api/missions/importer":
                donnees = d.get("missions")
                if not isinstance(donnees, list):
                    self._json({"ok": False, "erreur": "Fichier non reconnu : ce n'est pas un export de missions."})
                    return
                a, dbl, inv = missions.importer(donnees)
                self._json({"ok": True, "ajoutees": a, "deja": dbl, "invalides": inv})
            elif u.path == "/api/missions/supprimer":
                missions.supprimer(d["id"])
                self._json({"ok": True})
            elif u.path == "/api/mode":
                missions.regler_mode(d.get("mode"))
                self._json({"ok": True, "mode": missions.mode()})
            elif u.path == "/api/generer_toutes":
                if _lot["proc"] and _lot["proc"].poll() is None:
                    self._json({"ok": False, "erreur": "Un traitement est en cours : attendez la fin ou arrêtez-le."})
                    return
                self._json(dict(generer_toutes(), ok=True))
            elif u.path == "/api/nom":
                try:
                    noms = json.load(open(NOMS_P(), encoding="utf-8"))
                except (OSError, ValueError):
                    noms = {}
                noms[str(int(d["zone"]))] = d.get("nom", "").strip()
                json.dump(noms, open(NOMS_P(), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
                self._json({"ok": True})
            else:
                self._json({"erreur": "introuvable"}, 404)
        except KeyError as e:
            self._json({"erreur": str(e).strip("'\"")}, 400)
        except ValueError as e:  # erreurs de saisie : message tel quel
            self._json({"erreur": str(e)}, 400)
        except Exception as e:  # noqa: BLE001
            self._json({"erreur": f"{type(e).__name__}: {e}"}, 500)


class Serveur(ThreadingHTTPServer):
    # Sous Windows, la réutilisation d'adresse laisserait deux interfaces écouter le même port.
    allow_reuse_address = False

    def server_bind(self):
        import socket
        if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        super().server_bind()


def est_notre_interface(port):
    """Vrai si ce port est déjà occupé par cette interface (et pas par un autre logiciel)."""
    import urllib.request
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/config", timeout=1.5) as r:
            j = json.load(r)
        return isinstance(j, dict) and "jeu_ok" in j and "sortie_ok" in j
    except Exception:  # noqa: BLE001
        return False


def main():
    port0 = PORT
    if "--port" in sys.argv:
        port0 = int(sys.argv[sys.argv.index("--port") + 1])
    srv = None
    # port occupé par un autre logiciel : on essaie le suivant (jusqu'à 20 ports)
    for port in range(port0, port0 + 20):
        url = f"http://127.0.0.1:{port}/"
        try:
            srv = Serveur(("127.0.0.1", port), H)
            break
        except OSError:
            if est_notre_interface(port):
                print("L'interface est déjà ouverte (une autre fenêtre la fait tourner) : ouverture du navigateur.")
                if "--sans-navigateur" not in sys.argv:
                    webbrowser.open(url)
                return
            print(f"Le port {port} est utilisé par un autre logiciel : essai du suivant.")
    if srv is None:
        print(f"Aucun port libre entre {port0} et {port0 + 19}. Fermez l'autre logiciel ou choisissez un port avec --port.")
        return
    print(f"Interface de traduction : {url}")
    print("Laissez cette fenêtre ouverte. Fermez-la pour arrêter l'interface.")
    if "--sans-navigateur" not in sys.argv:
        threading.Timer(0.8, lambda: webbrowser.open(url)).start()
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        lot_arreter()


if __name__ == "__main__":
    main()
