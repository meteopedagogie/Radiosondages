"""Images prêtes à publier : tableaux des records, cartes du jour, évolution des étés."""
import json
import os

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from matplotlib import font_manager, patheffects
from matplotlib.colors import LinearSegmentedColormap, Normalize
from matplotlib.patches import Rectangle

from signature import signer
from sondage import STATIONS

ICI = os.path.dirname(os.path.abspath(__file__))
for p in ("Regular", "Bold"):
    font_manager.fontManager.addfont(os.path.join(ICI, "polices", f"Inter-{p}.otf"))
plt.rcParams["font.family"] = "Inter"
FOND, ENCRE, GRIS = "#fcfcfb", "#0b0b0b", "#52514e"
SOURCE = "Sources : NOAA (archive IGRA v2.2) et Météo-France"
COLONNES = {"iso": "Isotherme 0 °C\n(m)", "t850": "Température\n850 hPa (°C)", "t500": "Température\n500 hPa (°C)", "z500": "Géopotentiel\n500 hPa (m)",
            "ep": "Épaisseur\n1000-500 (m)", "eau": "Eau précipitable\n(mm)"}


def fr(v, n=0, signe=False):
    v = round(v, n) + 0.0
    return (f"{v:+.{n}f}" if signe else f"{v:.{n}f}").replace(".", ",").replace("-", "−")


def pied(fig, y=.022, taille=12):
    fig.text(.03, y, SOURCE, fontsize=taille, color=GRIS)
    signer(fig, .97, y, "Réalisation : @MeteoPedagogie", fontsize=taille, weight="bold", color=ENCRE)


def date(k, annee=True):
    from radiosondages import date_fr, jour
    return date_fr(jour(k), annee)


def tableau(chemin, titre, R, D, dernier, a_confirmer):
    from radiosondages import jour
    actuel = jour(dernier).year
    fig = plt.figure(figsize=(13.5, 15), dpi=130, facecolor=FOND)
    ax = fig.add_axes([.03, .075, .94, .81])
    ax.set(xlim=(0, 100), ylim=(len(STATIONS) + 1.5, 0))
    ax.axis("off")
    for i, (c, t) in enumerate(COLONNES.items()):
        ax.text(17 + 14 * i + 6.8, .75, t, ha="center", va="center", fontsize=12.5, weight="bold", color=ENCRE, linespacing=1.25)
    etoile = False
    for n, s in enumerate(STATIONS):
        y = n + 1.5
        ax.text(0, y + .38, s, va="center", fontsize=14.5, weight="bold", color=ENCRE)
        ax.text(0, y + .76, f"depuis {STATIONS[s][4]}", va="center", fontsize=10, color=GRIS)
        for i, c in enumerate(COLONNES):
            x, k = 17 + 14 * i, R.get((s, c))
            if k is None:
                continue
            j, doute = jour(k), a_confirmer(s, k)
            etoile |= doute
            ax.add_patch(Rectangle((x + .2, y + .05), 13.2, .9, ec="none", fc="#f2c2a6" if j.year == actuel else "#cfe0f5" if j.year >= actuel - 11 else "#f1f0ec"))
            ax.text(x + 6.8, y + .37, fr(D[s][k][c], 1 if c in ("t850", "t500", "eau") else 0) + "*" * doute, ha="center", va="center", fontsize=14.5, weight="bold", color=ENCRE)
            ax.text(x + 6.8, y + .75, f"{j:%d/%m/%Y}", ha="center", va="center", fontsize=10.5, color=GRIS)
    fig.text(.03, .955, titre, fontsize=26, weight="bold", color=ENCRE)
    fig.text(.03, .922, f"19 stations d’Europe de l’Ouest, sondages de 0 h et 12 h UTC, jusqu’au {date(dernier)}", fontsize=14, color=GRIS)
    for x, f, t in ((.03, "#f2c2a6", f"Record établi en {actuel}"), (.24, "#cfe0f5", f"Record de {actuel - 11} à {actuel - 1}"), (.45, "#f1f0ec", f"Record antérieur à {actuel - 11}")):
        fig.patches.append(Rectangle((x, .888), .018, .014, fc=f, transform=fig.transFigure))
        fig.text(x + .024, .895, t, fontsize=12.5, va="center", color=ENCRE)
    fig.text(.03, .052, ("* Valeur française de 1968-1969, à confirmer. " if etoile else "") + "En cas d’égalité, la date la plus récente est indiquée.", fontsize=11.5, color=GRIS)
    pied(fig)
    fig.savefig(chemin)
    plt.close(fig)


# Projection conique conforme de Lambert, parallèles 40° et 57°, centrée sur 3° E
_a, _b = np.radians(40), np.radians(57)
_n = np.log(np.cos(_a) / np.cos(_b)) / np.log(np.tan(np.pi / 4 + _b / 2) / np.tan(np.pi / 4 + _a / 2))
_F = np.cos(_a) * np.tan(np.pi / 4 + _a / 2) ** _n / _n


def lambert(lon, lat):
    rho = lambda la: 6371 * _F / np.tan(np.pi / 4 + np.radians(la) / 2) ** _n
    t = _n * np.radians(np.asarray(lon) - 3)
    return rho(np.asarray(lat)) * np.sin(t), rho(48) - rho(np.asarray(lat)) * np.cos(t)


# Place de l'étiquette : (décalage x, décalage y, alignement)
PLACES = {"Valentia": (0, 32, "center"), "Camborne": (-18, 0, "right"), "De Bilt": (-18, 4, "right"), "Essen": (18, 4, "left"),
          "Stuttgart": (-6, 32, "center"), "Payerne": (18, 2, "left"), "La Corogne": (0, 32, "center"), "Santander": (0, -34, "center")}
CARTES = {"iso": ("Isotherme 0 °C", 0, 1500, "m"), "t850": ("Température à 850 hPa (vers 1 500 m)", 1, 12, "°C")}


def carte(chemin, c, D, N, k):
    from radiosondages import gel_au_sol
    titre, dec, borne, unite = CARTES[c]
    fig = plt.figure(figsize=(10.8, 13.5), dpi=130, facecolor=FOND)
    ax = fig.add_axes([.03, .125, .94, .755])
    ax.set_facecolor("#dfeaf3")
    with open(os.path.join(ICI, "carto", "europe.json")) as f:
        for p in json.load(f):
            ax.fill(*lambert(*np.array(p).T), fc="#f3f1ea", ec="#b3b0a6", lw=.7)
    couleurs, echelle = LinearSegmentedColormap.from_list("e", ["#1c5cab", "#86b6ef", "#f0efec", "#f0a07f", "#b8321a"]), Normalize(-borne, borne)
    halo = [patheffects.withStroke(linewidth=3.5, foreground="white")]
    for s, (_, la, lo, _, _) in STATIONS.items():
        m = D[s].get(k)
        gel = bool(m) and c == "iso" and gel_au_sol(m)
        if not m or (m[c] is None and not gel):
            continue
        x, y = lambert(lo, la)
        ecart = None if N.get((s, c)) is None else (STATIONS[s][3] if gel else m[c]) - N[s, c]
        ax.plot(x, y, "o", ms=17, mfc="#ffffff" if ecart is None else couleurs(echelle(ecart)), mec=ENCRE, mew=1, zorder=5)
        dx, dy, ha = PLACES.get(s, (18, 0, "left"))
        ax.annotate("Gel au sol" if gel else f"{fr(m[c], dec)} {unite}", (x, y), (dx, dy + 1), textcoords="offset points", ha=ha, va="bottom", fontsize=16, weight="bold", color=ENCRE, path_effects=halo, zorder=6)
        ax.annotate(s + ("" if ecart is None else f" ({fr(ecart, dec, True)})"), (x, y), (dx, dy - 1), textcoords="offset points", ha=ha, va="top", fontsize=11.5, color=GRIS, path_effects=halo, zorder=6)
    ax.set_aspect("equal")
    bas = lambert(3, 36.7)[1]
    ax.set(xlim=(-1290, 1490), ylim=(bas, bas + 2780 * (.755 * 13.5) / (.94 * 10.8)), xticks=[], yticks=[])
    for b in ax.spines.values():
        b.set_visible(False)
    fig.text(.03, .945, titre, fontsize=25, weight="bold", color=ENCRE)
    fig.text(.03, .905, f"Sondages du {date(k)} à {k % 24} h UTC ; entre parenthèses, écart à la normale 1991-2020", fontsize=13, color=GRIS)
    barre = fig.add_axes([.3, .088, .4, .013])
    barre.imshow(np.linspace(-1, 1, 256)[None], aspect="auto", cmap=couleurs, extent=(-borne, borne, 0, 1))
    barre.set(yticks=[], xticks=[-borne, 0, borne])
    barre.set_xticklabels([f"{fr(-borne)} {unite}", "normale", f"{fr(borne, 0, True)} {unite}"], fontsize=11, color=GRIS)
    barre.tick_params(length=0)
    for b in barre.spines.values():
        b.set_visible(False)
    pied(fig)
    fig.savefig(chemin)
    plt.close(fig)


TEINTES = {"t500": ("#2a78d6", "Température à 500 hPa", "z500"), "t850": ("#eb6834", "Température à 850 hPa", "z850"),
           "iso": ("#1baf7a", "Isotherme 0 °C", None), "eau": ("#4a3aa7", "Eau précipitable", None)}
JOURS = 4             # période couverte par la carte des derniers records


def milliers(v):
    return f"{v:,.0f}".replace(",", "\u202f")


def recents(chemin, J, D):
    """Carte des records et presque records des derniers jours : la mesure la plus marquante de chaque station. Renvoie False s'il n'y a rien."""
    import datetime as dt
    from radiosondages import MESURES, date_fr, force, jour, nb
    fin = jour(max(max(d) for d in D.values()))
    debut = fin - dt.timedelta(JOURS - 1)
    choix = {}
    for l in J:
        c = l["mesure"]
        if c not in TEINTES or not str(debut) <= l["date"] <= str(fin):
            continue
        seuil = MESURES[c][3]
        rang = (force(l), -abs(float(l["reference"]) - float(l["valeur"])) / seuil if l["statut"] == "presque" else 1,
                -list(TEINTES).index(c), float(l["valeur"]) * (1 if l["sens"] == "haut" else -1))
        if l["station"] not in choix or rang > choix[l["station"]][0]:
            choix[l["station"]] = rang, l
    if not choix:
        if os.path.exists(chemin):
            os.remove(chemin)
        return False
    index = {(l["station"], l["mesure"], l["sens"], l["date"]): l for l in J if l["statut"] != "presque"}
    L = []
    for _, l in sorted(choix.values(), key=lambda x: x[0], reverse=True):
        l = dict(l)                      # record battu plusieurs jours de suite : on remonte à celui d'avant l'épisode
        while l["statut"] != "presque":
            veille = index.get((l["station"], l["mesure"], l["sens"], l["date_reference"]))
            if not veille or l["date_reference"] < str(debut - dt.timedelta(6)) or veille["date_reference"] >= l["date_reference"]:
                break
            l["reference"], l["date_reference"] = veille["reference"], veille["date_reference"]
        L.append(l)
    fig = plt.figure(figsize=(10.8, 13.5), dpi=150, facecolor=FOND)
    ax = fig.add_axes([.03, .075, .94, .755])
    ax.set_facecolor("#dfeaf3")
    with open(os.path.join(ICI, "carto", "europe.json")) as f:
        for p in json.load(f):
            ax.fill(*lambert(*np.array(p).T), fc="#f3f1ea", ec="#b3b0a6", lw=.7)
    ax.set_aspect("equal")
    # cadre serré sur les stations concernées, sans zoomer à l'excès
    P = {l["station"]: lambert(STATIONS[l["station"]][2], STATIONS[l["station"]][1]) for l in L}
    X, Y = [p[0] for p in P.values()], [p[1] for p in P.values()]
    forme = (.755 * 13.5) / (.94 * 10.8)
    large = max(1900, max(X) - min(X) + 850, (max(Y) - min(Y) + 700) / forme)
    x0, y0 = (max(X) + min(X) - large) / 2, (max(Y) + min(Y) - large * forme) / 2
    y0 = min(y0, float(lambert(3, 68.4)[1]) - large * forme)      # le fond de carte s'arrête à 70° N
    ax.set(xlim=(x0, x0 + large), ylim=(y0, y0 + large * forme), xticks=[], yticks=[])
    for b in ax.spines.values():
        b.set_visible(False)
    e = 1 if len(L) <= 8 else .84 if len(L) <= 12 else .7      # taille des textes
    fig.canvas.draw()
    rendu, px, cadre = fig.canvas.get_renderer(), fig.dpi / 72, ax.get_window_extent()
    centres = {s: ax.transData.transform(p) for s, p in P.items()}
    halo = [patheffects.withStroke(linewidth=4, foreground="white")]
    pris = [(x - 20 * px, y - 20 * px, x + 20 * px, y + 20 * px) for x, y in centres.values()]

    def lignes(l):
        c, v, r = l["mesure"], float(l["valeur"]), float(l["reference"])
        m = D[l["station"]].get(dt.date.fromisoformat(l["date"]).toordinal() * 24 + int(l["heure"])) or {}
        niveau = m.get(TEINTES[c][2]) if TEINTES[c][2] else None
        d, an = dt.date.fromisoformat(l["date"]), l["date_reference"][:4]
        quoi = "absolu" if l["portee"] == "absolu" else ""
        T = [(l["station"], 15, True, ENCRE, None), (nb(v, c) + (f"   à {milliers(niveau)} m" if niveau else ""), 20, True, ENCRE, None)]
        if l["statut"] == "presque":
            T.append((f"à {nb(abs(r - v), c)} du record{' ' + quoi if quoi else ''} ({nb(r, c)} en {an})", 12, False, ENCRE, None))
        else:
            mois = date_fr(d, False).split()[1].upper()
            genre = "ABSOLU" if quoi else ("D’" if mois[0] in "AO" else "DE ") + mois
            froid = l["sens"] == "bas"
            T.append((f"RECORD {genre} {l['statut'].upper()}" + (" (FROID)" if froid else ""), 12, True, "white", "#1c4f9c" if froid else "#b3261e"))
            T.append((f"ancien : {nb(r, c)} en {an}", 11.5, False, GRIS, None))
            if len(L) > 8:                # carte chargée : référence et date sur la même ligne
                return T[:-1] + [(f"ancien : {nb(r, c)} en {an} ; {d.day} {date_fr(d, False).split()[1]}, {l['heure']} h", 11.5, False, GRIS, None)]
        return T + [(f"{date_fr(d, False)}, {l['heure']} h", 11.5, False, GRIS, None)]

    B = []
    for l in L:
        T, blocs, large_b, haut = lignes(l), [], 0, 0
        for t, taille, gras, coul, fond in T:
            z = fig.text(0, 0, t, fontsize=taille * e, weight="bold" if gras else "normal")
            w = z.get_window_extent(rendu).width
            z.remove()
            h = taille * e * px * (1.75 if fond else 1.42)
            blocs.append((t, taille * e, gras, coul, fond, haut, h))
            large_b, haut = max(large_b, w + (10 * px if fond else 0)), haut + h
        x, y = centres[l["station"]]
        possibles = []
        for ecart in (21, 32, 46, 62, 82, 105):
            g = ecart * px
            for u in (0, .25, .5, .75, 1):          # étiquette à droite, à gauche, au-dessus, au-dessous, plus ou moins décalée
                for bx, by in ((x + g, y - u * haut), (x - g - large_b, y - u * haut), (x - u * large_b, y + g), (x - u * large_b, y - g - haut)):
                    q = (bx, by, bx + large_b, by + haut)
                    dehors = max(0, cadre.x0 + 6 - q[0]) + max(0, q[2] - cadre.x1 + 6) + max(0, cadre.y0 + 6 - q[1]) + max(0, q[3] - cadre.y1 + 6)
                    possibles.append((dehors * 4000 + ecart * 40 + abs(u - .5) * 400, q, ecart))
        B.append((l, blocs, possibles))

    def croise(q, p):
        return max(0, min(q[2], p[2]) - max(q[0], p[0])) * max(0, min(q[3], p[3]) - max(q[1], p[1]))
    hasard, mieux = np.random.default_rng(1), None
    for essai in range(120):                        # plusieurs ordres de placement, on garde le moins encombré
        poses, places, total = list(pris), {}, 0
        for i in (range(len(B)) if not essai else hasard.permutation(len(B))):
            cout, q, ecart = min((c0 + 8 * sum(croise(q, p) for p in poses), q, d) for c0, q, d in B[i][2])
            total += cout
            poses.append(q)
            places[i] = q, ecart
        if mieux is None or total < mieux[0]:
            mieux = total, places
    for i, (l, blocs, _) in enumerate(B):
        x, y = centres[l["station"]]
        b, ecart = mieux[1][i]
        if ecart > 32:                   # étiquette éloignée : un trait la relie à son point
            bx, by = min(max(x, b[0]), b[2]), min(max(y, b[1]), b[3])
            ax.annotate("", (x, y), (bx, by), xycoords="figure pixels", textcoords="figure pixels", arrowprops={"arrowstyle": "-", "color": GRIS, "lw": 1.2}, zorder=4)
        droite = b[2] <= x
        for t, taille, gras, coul, fond, dy, h in blocs:
            marge = 5 * px if fond else 0
            ax.annotate(t, ((b[2] - marge) if droite else (b[0] + marge), b[3] - dy - h / 2), xycoords="figure pixels", ha="right" if droite else "left", va="center",
                        fontsize=taille, weight="bold" if gras else "normal", color=coul, zorder=7,
                        **({"bbox": {"boxstyle": "round,pad=.3", "fc": fond, "ec": "none"}} if fond else {"path_effects": halo}))
        battu = l["statut"] != "presque"
        ax.plot(*P[l["station"]], "*" if battu else "o", ms=(30 if battu else 17) * (e + 1) / 2, mfc=TEINTES[l["mesure"]][0], mec="white", mew=2, zorder=6)
    n = sum(l["statut"] != "presque" for l in L)
    p = len(L) - n
    morceaux = ([f"{n} record{'s' * (n > 1)}"] if n else []) + ([f"{p} presque record{'s' * (p > 1)}"] if p else [])
    fig.text(.03, .945, "Radiosondages : " + " et ".join(morceaux), fontsize=23.5, weight="bold", color=ENCRE)
    fig.text(.03, .912, f"Du {date_fr(debut, debut.year != fin.year)} au {date_fr(fin)}, heures UTC ; la mesure la plus marquante de chaque station", fontsize=13, color=GRIS)
    presentes = [c for c in TEINTES if any(l["mesure"] == c for l in L)]
    x = .03
    for c in presentes:
        fig.text(x, .878, "●", fontsize=17, color=TEINTES[c][0], va="center", family="DejaVu Sans")
        fig.text(x + .028, .879, TEINTES[c][1], fontsize=13, color=ENCRE, va="center")
        x += .06 + len(TEINTES[c][1]) * .0088
    if any(TEINTES[c][2] for c in presentes):
        fig.text(.03, .849, "À côté de la température : altitude du niveau 500 ou 850 hPa", fontsize=11.5, color=GRIS, va="center")
    pied(fig, .03)
    fig.savefig(chemin)
    plt.close(fig)
    return True


def evolution(chemin, E):
    titres = {"iso": ("Isotherme 0 °C (m)", 0), "t500": ("Température à 500 hPa (°C)", 1), "z500": ("Géopotentiel à 500 hPa (m)", 0), "eau": ("Eau précipitable (mm)", 1)}
    if not all(E.get(c) for c in titres):
        return
    fig = plt.figure(figsize=(12, 14), dpi=130, facecolor=FOND)
    fin = max(max(v) for v in E.values())
    for i, (c, (t, dec)) in enumerate(titres.items()):
        ax = fig.add_axes([.08, .695 - i * .2, .87, .155])
        ax.set_facecolor(FOND)
        ax.bar(E[c].keys(), E[c].values(), width=.78, color=["#d9583a" if v > 0 else "#2a78d6" for v in E[c].values()])
        ax.axhline(0, color="#8a8880", lw=.9)
        ax.set_title(t, loc="left", fontsize=15, weight="bold", color=ENCRE, pad=8)
        ax.set_xlim(1965, fin + 1.5)
        ax.set_xticks([a for a in range(1970, fin - 3, 10)] + [fin])
        ax.grid(axis="y", color="#e6e4dd", lw=.8)
        ax.set_axisbelow(True)
        ax.tick_params(length=0, labelsize=11.5, colors=GRIS)
        lo, hi = ax.get_ylim()
        ax.set_ylim(lo, hi * 1.22)
        ax.yaxis.set_major_formatter(lambda z, _: f"{z:+g}".replace(".", ",").replace("-", "−") if z else "0")
        for b in ax.spines.values():
            b.set_visible(False)
        a = max(E[c], key=E[c].get)
        droite = a > fin - 7
        ax.annotate(f"{a} : {fr(E[c][a], dec, True)}", (a, E[c][a]), (-6 if droite else 0, 5), textcoords="offset points", ha="right" if droite else "center", fontsize=12, weight="bold", color=ENCRE)
    fig.text(.03, .955, "L’été en altitude au-dessus de l’Europe de l’Ouest", fontsize=25, weight="bold", color=ENCRE)
    fig.text(.03, .922, "Écart à la normale 1991-2020, juin à août, sondages de 0 h UTC, moyenne de 10 à 19 stations selon l’année", fontsize=13.5, color=GRIS)
    pied(fig)
    fig.savefig(chemin)
    plt.close(fig)
