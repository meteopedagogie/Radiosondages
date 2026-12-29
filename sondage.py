"""Lecture d'un sondage et calcul des mesures. Même calcul pour la NOAA (IGRA) et Météo-France."""
import datetime as dt
import math

STATIONS = {  # nom: (identifiant IGRA, latitude, longitude, altitude, début de la série continue)
    "Lerwick": ("UKM00003005", 60.1392, -1.1847, 82, 1956), "Valentia": ("EIM00003953", 51.9381, -10.2433, 24, 1962),
    "Camborne": ("UKM00003808", 50.2183, -5.3275, 87, 1956), "Schleswig": ("GMM00010035", 54.5275, 9.5487, 43, 1955),
    "De Bilt": ("NLM00006260", 52.1, 5.1833, 2, 1966), "Essen": ("GMM00010410", 51.4041, 6.9677, 150, 1966),
    "Lindenberg": ("GMM00010393", 52.2085, 14.118, 98, 1957), "Stuttgart": ("GMM00010739", 48.8281, 9.2, 314, 1957),
    "Munich": ("GMM00010868", 48.2446, 11.5525, 484, 1977), "Vienne": ("AUM00011035", 48.2486, 16.3564, 198, 1956),
    "Payerne": ("SZM00006610", 46.8116, 6.9425, 490, 1954), "Trappes": ("FRM00007145", 48.7744, 2.0097, 167, 1956),
    "Brest": ("FRM00007110", 48.4538, -4.3912, 92, 1956), "Bordeaux": ("FRM00007510", 44.8306, -0.6914, 51, 1956),
    "Nîmes": ("FRM00007645", 43.8569, 4.4064, 60, 1956), "Santander": ("SPM00008023", 43.4911, -3.8006, 52, 1987),
    "La Corogne": ("SPM00008001", 43.3658, -8.4214, 58, 1963), "Madrid": ("SPM00008221", 40.4667, -3.5556, 609, 1956),
    "Murcie": ("SPM00008430", 38.0019, -1.1708, 61, 1985)}
FRANCE = ("Brest", "Trappes", "Bordeaux", "Nîmes")
OUEST = ("Lerwick", "Valentia", "Camborne", "Brest", "La Corogne")
# iso : isotherme 0 °C ; t850, t500 ; z500 ; ep : épaisseur 1000-500 ; eau ; v300 ; inv : inversion ; hyd : contrôle ; v400, v250 ; z850 : altitude du niveau 850 hPa
CHAMPS = "iso t850 t500 z500 ep eau v300 inv hyd v400 v250 z850".split()
R = 29.27   # constante de l'air sec divisée par la pesanteur (m/K)


def heure_ronde(a, m, j, h):
    """Sondage de 23 h rattaché à 0 h du lendemain, de 11 h à 12 h. None pour les autres heures."""
    if h in (22, 23):
        d, n = dt.date(a, m, j) + dt.timedelta(1), 0
    elif 0 <= h <= 3:
        d, n = dt.date(a, m, j), 0
    elif 10 <= h <= 14:
        d, n = dt.date(a, m, j), 12
    else:
        return None
    return d.toordinal() * 24 + n


def vapeur(td):
    return 6.112 * math.exp(17.67 * td / (td + 243.5))


def mesures(niveaux, altitude):
    """niveaux : (pression Pa, altitude m, température °C, point de rosée °C, vent m/s, au sol ?), None si absent."""
    niv = sorted(niveaux, key=lambda n: -n[0])
    if len(niv) < 3:
        return None
    a = {}
    for n in niv:
        if n[0] not in a or n[2] is not None:
            a[n[0]] = n
    r = dict.fromkeys(CHAMPS)
    vide = (0, None, None, None, None, False)
    n1000, n850, n700, n500 = (a.get(p, vide) for p in (100000, 85000, 70000, 50000))
    r["t850"], r["t500"], r["z500"] = n850[2], n500[2], n500[1]
    r["z850"] = n850[1]
    for p in (400, 300, 250):
        r[f"v{p}"] = a.get(p * 100, vide)[4]
    temp = [n for n in niv if n[2] is not None]
    alt = [n for n in niv if n[1] is not None]

    if None not in (n850[1], n850[2], n500[1], n500[2]):   # géopotentiel et températures sont-ils cohérents ?
        c = [n for n in temp if 50000 <= n[0] <= 85000]
        r["hyd"] = n500[1] - n850[1] - sum(R * ((x[2] + y[2]) / 2 + 273.15) * math.log(x[0] / y[0]) for x, y in zip(c, c[1:]))

    def hauteur(p):
        for x, y in zip(alt, alt[1:]):
            if x[0] >= p >= y[0]:
                return x[1] if x[0] == y[0] else x[1] + (y[1] - x[1]) * math.log(x[0] / p) / math.log(x[0] / y[0])

    if n500[0] and len(temp) > 3:          # dernier passage sous 0 °C en montant
        for x, y in zip(temp, temp[1:]):
            if y[0] < 40000:
                break
            if x[2] > 0 >= y[2]:
                z = hauteur(math.exp(math.log(x[0]) + x[2] / (x[2] - y[2]) * math.log(y[0] / x[0])))
                r["iso"] = r["iso"] if z is None else z

    sol = next((n for n in niv if n[5]), None)
    z1000 = None
    if sol and sol[2] is not None and sol[0] > 85000:
        zs = altitude if sol[1] is None else sol[1]
        if abs(zs - altitude) < 150:
            z1000 = zs - R * (sol[2] + 273.15) * math.log(100000 / sol[0])
    if z1000 is None:
        z1000 = n1000[1]
    if z1000 is not None and n1000[1] is not None and abs(z1000 - n1000[1]) > 60:
        z1000 = None
    if z1000 is not None and n500[1] is not None:
        ecart = 0 if None in (n850[1], n850[2]) else n850[1] - z1000 - R * (n850[2] + 276.15) * math.log(1 / .85)
        if abs(ecart) < 65:
            r["ep"] = n500[1] - z1000

    if sol and None not in (sol[3], n850[3], n700[3], n500[3]):
        h = [(n[0], .622 * vapeur(n[3]) / (n[0] / 100 - .378 * vapeur(n[3]))) for n in niv if n[3] is not None and n[0] >= 50000]
        r["eau"] = sum((x[1] + y[1]) / 2 * (x[0] - y[0]) for x, y in zip(h, h[1:])) / 9.80665

    if temp:                               # plus forte hausse de température dans les 2 500 premiers mètres
        froid, r["inv"] = temp[0][2], 0.0
        for n in temp:
            if n[0] < temp[0][0] * .74:
                break
            froid = min(froid, n[2])
            r["inv"] = max(r["inv"], n[2] - froid)
    arrondi = {"iso": 0, "z500": 0, "ep": 0, "z850": 0}
    return {k: None if v is None else round(v, arrondi.get(k, 1)) for k, v in r.items()}


def lire_igra(lignes, altitude):
    """Fichier NOAA : renvoie {heure ronde: mesures}."""
    def entier(t, d=1):
        try:
            v = int(t)
        except ValueError:
            return None
        return None if v <= -8000 else v / d
    sorties, cle, niv = {}, None, []

    def finir():
        if cle is not None:
            m = mesures(niv, altitude)
            if m and (cle not in sorties or remplis(m) >= remplis(sorties[cle])):
                sorties[cle] = m
    for l in lignes:
        if l[0] == "#":
            finir()
            cle, niv = heure_ronde(int(l[13:17]), int(l[18:20]), int(l[21:23]), int(l[24:26])), []
        elif cle is not None:
            p = entier(l[9:15])
            if not p or p < 25000:
                continue
            t, rh, dep = entier(l[22:27], 10), entier(l[28:33], 1000), entier(l[34:39], 10)
            td = None
            if t is not None and dep is not None:
                td = t - dep
            elif t is not None and rh:
                g = math.log(rh * vapeur(t) / 6.112)
                td = 243.5 * g / (17.67 - g)
            niv.append((int(p), entier(l[16:21]), t, td, entier(l[46:51], 10), l[1] == "1"))
    finir()
    return sorties


def remplis(m):
    return sum(v is not None for v in m.values())


def lire_meteofrance(json, altitude):
    """Fichier Météo-France. La montée est repérée par le niveau du sol : son étiquette « direction » est inversée."""
    profils = [p for p in json if (p.get("levels") or {}).get("observations")]   # la descente manque souvent
    if not profils:
        return None
    montee = max(profils, key=lambda s: max((o[0] or 0) for o in s["levels"]["observations"]))
    rang = {p["name"]: p["index"] for p in montee["levels"]["properties"]}
    kelvin = lambda v: None if v is None else v - 273.15
    obs = sorted((o for o in montee["levels"]["observations"] if o[rang["p_niv"]]), key=lambda o: -o[rang["p_niv"]])
    if not obs or obs[0][rang["p_niv"]] < 85000:
        return None
    return mesures([(o[rang["p_niv"]], o[rang["geop"]], kelvin(o[rang["t"]]), kelvin(o[rang["td"]]), o[rang["ff"]], i == 0)
                    for i, o in enumerate(obs) if o[rang["p_niv"]] >= 25000], altitude)
