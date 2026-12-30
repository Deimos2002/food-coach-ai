"""Which French supermarkets a product comes from, and the one a search names.

Pure, on ``normalize``d text (lowercase, no accents). A shop is known by its name on the packet,
by its own brands (Milbona is only sold at Lidl), or by the stores Open Food Facts lists.
"""

from __future__ import annotations

import re

# Each shop, and how its name is written on packets, in store lists and in searches.
_NAMES = {
    "lidl": r"lidl", "aldi": r"aldi", "leclerc": r"leclerc", "carrefour": r"carr?efour",
    "auchan": r"auchan", "intermarche": r"inter ?marche", "casino": r"casino",
    "monoprix": r"monoprix", "franprix": r"franprix", "picard": r"picard",
    "super u": r"(?:super|hyper|systeme|magasins?|marche) ?u|u express",
}
_SHOP = {shop: re.compile(rf"\b(?:{name})\b") for shop, name in _NAMES.items()}
_ASKED = re.compile(rf"(?:\b(?:de )?chez )?\b(?:{'|'.join(_NAMES.values())})\b")
_NOT_A_SHOP = frozenset(("domaine picard",))

# Brands sold by one shop only: those that Open Food Facts lists there and nowhere else.
_OWN_BRANDS = {
    "lidl": """1001 delights|alesto|alpenfest style|baresa|belbake|bellarom|bon gelati|chef select
        |chef select to go|chef to go select|chene d'argent|combino|confiserie firenze|crownfield|crusti croc
        |culinea|deluxe|duc de coeur|dulano|el tequito|envia|favorina|fin carre|freeway|freshona|gelatelli
        |golden sun|harvest basket|italiamo|j. d. gross|j.d. gross|kania|l'etal du boucher|l'etal du volailler
        |lord nelson|lovilio|maitre jean pierre|maitre jean-pierre|maribel|mcennedy|milbona|mister choc|nautica
        |ocean sea|piquebroche|primadonna|saguaro|saladinettes|saskia|saveurs de nos regions|select & go
        |snack day|sol&mar|solevita|sondey|tastino|toque du chef|trattoria alfredo|trattorio alfredo|vemondo
        |vergers gourmands|vita d'or|vitafit|vitasia""",
    "aldi": """asia green garden|biscotto|bon et bio|choceur|corril|cucina|cucina nobile|d'antelli|daylicious
        |fleurs des champs|golden bridge|golden seafood|gourmet finest cuisine|gut bio|gutbio|isaura
        |la cuisine des saveurs|le cavalier|le marsigny|le paturon|les patissades|lyttos|mannapain
        |mein veggie tag|milsa|milsani|moser roth|mucci|my vay|pays gourmand|rio d'oro|simplement bon et bio
        |sun snacks|tante odile""",
    "leclerc": """bio village|brin de jour|chaque jour sans gluten|copains copines|cote snack|cote table
        |couleurs vives|delisse|douceur du verger|eco +|eco+|epi d'or|equador|eskiss|ferial|frucci|jafaden
        |les croises|marque repere|mots d'enfants|nat&vie|nos regions ont du talent|notre jardin
        |p'tit deli|panier du primeur|peche ocean|pic'express|plantation|pom'lisse|regal soupe|ronde des mers
        |rustica|saint charmin|saint-azay|tables du monde|tablette d'or|tablier blanc|tokapi|tradilege|turini
        |volandry""",
    "carrefour": """bon app'|elise & felicie|esprit de fete|interdis|reflets de france|simpl|terre d'italia""",
    "auchan": """better life|l'oiseau|mieux vivre sans gluten|mmm !|mmm!|pierre chanau|pouce|rik & rok
        |rik&rok|tavola in italia""",
    "intermarche": """adelie|bouton d'or|chabrior|chabrior bio|elodie|fiorini|itineraire de nos regions
        |itineraire des saveurs|ivoria|jean roze|la campaniere|la fournee campaniere|monique ranou|odyssee
        |paquito|paturages|planteur des tropiques|pommette|regain|saint eloi|top budget|vieille cave|volae""",
    "casino": """doodingues|saveurs d'ailleurs|terre & saveurs""",
    "monoprix": """monop' daily|monop'daily""",
    "picard": """cuisine evasion|formule express""",
    "super u": """bien vu|bien vu !|bien vu!|mat & lou|prix mini|u""",
}
_OWNER = {" ".join(brand.split()): shop for shop, brands in _OWN_BRANDS.items() for brand in brands.split("|")}


def shops_of(brands: str, stores: str = "") -> list[str]:
    """The shops of a product, from its comma-separated ``brands`` and ``stores``."""
    found = set()
    own = [b.strip() for b in brands.split(",")]
    for brand in own:
        if brand in _OWNER:
            found.add(_OWNER[brand])
        elif brand.startswith("u "):  # "U Bio", "U Saveurs"
            found.add("super u")
    names = [b for b in own if b not in _NOT_A_SHOP] + stores.split(",")
    return [shop for shop, name in _SHOP.items() if shop in found or any(name.search(n) for n in names)]


def asked(query: str) -> tuple[str | None, str]:
    """The shop a search names and the food it is about: "croissant lidl" -> ("lidl", "croissant")."""
    named = _ASKED.search(query)
    if named is None:
        return None, query
    shop = next(shop for shop, name in _SHOP.items() if name.search(named.group()))
    return shop, " ".join(f"{query[:named.start()]} {query[named.end():]}".split())
