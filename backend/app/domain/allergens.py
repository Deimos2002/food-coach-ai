"""The 14 allergens of EU regulation 1169/2011 (annex II): the words that reveal each one.

``named`` says that a name or an ingredients list mentions the allergen. ``ruled_out`` is for a
plain food of the French food table, which has no ingredients list: its name must exclude the
allergen, not only fail to mention it. Seafood that no list recognises, a cereal product that is
not one of the grains without gluten, or a food that is mixed, seasoned or filled is not proven.

``tests/domain/test_allergens.py`` checks the whole table against these lists.

Pure: no I/O. Every text is ``normalize``d (lowercase, no accents).
"""

from __future__ import annotations

import re

from app.domain.food_groups import FoodGroup as G

_SEAFOOD = r"|fruits? de mer|\bseafood|shellfish"
# By Open Food Facts tag: how it is called, and its words in French and in English.
ALLERGENS: dict[str, tuple[str, str]] = {
    "gluten": (
        "gluten (wheat, rye, barley, oats)",
        (r"gluten|\bbles?\b|froment|wheat|seigle|\brye\b|\borge\b|barley|avoine|\boats?\b"
        r"|\boat(?:meal|flake)|epeautre|spelt|kamut|triticale|engrain|einkorn|\bmalt|freekeh"
        r"|semoule|semolina|couscous|boulgour|bulgur|\bpains?\b|bread|\bloa(?:f|ves)\b"
        r"|\bbuns?\b|\brolls for|muffin|\brusks?\b|biscotte|crouton|\btoasts?\b|baguette"
        r"|\bpates?\b(?! d)|pasta|spaghetti|macaroni|\bnoodle|nouille|vermicelli|vermicelle"
        r"|\budon|\bramen|gnocchi|seitan|pizza|pastry|pate (?:a pizza|brisee|feuillet|sablee)"
        r"|phyllo|\bfilo\b|khatfa|\bbricks?\b|\bblinis?\b|panko|\bbatter|beignet|fritter"
        r"|\bpanee?s?\b|biscuit|cookie|\bcakes?\b|gateau|brioche|croissant|crepe|gaufre|waffle"
        r"|tortilla|soy sauce|sauce soja|\bbeers?\b|\bbieres?\b|flour|farine|chapelure"),
    ),
    "crustaceans": (
        "crustaceans",
        r"crustac|crevette|shrimp|prawn|\bcrabe?s?\b|homard|lobster|langoust|gambas|ecrevisse"
        r"|crayfish|crawfish|scampi|tourteau|\bkrill|araignee de mer|\betrilles?\b" + _SEAFOOD,
    ),
    "eggs": (
        "eggs",
        (r"\boeufs?\b|\beggs?\b|\bovo|albumen|mayonnaise|meringue|omelette|\baioli|hollandaise"
        r"|bearnaise|carbonara|quiche|creme (?:anglaise|patissiere)|custard|genoise"),
    ),
    "fish": (
        "fish",
        (r"poisson|\bfish|saumon|salmon|\bthons?\b|\btunas?\b|sardine|pilchard|maquereau"
        r"|mackerel|cabillaud|morue|\bcods?\b|\bcolins?\b|merlu|\bhakes?\b|anchois|anchov"
        r"|truite|trout|hareng|herring|surimi|\blieus? (?:noir|jaune|d.alaska)|pollacks?\b|pollocks?\b"
        r"|saithe|eglefin|haddock|merlan|whiting|\bplies?\b|carrelet|plaice|limande|\bsoles?\b"
        r"|\braies?\b|roussette|dogfish|\blottes?\b|baudroie|anglerfish|monkfish|espadon"
        r"|swordfish|turbot|fletan|halibut|d(?:o|au)rades?\b|sea ?bream|sea ?bass|vivaneau"
        r"|\bsnapper|rascasse|scorpionfish|\blingues?\b|anguille|\beels?\b|brochets?\b"
        r"|\bcarpes?\b|\bperches?\b|\bsandres?\b|\bpangas|eperlan|\bsmelts?\b|bonite|bonito"
        r"|albacore|germon|grondin|gurnard|capelan|capelin|chinchard|\bcong(?:re|er)s?\b|merou|grouper"
        r"|tilapia|esturgeon|sturgeon|caviar(?! d.aubergine)|\btarama|\blompe|\blump(?: fish| roe)"
        r"|\broe\b|poutargue|bottarga|requin|\bsharks?\b|\bmulets?\b|\bmullets?\b|rouget"
        r"|mahi ?mahi|\bsprats?\b|nuoc|worcester"),
    ),
    "peanuts": ("peanuts", r"arachide|cacaho?uete|peanut|groundnut"),
    "soybeans": (
        "soya",
        r"\bsoja\b|\bsoy|\btofu\b|edamame|\bmiso\b|tempeh|\bnatto\b|\btamari\b|\bshoyu\b|\bokara\b",
    ),
    "milk": (
        "milk",
        (r"\blaits?\b|\bmilk|\blacte|\blaitier|\bdairy|lactose|lactoserum|petit.lait|whey|casein"
        r"|lactalbumin|\bbeurre|\bbutter(?! ?nut)|babeurre|\bghee\b|creme|\bcream|fromage|cheese"
        r"|yaourt|yogh?urt|emmental|mozzarella|parmesan|gruyere|\bcomte\b|camembert|\bbrie\b"
        r"|roquefort|raclette|reblochon|cheddar|gouda|\bedam\b|mimolette|\bfeta\b|ricotta"
        r"|mascarpone|burrata|halloumi|\bchevres?\b|faisselle|petits?.suisses?|proteine lactique"
        r"|lactique?s? proteine|skyr|kefir|bechamel|ganache|cappuccino|\blatte\b|dulce de leche"),
    ),
    "nuts": (
        "tree nuts",
        (r"amande|almond|noisette|hazelnut|walnut|cajou|cashew|pecan|pistach|macadamia"
        r"|\bnoix\b(?! (?:de |d.)?(?:la )?(?:coco|muscade|saint|st\b|jambon|veau|boeuf|porc|joue))"
        r"|fruits? a coque|\bnuts?\b|pralin|frangipane|marzipan|massepain|gianduja|nougat"
        r"|calisson|amaretti|nutella|\bpinons?\b|\bpignons?\b"),
    ),
    "celery": ("celery", r"celeri|celery|remoulade"),
    "mustard": ("mustard", r"moutarde|mustard"),
    "sesame-seeds": ("sesame", r"sesame|tahin|houmous|hummus|gomasio|\bhal[vw]a\b|zaatar"),
    "sulphur-dioxide-and-sulphites": (
        "sulphites",
        r"sulfit|sulphit|e ?22[0-8]\b|anhydride sulfureux|dioxyde de soufre|sul(?:f|ph)ur diox",
    ),
    "lupin": ("lupin", r"lupin"),
    "molluscs": (
        "molluscs",
        r"mollusq|mollusc|\bmoules?\b|mussel|huitre|oyster|calamar|calmar|encornet|squid|poulpe"
        r"|pieuvre|octopus|escargot|\bsnails?\b|saint[- ]jacques|scallop|petoncle|\bpectens?\b"
        r"|seiche|cuttlefish|palourde|\bpraires?\b|\bclams?\b|bulot|buccin|whelk"
        r"|(?<!\ba )(?<!\ba la )\bcoques?\b(?! d)|cockle|bigorneau|winkle|ormeau|abalone"
        r"|couteaux? de mer|razor clam|\bconchs?\b|limpet" + _SEAFOOD,
    ),
}
_NAMED = {tag: re.compile(pattern) for tag, (_, pattern) in ALLERGENS.items()}

# Words that hold an allergen's name without the allergen: "oyster mushroom", "lait de coco".
_NO_GLUTEN = (
    r"(?:riz|rice|mais|maize(?:/corn)?|corn|pois(?: chiches?)?|chick ?peas?|sarrasin|buckwheat"
    r"|chataignes?|chestnut|lentilles?|lentils?|quinoa|millet|manioc|cassava|teff|soja|soya?"
    r"|coco|coconut|amandes?|almond|lupin|pommes? de terre|potato(?:es)?|sorgho|sorghum"
    r"|caroube|carob|guar)"
)
_PLANT = (
    r"(?:coco|coconut|amandes?|almond|soja|soya?|avoine|oat|riz|rice|noisettes?|hazelnut|cajou"
    r"|cashew|chanvre|hemp|epeautre)"
)
_LOOKALIKE = {tag: re.compile(pattern) for tag, pattern in {
    "gluten": (
        rf"(?:farines?|flours?|semoules?|semolina|vermicell\w+|nouilles?|noodles?) (?:de |of )?{_NO_GLUTEN}\b"
        rf"|\b{_NO_GLUTEN} (?:flours?|semolina|vermicell\w+|noodles?)"
    ),
    "eggs": r"oeufs? de (?:lompe|lump|saumon|truite|cabillaud|poisson)",
    "milk": (
        rf"(?:laits?|cremes?) (?:de |d.)?{_PLANT}\b|\b{_PLANT} (?:milk|cream)"
        r"|(?:cacao|cocoa|cacaho?uetes?|peanut|almond|nut|shea) butter"
        r"|beurre de (?:cacao|cac\w+|karite)|cream of tartar"
        r"|creme de (?:tartre|marrons?|cassis|sesame)|water kefir|kefir de fruits?"
    ),
    "nuts": r"pommes? (?:de terre )?noisettes?|noisettes? potato",
    "molluscs": r"pleurotes? en (?:forme d.)?huitres?|oyster mushrooms?",
}.items()}
GLUTEN_FREE = re.compile(r"(?:sans|without|no) gluten|gluten[- ]free")

_GRAIN_WITHOUT_GLUTEN = re.compile(
    rf"\b{_NO_GLUTEN}\b|tapioca|\btaro\b|\byams?\b|igname|patates? douces?|plantain"
    r"|jerusalem artichoke|topinambour|amarant|french fries|\bfrites\b|\brostis?\b")
_FROM_THE_SEA = ("fish", "crustaceans", "molluscs")
# Fish of the table whose names mean other things elsewhere: "bar", "ray", "pike".
_TABLE_FISH = re.compile(
    r"\bbars?\b|\bbass\b|\bbream\b|\bbreme|\bray\b|\bling\b|\bpike\b|\bcarp\b|\bperch\b|\bdab\b"
    r"|megrim|cardine|\bbogue\b|dentex|\bdente\b|john dory|saint.pierre|\bmaigre\b|meagre"
    r"|\bsalema\b|\bsaupe\b|grenadier|pouting|tacaud|hairtail|\bsabre|crevalle|carangue"
    r"|\bscads?\b|garfish|orphie|\bchar\b|\bomble|wolffish|loup|whitefish|coregone|tonguesole"
    r"|redfish|sebaste|bullhead|silure|burbot|sand smelt|lingue|julienne")
_MIXED = re.compile(
    r"sauce|season|assaisonn|spice[ds]|epice[es]|flavou?r|aromati|marina|terrine|rillette"
    r"|croquette|fritter|duchess|dauphin|mashed|mousseline|\bpurees? de pommes? de terre|stuffed|farci"
    r"|\bfilled|fourre|\bmix|melange|preparation|prepared|cuisine|breaded|\bpanee?s?\b|[- ]style\b"
    r"|facon|broth|stock\b|bouillon|potato (?:flakes|wedge)|crisps|spreadable")
# What such a food often holds without its name saying so.
_BAKED = (r"bread|\bpains?\b|\bloa(?:f|ves)\b|baguette|\bbuns?\b|\brolls for|muffin|brioche|\brusks?\b"
          r"|biscotte|toast|crouton|cracker|pastry|\bpate\b|dough|\bblinis?\b|cereals?\b|cereales?\b"
          r"|flakes|puffed|souffle|muesli|granola")
_OFTEN = {tag: re.compile(pattern) for tag, pattern in {
    "gluten": r"flakes|puffed|souffle|french fries|\bfrites\b|pre-fried|noisette|rosti",
    "eggs": _BAKED + r"|\bpastas?\b|\bpates\b|gnocchi|noodle|nouille",
    "milk": _BAKED + r"|margarine|vegeta(?:l|ble) fat|smoothie|omelette",
    "nuts": _BAKED + r"|seeds and",
    "peanuts": _BAKED + r"|frying oil|vegeta(?:l|ble) (?:fat|oil)|combined oil|\bnuts\b",
    "soybeans": _BAKED + r"|margarine|vegeta(?:l|ble) (?:fat|oil)|combined oil|frying oil",
    "sesame-seeds": _BAKED + r"|\bseeds\b",
    "lupin": _BAKED + r"|flour|farine",
    "fish": _SEAFOOD[1:],
    "celery": r"vegetables|legumes\b",
    "sulphur-dioxide-and-sulphites": (
        r"\bdried\b|\bsech|\bsecs?\b|raisin|\bprunes?\b|\bwines?\b|\bvins?\b|cidre|cider|vinaigre"
        r"|vinegar|candied|confit|crevette|shrimp|prawn|langoust|lobster|pickled|grape juice"
        r"|canned|appertis|syrup|sirop|lemon juice|lime juice|jus de citron"),
}.items()}


def named(tag: str, text: str) -> bool:
    """Does a name or an ingredients list mention the allergen?"""
    lookalike = _LOOKALIKE.get(tag)
    return bool(_NAMED[tag].search(lookalike.sub(" ", text) if lookalike else text))


def is_fish(name: str) -> bool:
    """For a food of the seafood group: is it a fish, and not a shrimp or a mussel?"""
    return named("fish", name) or bool(_TABLE_FISH.search(name))


def ruled_out(tag: str, name: str, group: G | None) -> bool:
    """Does the name of a plain food, which does not mention the allergen, exclude it?"""
    if _MIXED.search(name) or (tag in _OFTEN and _OFTEN[tag].search(name)):
        return False
    if tag == "gluten" and group in (G.STARCH, G.WHOLEGRAIN):
        return bool(_GRAIN_WITHOUT_GLUTEN.search(name))
    if tag in _FROM_THE_SEA and group in (G.FISH, G.OILY_FISH):
        return is_fish(name) or any(named(t, name) for t in _FROM_THE_SEA)
    return True
