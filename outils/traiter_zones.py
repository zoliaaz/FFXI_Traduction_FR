"""Traitement par lot de toutes les zones (alignement + overlay), interruptible.

Usage :
  python -I outils\\traiter_zones.py [--zones 250,252,100-120] [--max-heures 2] [--forcer]

- Chaque zone est écrite dans zones\\<n°>\\ (alignement.csv, refus.csv, etat.json)
  et son DAT dans overlays\\traduction_fr\\<chemin ROM du DAT anglais>.
- Les fichiers sont écrits sous un nom temporaire puis renommés : une interruption
  (Ctrl+C, fenêtre fermée, PC éteint) ne laisse jamais de fichier à moitié écrit.
- Au redémarrage, une zone est sautée si son etat.json correspond aux DAT actuels
  (taille + date). Après une mise à jour d'Horizon, les zones modifiées sont refaites.
- --max-heures : s'arrête proprement après la zone en cours quand le temps est écoulé.
"""
import argparse
import csv
import hashlib
import json
import os
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import config  # noqa: E402
import communs  # noqa: E402
import missions  # noqa: E402
from align_dialog import align, confidence  # noqa: E402
from dat_lookup import load_tables, resolve  # noqa: E402
from ffxi_dialog import read_dialog  # noqa: E402

# dossier du jeu et dossier de travail : réglés dans config.json (onglet Réglages)
FFXI = config.jeu()
ROOT = config.sortie()
EN_BASE, FR_BASE = 6420, 56285


def is_dialog(p):
    import struct
    if not p or not os.path.exists(p) or os.path.getsize(p) < 16:
        return False
    with open(p, "rb") as h:
        (hdr,) = struct.unpack("<I", h.read(4))
    return hdr >> 28 == 1 and (hdr & 0x0FFFFFFF) + 4 == os.path.getsize(p)


def signature(p, ffxi=None):
    st = os.stat(p)
    return {"chemin": os.path.relpath(p, ffxi or FFXI), "taille": st.st_size, "date": int(st.st_mtime)}


def parse_zones(s):
    out = []
    for part in s.split(","):
        if "-" in part:
            a, b = part.split("-"); out += range(int(a), int(b) + 1)
        elif part:
            out.append(int(part))
    return out


def write_alignment(en_p, fr_p, out_p):
    en, fr = read_dialog(en_p), read_dialog(fr_p)
    res, FE, _, _ = align(en, fr)
    stats = {"haute": 0, "moyenne": 0, "faible": 0, "sans_vf": 0}
    tmp = out_p + ".tmp"
    with open(tmp, "w", encoding="utf-8", newline="") as h:
        w = csv.writer(h, delimiter=";")
        w.writerow(["en_id", "fr_id", "score", "confiance", "anglais", "francais"])
        for i, s in enumerate(en):
            if i in res:
                j, sc, anc = res[i]
                c = confidence(sc, anc, FE[i])
                w.writerow([i, j, f"{sc:.2f}", c, s, fr[j]])
            else:
                c = "sans_vf"
                w.writerow([i, "", "", c, s, ""])
            stats[c] += 1
    os.replace(tmp, out_p)
    return len(en), len(fr), stats


def journal(root, action, zone, nom, details):
    """Ajoute une ligne à <dossier de travail>/historique.csv (date;action;zone;nom;détails).
    Permet de voir ce qui a été refait, et quand, après une mise à jour du jeu."""
    p = os.path.join(root, "historique.csv")
    nouveau = not os.path.exists(p)
    try:
        with open(p, "a", encoding="utf-8-sig" if nouveau else "utf-8", newline="") as h:
            w = csv.writer(h, delimiter=";")
            if nouveau:
                w.writerow(["date", "action", "zone", "nom", "details"])
            w.writerow([time.strftime("%Y-%m-%d %H:%M:%S"), action, zone, nom, details])
    except OSError:
        pass  # le journal ne doit jamais bloquer le traitement


OUTILS_EMPREINTE = ("build_overlay.py", "traiter_zones.py", "ffxi_dialog.py", "communs.py", "missions.py")


def empreinte(en_p, fr_p, al_p, root=None):
    """Empreinte de tout ce qui sert à fabriquer le DAT d'une zone : si elle n'a pas changé
    depuis la dernière génération, le DAT produit serait identique (on peut le sauter)."""
    root = root or ROOT
    zone = os.path.basename(os.path.dirname(al_p))
    h = hashlib.sha1()

    def fichier(p, contenu=False):
        if not os.path.exists(p):
            h.update(b"absent|")
        elif contenu:
            h.update(open(p, "rb").read() + b"|")
        else:
            st = os.stat(p)
            h.update(f"{st.st_size}:{int(st.st_mtime)}|".encode())

    for p in (en_p, fr_p, al_p):
        fichier(p)
    fichier(os.path.join(root, "traductions_perso", f"{zone}.json"), contenu=True)
    fichier(os.path.join(root, "traductions_perso", "commun.json"), contenu=True)
    mode = missions.mode()
    h.update(mode.encode() + b"|")
    if mode == "missions":
        ms = sorted((m.get("debut_texte", ""), m.get("fin_texte", ""), m.get("debut"), m.get("fin"))
                    for m in missions.lire() if str(int(m["zone"])).zfill(3) == zone)
        h.update(json.dumps(ms, ensure_ascii=False).encode())
    for f in OUTILS_EMPREINTE:  # une nouvelle version de l'outil régénère tout
        fichier(os.path.join(HERE, f))
    return h.hexdigest()


def build(en_p, fr_p, al_p, dat_out, rep_p, root=None):
    """Écrit le DAT d'une zone selon le mode de génération (tout / missions seulement).
    En mode missions, une zone sans mission n'a pas de DAT (le jeu garde l'anglais)."""
    root = root or ROOT
    tmp = dat_out + ".tmp"
    os.makedirs(os.path.dirname(dat_out), exist_ok=True)
    zone = os.path.basename(os.path.dirname(al_p))
    perso = os.path.join(root, "traductions_perso", f"{zone}.json")
    textes = read_dialog(en_p)
    ffxi = config.jeu()
    fin_commun = communs.fin_bloc(textes, communs.textes_communs(ffxi))
    cmd = [sys.executable, "-I", os.path.join(HERE, "build_overlay.py"), en_p, fr_p, al_p,
           tmp, "--min", "faible", "--rapport", rep_p + ".tmp", "--perso", perso,
           "--fin-commun", str(fin_commun)]
    if missions.mode() == "missions":
        plages = missions.plages_zone(int(zone), textes)
        if not plages:
            if os.path.exists(dat_out):
                os.remove(dat_out)
            return {"hors_missions": len(textes), "aucune_mission": 1}
        cmd += ["--seulement", missions.arg_seulement(plages)]
    r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if r.returncode != 0:
        raise RuntimeError(r.stderr)
    os.replace(tmp, dat_out)
    os.replace(rep_p + ".tmp", rep_p)
    stats = {}
    for line in r.stdout.splitlines()[1:]:
        k, _, v = line.strip().rpartition(" ")
        if k:
            stats[k.strip()] = int(v)
    return stats


def deja_a_jour(z, en, fr, forcer):
    """Vrai si la zone a déjà été traitée avec les DAT actuels (elle est alors sautée)."""
    etat_p = os.path.join(ROOT, "zones", f"{z:03d}", "etat.json")
    if forcer or not os.path.exists(etat_p):
        return False
    try:
        old = json.load(open(etat_p, encoding="utf-8"))
    except (OSError, ValueError):
        return False
    return old.get("en") == signature(en) and old.get("fr") == signature(fr) and bool(old.get("fini"))


def traiter_zone(z, en, fr, forcer=False):
    """Traitement complet d'une zone : alignement, DAT, etat.json. Appelé dans le processus
    principal (1 processus) ou dans un processus de travail. Renvoie un résumé."""
    zdir = os.path.join(ROOT, "zones", f"{z:03d}")
    etat_p = os.path.join(zdir, "etat.json")
    sig = {"en": signature(en), "fr": signature(fr)}
    refaite = os.path.exists(etat_p)  # déjà traitée auparavant : refaite car le DAT du jeu a changé
    os.makedirs(zdir, exist_ok=True)
    t = time.time()
    al_p = os.path.join(zdir, "alignement.csv")
    nen, nfr, st_al = write_alignment(en, fr, al_p)
    dat_out = os.path.join(ROOT, "overlays", "traduction_fr", sig["en"]["chemin"])
    st_ov = build(en, fr, al_p, dat_out, os.path.join(zdir, "refus.csv"))
    etat = dict(sig, zone=z, entrees_en=nen, entrees_fr=nfr, alignement=st_al, overlay=st_ov,
                duree_s=round(time.time() - t), fini=True, empreinte_dat=empreinte(en, fr, al_p))
    tmp = etat_p + ".tmp"
    json.dump(etat, open(tmp, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    os.replace(tmp, etat_p)
    return {"zone": z, "chemin": sig["en"]["chemin"], "nen": nen, "francais": st_ov.get("francais", 0),
            "perso": st_ov.get("perso", 0), "duree": time.time() - t, "refaite": refaite}


def _compte_rendu(r, forcer):
    journal(ROOT, "traitement", r["zone"], "",
            f"{r['francais'] + r['perso']} lignes FR / {r['nen']}"
            + (" (forcé)" if forcer else " (refaite : DAT du jeu modifié)" if r["refaite"] else ""))
    print(f"    zone {r['zone']} ok en {r['duree'] / 60:.1f} min : {r['francais']} lignes FR / {r['nen']}", flush=True)


def main():
    # -I ignore PYTHONIOENCODING : on force l'UTF-8 ici (journal de l'interface lisible)
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser()
    ap.add_argument("--zones", default="0-255")
    ap.add_argument("--max-heures", type=float, default=0)
    ap.add_argument("--forcer", action="store_true", help="refaire même les zones déjà faites")
    ap.add_argument("--processus", type=int, default=1,
                    help="nombre de zones traitées en même temps (1 = comme avant ; chaque zone peut "
                         "demander plusieurs centaines de Mo de mémoire)")
    a = ap.parse_args()
    n_proc = max(1, a.processus)

    if not config.est_dossier_ffxi(FFXI):
        print("Dossier du jeu non réglé ou introuvable : ouvrez l'onglet Réglages de l'interface.")
        sys.exit(2)
    print(f"Jeu : {FFXI}\nDossier de travail : {ROOT}")
    tables = load_tables(FFXI)
    todo = []
    for z in parse_zones(a.zones):
        en = (resolve(FFXI, EN_BASE + z, tables) or [None])[-1]
        fr = (resolve(FFXI, FR_BASE + z, tables) or [None])[-1]
        if is_dialog(en) and is_dialog(fr):
            todo.append((z, en, fr))
    a_faire = [t for t in todo if not deja_a_jour(t[0], t[1], t[2], a.forcer)]
    skipped = len(todo) - len(a_faire)
    t0 = time.time()
    done = erreurs = 0
    print(f"{len(todo)} zones avec dialogue EN + FR ({skipped} déjà à jour, {len(a_faire)} à traiter"
          + (f", {n_proc} en parallèle" if n_proc > 1 else "") + "). Ctrl+C pour interrompre (reprise automatique).")

    def temps_ecoule():
        return bool(a.max_heures) and time.time() - t0 > a.max_heures * 3600

    if n_proc == 1:
        durees = []
        for n, (z, en, fr) in enumerate(a_faire, 1):
            if temps_ecoule():
                print("Temps maximum atteint : arrêt propre. Relancez la même commande pour continuer.")
                break
            reste = len(a_faire) - n + 1
            eta = f", reste ~{(sum(durees) / len(durees)) * reste / 60:.0f} min" if durees else ""
            print(f"[{n}/{len(a_faire)}] zone {z} ({signature(en)['chemin']}){eta} ...", flush=True)
            r = traiter_zone(z, en, fr, a.forcer)
            durees.append(r["duree"])
            done += 1
            _compte_rendu(r, a.forcer)
    else:
        from concurrent.futures import FIRST_COMPLETED, ProcessPoolExecutor, wait
        ex = ProcessPoolExecutor(max_workers=n_proc)
        en_cours, suite, arret_annonce = {}, iter(enumerate(a_faire, 1)), False

        def soumettre():
            nonlocal arret_annonce
            while len(en_cours) < n_proc:
                if temps_ecoule():
                    if not arret_annonce:
                        arret_annonce = True
                        print("Temps maximum atteint : arrêt propre après les zones en cours. "
                              "Relancez la même commande pour continuer.", flush=True)
                    return
                try:
                    k, (z, en, fr) = next(suite)
                except StopIteration:
                    return
                en_cours[ex.submit(traiter_zone, z, en, fr, a.forcer)] = (k, z)
                print(f"[{k}/{len(a_faire)}] zone {z} démarrée ...", flush=True)

        try:
            soumettre()
            while en_cours:
                faits, _ = wait(en_cours, return_when=FIRST_COMPLETED)
                for f in faits:
                    k, z = en_cours.pop(f)
                    try:
                        r = f.result()
                    except Exception as e:  # noqa: BLE001 - une zone en erreur n'arrête pas les autres
                        erreurs += 1
                        print(f"    zone {z} : ERREUR {type(e).__name__}: {e}", flush=True)
                        continue
                    done += 1
                    _compte_rendu(r, a.forcer)
                soumettre()
        finally:
            ex.shutdown(wait=False, cancel_futures=True)
    print(f"Terminé : {done} zones traitées, {skipped} déjà faites"
          + (f", {erreurs} en erreur" if erreurs else "") + ".")


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\nInterrompu. Les zones terminées sont gardées ; relancez la même commande pour reprendre.")
