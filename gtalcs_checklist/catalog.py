"""Éléments de la checklist et calcul des 171 points de progression du 100 %.

Tout se lit dans les variables globales du script (partie en cours ou bloc SRPT de la
sauvegarde). Règles :
    ("var", n)         variable n non nulle
    ("ge", n, v)       variable n >= v
    ("eq", n, v)       variable n == v
    ("count", n, k, v) au moins v variables non nulles parmi n .. n+k-1
Les numéros de variables viennent du script de la version PS2 européenne (ce sont les
mêmes sur PSP pour celles que la bibliothèque de Sanny Builder nomme).
"""

from dataclasses import dataclass, field

ISLANDS = {1: "Portland", 2: "Staunton Island", 3: "Shoreside Vale"}

# donneur (préfixe de la clé de texte) -> (nom, île)
GIVERS = {
    "VIC": ("Vincenzo Cilli", 1), "SAL": ("Salvatore Leone", 1), "JDT": ("JD O'Toole", 1),
    "MAC": ("Ma Cipriani", 1), "MAR": ("Maria Latore", 1),
    "SALS": ("Salvatore Leone", 2), "RAYS": ("Ray Machowski", 2), "DONS": ("Donald Love", 2),
    "NEDS": ("Ned Burner", 2),
    "SALH": ("Salvatore Leone", 3), "DONH": ("Donald Love", 3), "TOSH": ("Toshiko Kasen", 3),
}
GIVER_ORDER = list(GIVERS)

# Variables (version PS2 européenne)
V_PACKAGES = 11            # 100 drapeaux, 1 = ramassé
V_PACKAGES_COUNT = 561
V_RAMPAGES = 163           # 20 drapeaux, 1 = réussi
V_USJ = 183                # 26 drapeaux, 1 = réussi
V_USJ_ALL = 213
V_RACE_BEST = 348          # meilleure place de chaque course de rue
V_LOVE_CARS = 421          # 16 drapeaux, 1 = livrée
V_LOVE_ALL = 420
N_LOVE = 16
LOVE_GARAGE = (73.6, -1508.0)     # SET_GARAGE du script IMPORT

# Missions annexes : (id, nom, groupe, île, règle, note)
SIDE = [
    ("taxi", "Taxi : 100 courses", "Véhicules", 0, ("var", 217),
     "Dans un taxi : bouton R3. Les 100 courses n'ont pas besoin d'être d'affilée."),
    ("ambu", "Ambulancier : niveau 12", "Véhicules", 0, ("var", 215), "Dans une ambulance : bouton R3."),
    ("vigi", "Justicier : niveau 12", "Véhicules", 0, ("var", 214),
     "Dans une voiture de police (ou un véhicule de l'armée) : bouton R3."),
    ("fire", "Pompier : niveau 12", "Véhicules", 0, ("var", 216), "Dans un camion de pompiers : bouton R3."),
    ("trash1", "Trash Dash — Portland", "Véhicules", 1, ("var", 219), "Dans un camion poubelle, sur cette île."),
    ("trash2", "Trash Dash — Staunton Island", "Véhicules", 2, ("var", 220), "Dans un camion poubelle, sur cette île."),
    ("trash3", "Trash Dash — Shoreside Vale", "Véhicules", 3, ("var", 221),
     "Dans un camion poubelle, sur cette île."),
    ("pizza", "Well Snacked Pizza (10 niveaux)", "Véhicules", 0, ("var", 443),
     "Sur le scooter de livraison de pizzas."),
    ("noodle", "Noodle Punk (10 niveaux)", "Véhicules", 0, ("var", 276),
     "Sur le scooter de livraison de nouilles."),
    ("race0", "Low-Rider Rumble", "Courses de rue", 0, ("eq", V_RACE_BEST + 0, 1), "Finir 1er."),
    ("race1", "Deimos Dash", "Courses de rue", 0, ("eq", V_RACE_BEST + 1, 1), "Finir 1er."),
    ("race2", "Wi-Cheetah Run", "Courses de rue", 0, ("eq", V_RACE_BEST + 2, 1), "Finir 1er."),
    ("race3", "Red Light Racing", "Courses de rue", 0, ("eq", V_RACE_BEST + 3, 1), "Finir 1er (moto)."),
    ("race4", "Torrington TT", "Courses de rue", 0, ("eq", V_RACE_BEST + 4, 1), "Finir 1er (moto)."),
    ("race5", "Gangsta GP", "Courses de rue", 0, ("eq", V_RACE_BEST + 5, 1), "Finir 1er (moto)."),
    ("rcbomb", "RC Triad Take-Down", "Radiocommandés", 0, ("var", 273), ""),
    ("rc1", "Thrashin' RC", "Radiocommandés", 0, ("var", 222), "Au moins le niveau 1."),
    ("rc2", "Ragin' RC", "Radiocommandés", 0, ("var", 223), "Au moins le niveau 1."),
    ("rc3", "Chasin' RC", "Radiocommandés", 0, ("var", 224), "Au moins le niveau 1."),
    *[(f"bg{k}", f"Bumps & Grinds — circuit {k}", "Bumps & Grinds", 0, ("var", 399 + k), "")
      for k in range(1, 11)],
    ("angel1", "Avenging Angels — Portland", "Avenging Angels", 1, ("var", 261),
     "Il faut porter la tenue Avenging Angels."),
    ("angel2", "Avenging Angels — Staunton Island", "Avenging Angels", 2, ("var", 262),
     "Il faut porter la tenue Avenging Angels."),
    ("angel3", "Avenging Angels — Shoreside Vale", "Avenging Angels", 3, ("var", 263),
     "Il faut porter la tenue Avenging Angels."),
    ("carsale", "Car Salesman", "Défis", 0, ("ge", 266, 2), ""),
    ("bikesale", "Bike Salesman", "Défis", 0, ("ge", 437, 2), ""),
    ("faggio", "GO GO Faggio", "Défis", 0, ("var", 316), ""),
    ("karma", "Karmageddon (mission annexe)", "Défis", 0, ("var", 317), ""),
    ("wong", "Wong Side of the Tracks", "Défis", 0, ("var", 265), ""),
    ("scrap", "Scrapyard Challenge", "Défis", 0, ("var", 278), ""),
    ("tour", "See the Sight Before your Flight", "Défis", 0, ("var", 459), ""),
    ("slash", "Slash TV", "Défis", 0, ("var", 275), ""),
    ("tp1", "9mm Mayhem", "Défis", 0, ("var", 281), "En passager."),
    ("tp2", "Scooter Shooter", "Défis", 0, ("var", 283), "En passager."),
    ("ts1", "AWOL Angel", "Défis", 0, ("var", 286), "En passager."),
]


@dataclass
class Item:
    id: str
    name: str
    category: str
    rule: tuple
    positions: list = field(default_factory=list)     # coordonnées du monde (x, y)
    note: str = ""
    group: str = ""
    layer: str = ""


@dataclass
class Category:
    id: str
    name: str
    items: list[Item] = field(default_factory=list)


def island_of(x: float) -> int:
    return 1 if x >= 620 else 3 if x <= -300 else 2


def where(pos) -> str:
    return f"{ISLANDS[island_of(pos[0])]} ({pos[0]:.0f}, {pos[1]:.0f})"


def build_catalog(data: dict) -> list[Category]:
    cats = []
    if not data.get("missions"):
        return cats
    for isl, iname in ISLANDS.items():
        cat = Category(f"m{isl}", f"Missions — {iname}")
        for m in data["missions"]:
            giver, gisl = GIVERS.get(m["giver"], (m["giver"], 0))
            if gisl != isl:
                continue
            cat.items.append(Item(f"m_{m['key']}", m["name"] or m["key"], cat.id,
                                  ("ge", m["counter"], m["n"] + 1),
                                  note=f"Mission {m['n']} de {giver} ({iname}).",
                                  group=f"{giver}"))
        cats.append(cat)

    side = Category("side", "Missions annexes")
    race_keys = ["RAC1", "RAC2", "RAC3", "BIK1", "BIK2", "BIK3"]
    for sid, name, group, _isl, rule, note in SIDE:
        if sid.startswith("race"):
            name = data.get("names", {}).get(race_keys[int(sid[4:])], name)
        side.items.append(Item(sid, name, side.id, rule, note=note, group=group))
    cats.append(side)

    pk = Category("pk", "Paquets cachés")
    for p in data["packages"]:
        pos = tuple(p["pos"][:2])
        isl = island_of(pos[0])
        pk.items.append(Item(f"p{p['n']}", f"Paquet {p['n']}", pk.id, ("var", p["var"]), [pos],
                             note=f"{where(pos)}, altitude {p['pos'][2]:.0f}.\n"
                                  "Chaque tranche de 10 paquets compte pour le 100 %.",
                             group=ISLANDS[isl], layer="packages"))
    cats.append(pk)

    rp = Category("rp", "Saccages")
    for r in data["rampages"]:
        pos = tuple(r["pos"]) if r.get("pos") else None
        text = r.get("desc") or ""
        rp.items.append(Item(f"r{r['n']}", f"Saccage {r['n']}" + (f" — {text}" if text else ""),
                             rp.id, ("eq", r["var"], 1), [pos] if pos else [],
                             note=(where(pos) + "." if pos else ""), group=ISLANDS[island_of(pos[0])]
                             if pos else "", layer="rampages" if pos else ""))
    cats.append(rp)

    us = Category("usj", "Sauts uniques")
    for u in data["usj"]:
        pos = tuple(u["pos"][:2]) if u.get("pos") else None
        us.items.append(Item(f"u{u['n']}", f"Saut {u['n']}", us.id, ("eq", u["var"], 1),
                             [pos] if pos else [], note=(f"Départ : {where(pos)}." if pos else ""),
                             group=ISLANDS[island_of(pos[0])] if pos else "", layer="usj" if pos else ""))
    us.items.append(Item("usj_all", "Bonus : tous les sauts uniques", us.id, ("var", V_USJ_ALL),
                         note="Point de progression accordé quand les 26 sauts sont réussis.",
                         group="Bonus"))
    cats.append(us)

    lm = Category("love", "Car-azy Car Give Away (Love Media)")
    cars = data.get("love_cars") or [{"name": f"Voiture {k + 1}"} for k in range(N_LOVE)]
    for k, car in enumerate(cars[:N_LOVE]):
        lm.items.append(Item(f"love{k + 1}", car["name"], lm.id, ("var", V_LOVE_CARS + k),
                             [LOVE_GARAGE],
                             note=f"À livrer au garage de Love Media, {where(LOVE_GARAGE)}.",
                             group="Voitures", layer="love"))
    lm.items.append(Item("love_all", "Les 16 voitures livrées", lm.id, ("var", V_LOVE_ALL),
                         note="Point de progression accordé à la 16e voiture.", group="Bonus"))
    cats.append(lm)
    return cats


def all_items(cats: list[Category]) -> list[Item]:
    return [it for c in cats for it in c.items]


def evaluate(rule, st) -> bool | None:
    if st is None:
        return None
    v = st.var
    op = rule[0]
    if op == "var":
        return v(rule[1]) != 0
    if op == "ge":
        return v(rule[1]) >= rule[2]
    if op == "eq":
        return v(rule[1]) == rule[2]
    if op == "count":
        return sum(v(rule[1] + k) != 0 for k in range(rule[2])) >= rule[3]
    raise ValueError(f"Règle inconnue : {rule!r}")


def progress(rule, st) -> str:
    return ""


TOTAL_POINTS = 171


def percent(st, data: dict) -> tuple[float, int, int]:
    """(pourcentage, points, 171), calculé comme le jeu : un point par mission de l'histoire
    et par mission annexe, un point par tranche de 10 paquets, par saccage et par saut,
    plus le bonus de tous les sauts et celui des 16 voitures de Love Media."""
    v = st.var
    pts = sum(v(m["counter"]) >= m["n"] + 1 for m in data.get("missions", []))
    pts += sum(evaluate(rule, st) for *_x, rule, _n in SIDE)
    pk = sum(v(p["var"]) != 0 for p in data.get("packages", []))
    pts += pk // 10
    pts += sum(v(r["var"]) == 1 for r in data.get("rampages", []))
    pts += sum(v(u["var"]) == 1 for u in data.get("usj", []))
    pts += v(V_USJ_ALL) != 0
    pts += v(V_LOVE_ALL) != 0
    return 100.0 * pts / TOTAL_POINTS, pts, TOTAL_POINTS
