#!/usr/bin/env python3
"""Suivi des radiosondages de 19 stations d'Europe de l'Ouest : records, presque records, alertes.

Usage : python radiosondages.py [--reconstruire]   (--reconstruire retélécharge tout l'historique NOAA)
"""
import csv
import datetime as dt
import gzip
import io
import json
import math
import os
import re
import statistics
import sys
import time
import zipfile

import requests

import images
from sondage import CHAMPS, FRANCE, OUEST, STATIONS, lire_igra, lire_meteofrance, remplis

NOAA = "https://www.ncei.noaa.gov/pub/data/igra/data/"
MF = "https://meteofrance.s3.sbg.io.cloud.ovh.net/data/OBS/RS/"
DEPOT = os.environ.get("GITHUB_REPOSITORY", "meteopedagogie/Radiosondages")
HISTO, DIRECT, JOURNAL, ETAT = "donnees/historique", "donnees/meteofrance.csv", "donnees/records_battus.csv", "donnees/etat.json"
# mesure : (nom, unité, décimales, seuil de presque record, records par le bas suivis ?)
MESURES = {"iso": ("Isotherme 0 °C", "m", 0, 100, False), "t850": ("Température à 850 hPa", "°C", 1, 1, True),
           "t500": ("Température à 500 hPa", "°C", 1, 1, True), "z500": ("Géopotentiel à 500 hPa", "m", 0, 20, True),
           "ep": ("Épaisseur 1000-500 hPa", "m", 0, 20, True), "eau": ("Eau précipitable", "mm", 1, 2, False),
           "v300": ("Vent à 300 hPa", "km/h", 0, None, False)}
MOIS = "janvier février mars avril mai juin juillet août septembre octobre novembre décembre".split()
# Écart admis avec un sondage voisin dans le temps, puis avec les stations voisines : (juin à septembre, reste de l'année)
TEMPS = {"iso": (500, 1200), "t850": (5, 8), "t500": (4, 7), "z500": (70, 130), "ep": (70, 130), "eau": (17, 15), "v300": (45, 45)}
ESPACE = {"iso": (700, 1500), "t850": (8, 10), "t500": (4.5, 8), "z500": (90, 180), "ep": (100, 200)}
ACCORD = {"iso": 300, "t850": 2.5, "t500": 1.5, "z500": 40, "ep": 50}
ALERTE_JOURS = 6      # pas d'alerte pour un sondage plus ancien


# ---------- outils ----------
def jour(cle):
    return dt.date.fromordinal(cle // 24)


def date_fr(d, annee=True):
    return f"{'1er' if d.day == 1 else d.day} {MOIS[d.month - 1]}" + (f" {d.year}" if annee else "")


def nb(v, k, signe=False, unite=True):
    """Valeur en français ; le vent, enregistré en m/s, est affiché en km/h."""
    if v is None:
        return "–"
    _, u, n, _, _ = MESURES[k]
    v = round(v * 3.6 if k == "v300" else v, n) + 0.0
    t = (f"{v:+,.{n}f}" if signe else f"{v:,.{n}f}").replace(",", "\u202f").replace(".", ",").replace("-", "−")
    return t + (f" {u}" if unite else "")


def nom_fichier(s):
    return s.lower().replace(" ", "-").replace("î", "i")


def telecharger(url, absent_ok=False):
    erreur = None
    for essai in range(3):
        try:
            r = requests.get(url, timeout=180, headers={"User-Agent": f"Radiosondages (github.com/{DEPOT})"})
            if absent_ok and r.status_code in (403, 404):
                return None
            r.raise_for_status()
            return r
        except requests.RequestException as e:
            erreur = e
            time.sleep(8 * (essai + 1))
    raise erreur


# ---------- données ----------
def igra(url, altitude):
    with zipfile.ZipFile(io.BytesIO(telecharger(url).content)) as z:
        with z.open(z.namelist()[0]) as f:
            return lire_igra(io.TextIOWrapper(f, encoding="ascii", errors="replace"), altitude)


def ecrire_series(chemin, S):
    texte = "heure," + ",".join(CHAMPS) + "\n" + "".join(
        f"{k}," + ",".join("" if S[k][c] is None else f"{S[k][c]:g}" for c in CHAMPS) + "\n" for k in sorted(S))
    with open(chemin, "wb") as f:
        f.write(gzip.compress(texte.encode(), mtime=0))


def lire_series(chemin):
    with gzip.open(chemin, "rt") as f:
        noms, vide = next(f).strip().split(",")[1:], dict.fromkeys(CHAMPS)   # z850 manque dans les fichiers les plus anciens
        return {int(l[0]): {**vide, **{c: float(v) if v else None for c, v in zip(noms, l[1:])}} for l in csv.reader(f)}


def charger(etat, reconstruire):
    """Historique figé jusqu'à la fin de l'an passé, plus l'année en cours (NOAA), plus les derniers jours (Météo-France)."""
    os.makedirs(HISTO, exist_ok=True)
    listing = telecharger(NOAA + "data-y2d/").text
    recents = {i: (f, int(a)) for f, i, a in re.findall(r'"((\w{11})-data-beg(\d{4})\.txt\.zip)"', listing)}
    fin = etat.setdefault("historique_jusqu_a", {})
    D, retards = {}, []
    for s, (ident, _, _, alt, debut) in STATIONS.items():
        chemin = f"{HISTO}/{nom_fichier(s)}.csv.gz"
        fichier, annee = recents.get(ident, (None, None))
        if reconstruire or not os.path.exists(chemin) or (annee and annee > fin.get(s, 0) + 1):
            tout = igra(f"{NOAA}data-por/{ident}-data.txt.zip", alt)
            limite = (annee or dt.date.today().year) - 1
            H = {k: m for k, m in tout.items() if debut <= jour(k).year <= limite}
            ecrire_series(chemin, H)
            fin[s] = limite
            print(f"{s} : historique {debut}-{limite}, {len(H)} sondages")
        D[s] = lire_series(chemin)
        try:
            if fichier:
                D[s].update(igra(f"{NOAA}data-y2d/{fichier}", alt))
            else:
                retards.append(s)
        except (requests.RequestException, zipfile.BadZipFile) as e:
            retards.append(s)
            print(f"{s} : année en cours indisponible ({e})")
    meteofrance(D)
    return D, retards


def meteofrance(D):
    """Complète les stations françaises avec les fichiers du jour de Météo-France, gardés dans un petit fichier CSV."""
    connus = {}
    if os.path.exists(DIRECT):
        with open(DIRECT, encoding="utf-8", newline="") as f:
            lignes = csv.DictReader(f)
            for l in lignes if set(CHAMPS) <= set(lignes.fieldnames or ()) else ():   # ancien format : on retélécharge
                connus[l["station"], int(l["heure"])] = {c: float(l[c]) if l[c] else None for c in CHAMPS}
    maintenant = dt.datetime.now(dt.timezone.utc)
    fin = maintenant.date().toordinal() * 24 + maintenant.hour
    for s in FRANCE:
        ident, _, _, alt, _ = STATIONS[s]
        debut = max(max(D[s]), fin - 60 * 24)
        for k in range((debut // 12 + 1) * 12, fin + 1, 12):
            if (s, k) in connus:
                continue
            d = jour(k)
            try:
                r = telecharger(f"{MF}{d:%Y/%m/%d}/{ident[-5:]}.{d:%Y%m%d}{k % 24:02d}.json", absent_ok=True)
                m = lire_meteofrance(r.json(), alt) if r else None
            except (requests.RequestException, ValueError, KeyError, IndexError, TypeError) as e:
                print(f"{s}, {d} {k % 24} h : fichier Météo-France illisible ({e})")
                continue
            if m:
                connus[s, k] = m
            elif r:
                print(f"{s}, {d} {k % 24} h : pas de montée exploitable dans le fichier Météo-France")
    utiles = {}
    for (s, k), m in connus.items():
        if k not in D[s] or remplis(D[s][k]) < remplis(m) - 3:
            D[s][k] = m
        if k > fin - 400 * 24:
            utiles[s, k] = m
    with open(DIRECT, "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["station", "heure", "date"] + CHAMPS)
        for (s, k), m in sorted(utiles.items()):
            w.writerow([s, k, f"{jour(k)} {k % 24:02d}h"] + ["" if m[c] is None else f"{m[c]:g}" for c in CHAMPS])


# ---------- contrôle et classements ----------
def distance(a, b):
    (_, la, lo, _, _), (_, lb, mo, _, _) = STATIONS[a], STATIONS[b]
    return 6371 * math.hypot(math.radians(mo - lo) * math.cos(math.radians((la + lb) / 2)), math.radians(lb - la))


class Controle:
    def __init__(self, D):
        self.D, self.memoire, self.climat = D, {}, {}
        self.voisins = {a: sorted((b for b in STATIONS if b != a and distance(a, b) < 1000), key=lambda b: distance(a, b))[:5] for a in STATIONS}
        for s in D:
            for c in ACCORD:
                par_mois = {}
                for k, m in D[s].items():
                    if m[c] is not None:
                        par_mois.setdefault(jour(k).month, []).append(m[c])
                for mois, v in par_mois.items():
                    milieu = statistics.median(v)
                    self.climat[s, c, mois] = milieu, 1.4826 * statistics.median(abs(x - milieu) for x in v) or 1
        self.ordres = {}

    def bon(self, s, k, c):
        if (s, k, c) not in self.memoire:
            self.memoire[s, k, c] = self._bon(s, k, c)
        return self.memoire[s, k, c]

    def _bon(self, s, k, c):
        m, mois = self.D[s][k], jour(k).month
        v, hiver = m[c], 0 if 6 <= mois <= 9 else 1
        if c == "v300":
            if max(m["v400"] or 0, m["v250"] or 0) < .65 * v:
                return False
        elif m["hyd"] is None or not -20 <= m["hyd"] <= 32:
            return False
        if c == "eau" and v > 60:
            return False
        if c in ACCORD:
            milieu, ecart = self.climat[s, c, mois]
            if abs(v - milieu) / ecart > 6:
                return False
        proches = [self.D[s][k + h][c] for h in (-24, -12, 12, 24) if k + h in self.D[s] and self.D[s][k + h][c] is not None]
        if not proches:
            return False
        if not any(abs(p - v) <= TEMPS[c][hiver] for p in proches):   # pointe brève : une voisine la confirme-t-elle ?
            if c not in ACCORD or not any(
                    k in self.D[b] and self.D[b][k][c] is not None and self.D[b][k]["hyd"] is not None
                    and -20 <= self.D[b][k]["hyd"] <= 32 and abs(self.D[b][k][c] - v) <= ACCORD[c] for b in self.voisins[s]):
                return False
        if c in ESPACE:
            autour = [self.D[b][k + h][c] for b in self.voisins[s] for h in (-12, 0, 12) if k + h in self.D[b] and self.D[b][k + h][c] is not None]
            if len(autour) >= 2 and not any(abs(a - v) <= ESPACE[c][hiver] or (a - v) * (v - milieu) > 0 for a in autour):
                return False
        return True

    def ordre(self, s, c, mois, sens):
        """Sondages classés du plus extrême au moins extrême ; mois=0 pour toute l'année."""
        q = s, c, mois, sens
        if q not in self.ordres:
            self.ordres[q] = sorted((k for k, m in self.D[s].items() if m[c] is not None and (not mois or jour(k).month == mois)),
                                    key=lambda k: (-sens * self.D[s][k][c], -k))
        return self.ordres[q]

    def record(self, s, c, mois, sens=1, avant=None, douteux=False):
        """Heure du record parmi les sondages contrôlés, avant une heure donnée."""
        trouve = None
        for k in self.ordre(s, c, mois, sens):
            if trouve is not None and self.D[s][k][c] != self.D[s][trouve][c]:
                break
            if (avant is None or k < avant) and (douteux or not a_confirmer(s, k)) and self.bon(s, k, c):
                trouve = k
                if avant is None:      # tableaux : date la plus récente ; alertes : la première fois que la valeur a été atteinte
                    break
        return trouve


def a_confirmer(s, k):
    """Sondages français de 1968-1969 : souvent plus hauts que chez les voisins, écartés des comparaisons."""
    return s in FRANCE and jour(k).year in (1968, 1969)


def evenements(C, s, k):
    """Records et presque records d'un sondage : une ligne par mesure, au niveau le plus fort."""
    m, mois, lignes = C.D[s][k], jour(k).month, []
    for c, (_, _, dec, seuil, bas) in MESURES.items():
        if m[c] is None or (c == "v300" and s not in OUEST):
            continue
        for sens in (1, -1) if bas else (1,):
            trouve = None
            for portee, mo in (("absolu", 0), ("mensuel", mois)):
                r = C.record(s, c, mo, sens, avant=k)
                if r is None:
                    continue
                ecart = round(sens * (m[c] - C.D[s][r][c]), 1)
                if ecart > 0 or ecart == 0 and k - r > 120:   # une égalité dans le même épisode n'est pas signalée
                    trouve = "battu" if ecart > 0 else "égalé", portee, r
                elif sens == 1 and seuil and 0 < -ecart <= seuil and k - r > 120 and not (trouve and trouve[0] == "presque"):
                    trouve = "presque", portee, r
                else:
                    continue
                if trouve[0] != "presque":
                    break
            if trouve and C.bon(s, k, c):
                statut, portee, r = trouve
                lignes.append({"date": str(jour(k)), "heure": str(k % 24), "station": s, "mesure": c, "sens": "haut" if sens == 1 else "bas",
                               "statut": statut, "portee": portee, "valeur": f"{m[c]:g}", "reference": f"{C.D[s][r][c]:g}",
                               "date_reference": str(jour(r))})
    return lignes


def force(l):
    return (l["statut"] != "presque") * 2 + (l["portee"] == "absolu")


def tenir_journal(C, etat):
    """Ajoute les événements nouveaux ; une seule ligne par jour, station, mesure et sens."""
    J = {}
    if os.path.exists(JOURNAL):
        with open(JOURNAL, encoding="utf-8", newline="") as f:
            for l in csv.DictReader(f):
                J[l["date"], l["station"], l["mesure"], l["sens"]] = l
    premier = not J
    dernier = max(max(d) for d in C.D.values())
    debut = dt.date(jour(dernier).year, 1, 1).toordinal() * 24 if premier else dernier - 40 * 24
    nouveaux = []
    for s in C.D:
        for k in sorted(x for x in C.D[s] if x >= debut):
            for l in evenements(C, s, k):
                cle = l["date"], s, l["mesure"], l["sens"]
                ancien, sg = J.get(cle), 1 if l["sens"] == "haut" else -1
                if ancien and (force(l), sg * float(l["valeur"])) <= (force(ancien), sg * float(ancien["valeur"])):
                    continue
                if ancien and force(l) == force(ancien):   # même jour, valeur plus forte : on garde l'ancienne référence
                    l["reference"], l["date_reference"] = ancien["reference"], ancien["date_reference"]
                    l["statut"] = "battu" if l["statut"] == "égalé" and float(l["valeur"]) != float(l["reference"]) else l["statut"]
                elif ancien and l["date_reference"] == l["date"]:
                    continue
                J[cle] = l
                if not ancien or force(l) > force(ancien):
                    nouveaux.append(l)
    lignes = sorted(J.values(), key=lambda l: (l["date"], l["station"], l["mesure"]))
    with open(JOURNAL, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, "date heure station mesure sens statut portee valeur reference date_reference".split())
        w.writeheader()
        w.writerows(lignes)
    return lignes, [] if premier else nouveaux


# ---------- textes ----------
def phrase(l):
    c = l["mesure"]
    d = dt.date.fromisoformat(l["date_reference"])
    v, r = float(l["valeur"]), float(l["reference"])
    genre = "absolu" if l["portee"] == "absolu" else f"de {MOIS[int(l['date'][5:7]) - 1]}".replace("de a", "d'a").replace("de o", "d'o")
    bas = " par le bas" if l["sens"] == "bas" else ""
    if l["statut"] == "presque":
        ecart = nb(r - v, c)
        return f"**{l['station']}** – {MESURES[c][0]} : {nb(v, c)}, à {ecart} du record {genre} ({nb(r, c)}, {date_fr(d)})"
    return f"**{l['station']}** – {MESURES[c][0]} : **{nb(v, c)}**, record {genre}{bas} {l['statut']} (ancien : {nb(r, c)}, {date_fr(d)})"


def blocs(L):
    """Trois niveaux : absolus, mensuels, presque records."""
    T = []
    for titre, choix in (("🔴 Records absolus", lambda l: force(l) == 3), ("🟠 Records mensuels", lambda l: force(l) == 2),
                         ("🟡 Presque records", lambda l: force(l) < 2)):
        X = [l for l in L if choix(l)]
        if X:
            T += [f"### {titre}", ""] + [f"- {phrase(l)}" for l in sorted(X, key=lambda l: (list(MESURES).index(l["mesure"]), l["station"]))] + [""]
    return "\n".join(T)


def alerter(nouveaux, dernier):
    """Un seul ticket par passage, et seulement si un record tombe."""
    recents = [l for l in nouveaux if (jour(dernier) - dt.date.fromisoformat(l["date"])).days <= ALERTE_JOURS]
    R = [l for l in recents if l["statut"] != "presque"]
    jeton = os.environ.get("GITHUB_TOKEN") if os.environ.get("GITHUB_ACTIONS") else None   # jamais de ticket hors de GitHub
    if not R:
        print("Aucun nouveau record, pas d'alerte")
        return
    a = sum(l["portee"] == "absolu" for l in R)
    b = len(R) - a
    titre = "🎈 Radiosondages : " + " et ".join(t for t in (
        f"{a} record{'s' * (a > 1)} absolu{'s' * (a > 1)}" if a else "", f"{b} record{'s' * (b > 1)} mensuel{'s' * (b > 1)}" if b else "") if t)
    jours = sorted({l["date"] for l in recents})
    corps = "\n".join(f"## {date_fr(dt.date.fromisoformat(j))}\n\n{blocs([l for l in recents if l['date'] == j])}" for j in jours)
    if not jeton:
        print(titre + "\n" + corps)
        return
    proprio = DEPOT.split("/")[0]
    r = requests.post(f"https://api.github.com/repos/{DEPOT}/issues", timeout=60,
                      json={"title": titre, "body": f"@{proprio}\n\n{corps}\n\nTableaux et cartes : https://github.com/{DEPOT}", "assignees": [proprio]},
                      headers={"Authorization": f"Bearer {jeton}", "Accept": "application/vnd.github+json"})
    r.raise_for_status()
    print("Alerte envoyée :", titre)


def gel_au_sol(m):
    """Profil complet entièrement sous 0 °C : l'isotherme est compté au niveau du sol dans la normale."""
    return m["iso"] is None and m["t850"] is not None and m["t850"] <= 0 and m["z500"] is not None


def normale(D, s, c, k):
    """Moyenne 1991-2020 à la même heure, dix jours de part et d'autre."""
    j, v = jour(k), []
    for a in range(1991, 2021):
        centre = dt.date(a, j.month, min(j.day, 28) if j.month == 2 else j.day).toordinal() * 24 + k % 24
        for h in range(-240, 241, 24):
            m = D[s].get(centre + h)
            if m and m["hyd"] is not None and -20 <= m["hyd"] <= 32:
                if m[c] is not None:
                    v.append(m[c])
                elif c == "iso" and gel_au_sol(m):
                    v.append(STATIONS[s][3])
    return sum(v) / len(v) if len(v) >= 300 else None


def derniere_heure(D, heure=None):
    """Dernier sondage disponible dans au moins 14 stations ; heure = 0 ou 12 pour n'en garder qu'une."""
    k = max(max(d) for d in D.values()) // 12 * 12
    while sum(k in d for d in D.values()) < 14 or heure not in (None, k % 24):
        k -= 12
    return k


def tableau_records(C):
    """Records absolus et mensuels par le haut et par le bas, en CSV ; renvoie les absolus par le haut."""
    A, lignes = {}, []
    for s in C.D:
        for c, (_, _, _, _, bas) in MESURES.items():
            if c == "v300" and s not in OUEST:
                continue
            for sens in (1, -1) if bas else (1,):
                for mo in range(13):
                    k = C.record(s, c, mo, sens, douteux=True)
                    if k is None:
                        continue
                    if mo == 0 and sens == 1:
                        A[s, c] = k
                    lignes.append([s, c, "haut" if sens == 1 else "bas", MOIS[mo - 1] if mo else "absolu", f"{C.D[s][k][c]:g}", jour(k), k % 24,
                                   "à confirmer" if a_confirmer(s, k) else ""])
    with open("donnees/records.csv", "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow("station mesure sens periode valeur date heure remarque".split())
        w.writerows(lignes)
    return A


def ete(D):
    """Écart moyen de chaque été à la normale 1991-2020, sondages de 0 h, toutes stations."""
    E = {}
    for c in ("iso", "t500", "z500", "eau"):
        ecarts = {}
        for s in D:
            mois = {}
            for k, m in D[s].items():
                d = jour(k)
                if k % 24 == 0 and 6 <= d.month <= 8 and m[c] is not None and m["hyd"] is not None and -20 <= m["hyd"] <= 32 and not (c == "eau" and m[c] > 60):
                    mois.setdefault((d.year, d.month), []).append(m[c])
            an = {a: sum(sum(mois[a, x]) / len(mois[a, x]) for x in (6, 7, 8)) / 3 for a in {q[0] for q in mois}
                  if all(len(mois.get((a, x), ())) >= 15 for x in (6, 7, 8))}
            base = [an[a] for a in range(1991, 2021) if a in an]
            if len(base) >= 22:
                for a, v in an.items():
                    ecarts.setdefault(a, []).append(v - sum(base) / len(base))
        E[c] = {a: sum(v) / len(v) for a, v in sorted(ecarts.items()) if a >= 1966 and len(v) >= 10}
    return E


def point_du_jour(D, J, heure):
    """Tableau du dernier sondage de 0 h ou de 12 h de chaque station : toutes les mesures, toutes les stations."""
    signes = {3: " 🔴", 2: " 🟠", 1: " 🟡", 0: " 🟡"}
    marques = {(l["station"], l["date"], l["heure"], l["mesure"]): signes[force(l)] for l in J}
    fin = max(max(d) for d in D.values())
    T = ["| Station | Sondage | Isotherme 0 °C | Température 850 hPa | Température 500 hPa | Géopotentiel 500 hPa | Épaisseur 1000-500 | Eau précipitable | Vent 300 hPa | Inversion basse |",
         "|---|---|---|---|---|---|---|---|---|---|"]
    for s in STATIONS:
        k = max((x for x in D[s] if x % 24 == heure and x > fin - 5 * 24), default=None)
        if k is None:
            T.append(f"| **{s}** | aucun depuis 5 jours |" + " – |" * 8)
            continue
        m, j, cases = D[s][k], jour(k), []
        for c in MESURES:
            if c == "v300" and s not in OUEST:
                cases.append("")
            elif c == "iso" and gel_au_sol(m):
                cases.append("gel au sol")
            elif m[c] is None:
                cases.append("–")
            else:
                n = normale(D, s, c, k)
                cases.append(f"**{nb(m[c], c)}**" + ("" if n is None else f" ({nb(m[c] - n, c, True, False)})") + marques.get((s, str(j), str(heure), c), ""))
        inv = f"+{m['inv']:.1f} °C".replace(".", ",") if (m["inv"] or 0) >= 1 else "–"
        T.append(f"| **{s}** | {date_fr(j, False)} | " + " | ".join(cases) + f" | {inv} |")
    return T


def readme(C, J, k, N, retards, recents):
    D, j = C.D, jour(k)
    fin = str(j - dt.timedelta(30))
    R = sorted((l for l in J if l["statut"] != "presque" and l["date"] >= fin), key=lambda l: l["date"], reverse=True)
    P = sorted((l for l in J if l["statut"] == "presque" and l["date"] >= fin), key=lambda l: l["date"], reverse=True)
    an = [l for l in J if l["date"][:4] == str(j.year) and l["statut"] != "presque"]
    T = ["# Radiosondages : 19 stations d'Europe de l'Ouest", "", f"Page mise à jour le **{date_fr(dt.datetime.now(dt.timezone.utc).date())}**.", "",
         "## Le point du jour", "", "Dernier sondage disponible de chaque station, avec sa date. Entre parenthèses, l'écart à la normale 1991-2020 pour la période de l'année.", "",
         "🔴 record absolu · 🟠 record mensuel · 🟡 presque record · – valeur absente (pour l'inversion : moins de 1 °C)", "",
         "### Sondages de 12 h UTC", ""] + point_du_jour(D, J, 12) + ["", "### Sondages de 0 h UTC", ""] + point_du_jour(D, J, 0) + ["",
         "Le vent à 300 hPa n'est suivi que sur les côtes ouest. Les sondages français arrivent le jour même (Météo-France), les autres avec un à deux jours de retard (NOAA).", ""]
    if recents:
        T += ["## Records et presque records des derniers jours", "", "![Records et presque records des derniers jours](images/carte_records_recents.png)", ""]
    T += ["## Records des 30 derniers jours", ""]
    T += [f"- {date_fr(dt.date.fromisoformat(l['date']))} : {phrase(l)}" for l in R] or ["Aucun record battu ni égalé."]
    T += ["", f"**En {j.year} :** {sum(l['portee'] == 'absolu' for l in an)} records absolus et {sum(l['portee'] != 'absolu' for l in an)} records mensuels battus ou égalés.", ""]
    T += ["## Presque records des 30 derniers jours", ""]
    T += [f"- {date_fr(dt.date.fromisoformat(l['date']))} : {phrase(l)}" for l in P] or ["Aucun."]
    T += ["", "## Cartes du jour", "", "### Isotherme 0 °C", "", "| 0 h UTC | 12 h UTC |", "|---|---|",
          "| ![Isotherme 0 °C à 0 h](images/carte_isotherme_00h.png) | ![Isotherme 0 °C à 12 h](images/carte_isotherme_12h.png) |", "",
          "### Température à 850 hPa", "", "| 0 h UTC | 12 h UTC |", "|---|---|",
          "| ![850 hPa à 0 h](images/carte_850_00h.png) | ![850 hPa à 12 h](images/carte_850_12h.png) |"]
    T += ["", "## Records absolus", "", "![Records absolus](images/records_absolus.png)", "", f"## Records de {MOIS[j.month - 1]}", "",
          f"![Records du mois](images/records_mois.png)", "", "## Évolution des étés", "", "![Évolution des étés](images/evolution_ete.png)", ""]
    if retards:
        T += [f"*Données de l'année en cours indisponibles ce jour : {', '.join(retards)}.*", ""]
    T += ["## Méthode", "",
          "- **Sondages de 0 h et 12 h UTC.** Les mesures sont recalculées à partir de chaque profil ; l'isotherme 0 °C est le dernier passage sous 0 °C en montant. Quand il gèle dès le sol, il est compté au niveau de la station dans la normale.",
          "- **Presque record :** à 100 m ou moins pour l'isotherme 0 °C, 1 °C à 850 et 500 hPa, 20 m pour le géopotentiel et l'épaisseur, 2 mm pour l'eau précipitable. Le vent à 300 hPa (côtes ouest) n'est signalé que s'il bat un record.",
          "- **Contrôle :** chaque valeur extrême doit être cohérente avec son profil, avec le sondage précédent ou suivant, et avec les stations voisines.",
          "- **Valeurs françaises de 1968-1969 :** souvent plus hautes que chez les voisins, elles sont marquées d'un astérisque et ne servent pas de référence aux alertes.",
          "- **Eau précipitable :** du sol à 500 hPa. Les capteurs ont changé au fil des décennies, prudence sur les tendances.", "",
          "## Fichiers", "", "- `donnees/records.csv` : records absolus et mensuels", "- `donnees/records_battus.csv` : journal des records et presque records",
          "- `donnees/meteofrance.csv` : derniers sondages français", "- `donnees/historique/` : mesures de chaque sondage depuis le début des séries", "",
          "Sources : [NOAA, archive IGRA v2.2](https://www.ncei.noaa.gov/products/weather-balloon/integrated-global-radiosonde-archive) ; [Météo-France, Radiosondages](https://www.data.gouv.fr/datasets/radiosondages-1) (Licence Ouverte 2.0). Fond de carte : Natural Earth. Police : Inter (licence OFL).", "",
          "Réalisation : @MeteoPedagogie <img src='logo/logo-meteo-pedagogie.png' alt='Logo Météo Pédagogie' height='28' align='absmiddle'>", ""]
    with open("README.md", "w", encoding="utf-8") as f:
        f.write("\n".join(T))


def main():
    os.makedirs("images", exist_ok=True)
    etat = json.load(open(ETAT, encoding="utf-8")) if os.path.exists(ETAT) else {}
    D, retards = charger(etat, "--reconstruire" in sys.argv)
    for s, (_, _, _, _, debut) in STATIONS.items():
        D[s] = {k: m for k, m in D[s].items() if jour(k).year >= debut}
    C = Controle(D)
    J, nouveaux = tenir_journal(C, etat)
    k = derniere_heure(D)
    N = {(s, c): normale(D, s, c, k) for s in D for c in list(MESURES)[:6]}
    A = tableau_records(C)
    M = {(s, c): C.record(s, c, jour(k).month, douteux=True) for s in D for c in list(MESURES)[:6]}
    images.tableau("images/records_absolus.png", "Radiosondages : records absolus par le haut", A, D, k, a_confirmer)
    images.tableau("images/records_mois.png", f"Radiosondages : records de {MOIS[jour(k).month - 1]} par le haut", M, D, k, a_confirmer)
    for h in (0, 12):                      # une carte pour 0 h, une pour midi
        kh = derniere_heure(D, h)
        for c, nom in (("iso", "isotherme"), ("t850", "850")):
            images.carte(f"images/carte_{nom}_{h:02d}h.png", c, D, N if kh == k else {(s, c): normale(D, s, c, kh) for s in D}, kh)
    images.evolution("images/evolution_ete.png", ete(D))
    recents = images.recents("images/carte_records_recents.png", J, D)
    readme(C, J, k, N, retards, recents)
    with open(ETAT, "w", encoding="utf-8") as f:
        json.dump({**etat, "dernier_sondage": f"{jour(k)} {k % 24}h"}, f, ensure_ascii=False, indent=1)
    alerter(nouveaux, max(max(d) for d in D.values()))
    for s in ("Payerne", "Bordeaux", "Murcie"):
        print(s, "isotherme", D[s][A[s, "iso"]]["iso"], jour(A[s, "iso"]))


if __name__ == "__main__":
    main()
