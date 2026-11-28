"""Réglages : dossier du jeu et dossier de travail, enregistrés dans config.json
(à côté de Lancer_Traduction.bat)."""
import json
import os

HERE = os.path.dirname(os.path.abspath(__file__))
TOOL_ROOT = os.path.dirname(HERE)
CONFIG_P = os.path.join(TOOL_ROOT, "config.json")


def charger():
    try:
        return json.load(open(CONFIG_P, encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def sauver(cfg):
    tmp = CONFIG_P + ".tmp"
    json.dump(cfg, open(tmp, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    os.replace(tmp, CONFIG_P)


def est_dossier_ffxi(p):
    return bool(p) and os.path.isfile(os.path.join(p, "VTABLE.DAT")) and os.path.isfile(os.path.join(p, "FTABLE.DAT"))


def detecter_ffxi(p, profondeur=5):
    """Accepte le dossier FINAL FANTASY XI lui-même ou un dossier parent
    (ex. le dossier d'installation Horizon) : cherche VTABLE.DAT + FTABLE.DAT."""
    if not p or not os.path.isdir(p):
        return None
    if est_dossier_ffxi(p):
        return os.path.abspath(p)
    base = os.path.abspath(p).rstrip("\\/")
    for cur, dirs, _ in os.walk(base):
        if cur[len(base):].count(os.sep) >= profondeur:
            dirs[:] = []
            continue
        # ne pas descendre dans les milliers de sous-dossiers ROM
        dirs[:] = [d for d in dirs if not d.upper().startswith("ROM") and d.lower() not in ("sound", "mov")]
        if est_dossier_ffxi(cur):
            return cur
    return None


def jeu():
    return charger().get("jeu") or ""


def sortie():
    """Dossier de travail (zones, traductions perso, overlays). Par défaut : à côté des outils."""
    return charger().get("sortie") or TOOL_ROOT


def etat():
    cfg = charger()
    j, s = cfg.get("jeu", ""), cfg.get("sortie", "") or TOOL_ROOT
    return {"jeu": j, "jeu_ok": est_dossier_ffxi(j), "sortie": s,
            "sortie_ok": os.path.isdir(s), "config": CONFIG_P}


def regler(jeu_p=None, sortie_p=None):
    """Valide et enregistre. Renvoie (etat, erreur)."""
    cfg = charger()
    if jeu_p is not None:
        d = detecter_ffxi(jeu_p.strip().strip('"'))
        if not d:
            return etat(), ("Dossier du jeu introuvable : choisissez le dossier « FINAL FANTASY XI » "
                            "(ou le dossier d'installation qui le contient).")
        cfg["jeu"] = d
    if sortie_p is not None:
        s = sortie_p.strip().strip('"')
        if not s:
            return etat(), "Choisissez un dossier de travail."
        j = cfg.get("jeu")
        if j and (os.path.abspath(s).lower() + os.sep).startswith(os.path.abspath(j).lower() + os.sep):
            return etat(), "Le dossier de travail ne doit pas être dans le dossier du jeu (le jeu n'est jamais modifié)."
        try:
            os.makedirs(s, exist_ok=True)
        except OSError as e:
            return etat(), f"Impossible de créer le dossier de travail : {e}"
        cfg["sortie"] = os.path.abspath(s)
    sauver(cfg)
    return etat(), None
