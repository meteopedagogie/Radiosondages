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
