"""Can this food be suggested under the user's own rules? (France-first design)

``check`` answers ``ok``, ``avoid`` or ``unsure`` with its reasons. It fails closed: what is
not known is ``unsure``, and only ``ok`` foods are ever suggested. It never blocks logging.

What each kind of source can prove:
- A packaged product is judged on its ingredients, allergen tags and labels. Without an
  ingredients list nothing is proven, so it is ``unsure``.
- A plain food from the French food table ("Lentils, cooked") is its name. Meat from the table
  is ``ok`` with a note to buy it halal, because the choice is made in the shop.
- A mixed food without ingredients (a table "lasagna", a dish typed by hand) is ``unsure``.

This reads what the label says. It is not a certification and not medical advice: the app
tells an allergic user to read the packaging.

Pure: no I/O.
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from dataclasses import dataclass, field
from decimal import Decimal

from app.domain.food_groups import FoodGroup as G
from app.services.search import normalize

OK, AVOID, UNSURE = "ok", "avoid", "unsure"

# EU 1169/2011 annex II, by Open Food Facts tag, with the words that reveal each one in a
# name or ingredients list (matched on accent-free lowercase text).
ALLERGENS: dict[str, tuple[str, str]] = {
    "gluten": ("gluten (wheat, rye, barley, oats)",
               (r"gluten|\bbles?\b|froment|wheat|seigle|\brye\b|\borge\b|barley|avoine|\boats?\b"
               r"|epeautre|spelt|semoule|semolina|couscous|boulgour|bulgur|\bpains?\b|bread"
               r"|baguette|\bpates?\b(?! d)|pasta|spaghetti|seitan|biscuit|brioche|croissant"
               r"|flour(?! rice)|farine(?! de (?:riz|mais|pois|sarrasin))|chapelure")),
    "crustaceans": ("crustaceans", (r"crustac|crevette|shrimp|prawn|crabe?\b|homard|lobster"
                    r"|langoust|gambas|ecrevisse|crayfish")),
    "eggs": ("eggs", r"\boeufs?\b|\beggs?\b|\bovo|albumen|mayonnaise|meringue|omelette"),
    "fish": ("fish", (r"poisson|\bfish|saumon|salmon|\bthon\b|\btuna\b|sardine|maquereau|mackerel"
             r"|cabillaud|\bcod\b|colin|merlu|\bhake\b|anchois|anchov|truite|trout|hareng|herring"
             r"|surimi")),
    "peanuts": ("peanuts", r"arachide|cacahuete|peanut|groundnut"),
    "soybeans": ("soya", r"\bsoja\b|\bsoy|\btofu\b|edamame|\bmiso\b|tempeh"),
    "milk": ("milk", (r"\blaits?\b|\bmilk|lactose|lactoserum|whey|casein|beurre(?! de (?:cacao|cac))"
             r"|\bbutter(?! ?nut)|creme|\bcream|fromage|cheese|yaourt|yogh?urt|emmental|mozzarella"
             r"|parmesan|babeurre|lactique?s? proteine|skyr|kefir")),
    "nuts": ("tree nuts", (r"amande|almond|noisette|hazelnut|\bnoix\b|walnut|cajou|cashew|pecan"
             r"|pistach|macadamia|fruits? a coque|\bnuts?\b|praline|\bpinons?\b")),
    "celery": ("celery", r"celeri|celery|celeriac"),
    "mustard": ("mustard", r"moutarde|mustard"),
    "sesame-seeds": ("sesame", r"sesame|tahin|houmous|hummus"),
    "sulphur-dioxide-and-sulphites": ("sulphites", r"sulfit|sulphit|e ?22[0-8]\b"),
    "lupin": ("lupin", r"lupin"),
    "molluscs": ("molluscs", (r"mollusq|mollusc|\bmoules?\b|mussel|huitre|oyster|calamar|squid"
                 r"|poulpe|octopus|escargot|snail|saint[- ]jacques|scallop|seiche|palourde|clam")),
}
_ALLERGEN_RE = {k: re.compile(p) for k, (_, p) in ALLERGENS.items()}

# "sans porc", "pork-free", "vinaigre de vin": said about something that is not there.
_NEGATED = re.compile(
    r"(?:sans|without|no|non|ni|0 ?%|zero)[ -](?:de |d.|any |added )?"
    r"(?:porc|pork|alcool|alcohol|jambon|gelatine|lait|lactose|gluten|oeufs?|eggs?|milk|soja|soy"
    r"|arachides?|peanuts?|fruits? a coque|nuts|sulfites?)"
    r"|(?:pork|alcohol|gluten|milk|lactose|egg|nut|soy|dairy)[- ]free"
    r"|(?:vinaigres?|vinegar) (?:a l.ancienne |balsamique )?(?:de |of |from )?(?:vin|wine|cidre|cider|xeres)(?: \w+)?"
    r"|(?:red |white |sherry |cider )?(?:wine|cider|sherry) vinegar"
)
_PORK = re.compile(
    r"\bporcs?\b|\bpork|\bcochon|\bsaindoux|\blard\b|\blardo+ns?\b|\bsangliers?\b|\bmarcassin|\bboar\b|\bcouennes?\b|\bpancetta"
    r"|\bprosciutto|\bguanciale|\bcoppa\b|\bspeck\b|\bandouill|\brosette\b|\bgroins?\b|\bpig\b"
)
# Usually pork, unless another animal is named.
_PORK_BY_DEFAULT = re.compile(
    r"\bjambon|\bhams?\b|\bbacon|\bsaucisse|\bsausage|\bsaucisson|\bchorizo|\bsalami|\bmortadel"
    r"|\bchipolata|\bknack|\bboudin|\bcervelas|\bpates? (?:de campagne|en croute|de foie)|\bterrine"
    r"|\brillettes?\b|\bcharcut|\bdelicatessen|\bcured meat|\bcordons? bleus?|\bquiche lorraine"
    r"|\bcarbonara|\bcassoulet|\bchoucroute|\bpate\b.*\bcrust"
)
_OTHER_ANIMAL = re.compile(
    r"dinde|turkey|volaille|poultry|poulet|chicken|canard|duck|boeuf|beef|veau|veal|agneau|lamb"
    r"|mouton|mutton|thon|tuna|saumon|salmon|sardine|maquereau|mackerel|crab|poisson|fish"
    r"|vegetal|vegetar|vegan|plant[- ]based|soja|soy|tofu"
)
_VEGETAL = re.compile(r"vegetal|vegetar|vegan|plant[- ]based|\bveggie")
_MEAT = re.compile(
    r"\bviandes?\b|\bmeats?\b|\bboeufs?\b|\bbeef\b|\bpoulets?\b|\bchickens?\b|\bdindes?\b|\bturkey\b"
    r"|\bvolailles?\b|\bpoultry\b|\bveaux?\b|\bveal\b|\bagneaux?\b|\blamb\b|\bmoutons?\b|\bmutton\b"
    r"|\bcanards?\b|\bduck\b|\bfoies?\b|\bliver\b|\bmerguez|\bsteaks?\b|graisse de (?:canard|boeuf)"
)
_ALCOHOL = re.compile(
    r"\balcools?\b|\balcohol(?:ic)?\b|\bethanol|\bvins?\b|\bwines?\b|\bbieres?\b|\bbeers?\b"
    r"|\brhums?\b|\brums?\b|\bcognac|\bchampagne|\bwhisk|\bliqueur|\bvodka|\bkirsch|\bporto\b"
    r"|\bmadere|\bmarsala|\bcalvados|\barmagnac|\bcidres?\b|\bciders?\b|\bsangria|\bamaretto"
    r"|\bgrand marnier|\bcointreau|\bpastis\b|\bbourbon whisk|\bsake\b|\bmirin|\bbourguignon"
    r"|\bcoq au vin|\bwelsh\b|\bfondue savoyarde|\bbaba\b|\bcreme de cassis"
)
_BLOOD = re.compile(r"\bblood\b(?! orange)|\bsang\b")
_GELATIN = re.compile(r"gelatine?s?\b|\be ?441\b|\be ?542\b|graisses? animales?|animal fat")
_GELATIN_SAFE = re.compile(r"gelatine? de poisson|fish gelatin|gelatine? halal|gelatine? vegetale")
_CARMINE = re.compile(r"\be ?120\b|carmin|cochineal|cochenille")
_EMULSIFIER = re.compile(r"\be ?47[0-7]|mono[- ]? ?et diglycerides|mono-? and diglycerides")

# Foods whose name says what they are.
_PLAIN = frozenset({
    G.FRUIT_VEG, G.PULSES, G.NUTS, G.WHOLEGRAIN, G.STARCH, G.OILY_FISH, G.FISH, G.POULTRY,
    G.RED_MEAT, G.EGGS, G.DAIRY, G.JUICE, G.DRINK, G.FAT,
})
# Single-ingredient seasonings and basics of the food table, whatever their group.
_BASICS = re.compile(
    r"(?:^|/ )(?:garlic|ginger|basil|bay,|chervil|chives?|coriander|dill|marjoram|mint|oregano"
    r"|parsley|rosemary|sage|savory|tarragon|thyme|herbs|herbes de provence|(?:black|white|cayenne)"
    r" pepper|caraway|cardamom|cinnamon|cloves|cumin|fennel, seed|fenugreek|nutmeg|paprika|poppy"
    r"|saffron|turmeric|mix of 4 spices|capers|gherkin, pickled|olives?\b(?!.*stuffed)|salt\b(?!.*celery)"
    r"|vinegar|coconut milk|honey|sugar,|baker's yeast|baking powder|sodium bicarbonate|peanut,"
    r"|tofu, (?:plain|silky)|tempeh|sesame|tahini|sunflower, seed|pumpkin and squash, seed|flaxseed"
    r"|chia|hemp|alfalfa|coconut|chestnut|soybean, seed)"
)
# Dough leaves up to about 0.1 g of alcohol per 100 g. Above that, some was added: prepacked
# sliced bread reaches 0.9 g in the French food table.
_ALCOHOL_TRACE = Decimal("0.1")
_MEAT_GROUPS = frozenset({G.POULTRY, G.RED_MEAT, G.PROCESSED_MEAT})
_GROUP_ALLERGENS = {
    G.DAIRY: {"milk"}, G.EGGS: {"eggs"}, G.FISH: {"fish"}, G.OILY_FISH: {"fish"},
}


@dataclass(frozen=True)
class Rules:
    halal: bool = False
    no_pork: bool = False
    no_alcohol: bool = False
    allergens: frozenset[str] = frozenset()

    @property
    def any(self) -> bool:
        return self.halal or self.no_pork or self.no_alcohol or bool(self.allergens)


@dataclass(frozen=True)
class Food:
    """What is known about a food. ``None`` means not known, never "none"."""

    name: str
    group: G | None = None
    packaged: bool = False
    ingredients: str | None = None
    allergens: frozenset[str] | None = None
    traces: frozenset[str] | None = None
    labels: frozenset[str] | None = None
    alcohol: Decimal | None = None


@dataclass(frozen=True)
class Verdict:
    status: str
    reasons: tuple[str, ...] = ()
    notes: tuple[str, ...] = field(default=())


def _clean(text: str) -> str:
    return _NEGATED.sub(" ", normalize(text))


def check(food: Food, rules: Rules) -> Verdict:
    if not rules.any:
        return Verdict(OK)
    name = _clean(food.name)
    known = food.ingredients is not None and food.ingredients.strip() != ""
    text = f"{name} , {_clean(food.ingredients or '')}"
    halal_label = "en:halal" in (food.labels or frozenset())
    # Is the composition known? By its ingredients, or because the name says it all.
    composed = known or (
        not food.packaged and (food.group in _PLAIN or bool(_BASICS.search(normalize(food.name))))
    )
    avoid: list[str] = []
    unsure: list[str] = []
    notes: list[str] = []

    if (rules.halal or rules.no_pork) and not halal_label:
        default = _PORK_BY_DEFAULT.search(text)
        if _PORK.search(text):
            avoid.append("contains pork")
        elif default and not _OTHER_ANIMAL.search(text):
            (unsure if known else avoid).append("usually made with pork")
        elif default and not known and not _VEGETAL.search(name):
            unsure.append("may contain pork: no ingredients list")
        if _GELATIN.search(_GELATIN_SAFE.sub(" ", text)):
            unsure.append("contains gelatine or animal fat of unstated origin")
    if rules.halal and not halal_label:
        meat = _MEAT.search(text) or food.group in _MEAT_GROUPS
        if meat and not _VEGETAL.search(name):
            if food.packaged:
                unsure.append("contains meat without a halal label")
            else:
                notes.append("choose halal meat")
        if _BLOOD.search(text):
            avoid.append("contains blood")
        if _CARMINE.search(text):
            unsure.append("contains carmine (E120), an insect colouring")
        if _EMULSIFIER.search(text):
            notes.append("contains emulsifiers (E470-E477) whose origin is not stated")
    if rules.halal or rules.no_alcohol:
        if food.group is G.ALCOHOL or (
            food.alcohol is not None and food.alcohol > _ALCOHOL_TRACE and "vinegar" not in name
        ):
            avoid.append("contains alcohol")
        elif _ALCOHOL.search(text):
            avoid.append("made with alcohol")

    for tag in sorted(rules.allergens):
        label, pattern = ALLERGENS[tag][0], _ALLERGEN_RE[tag]
        off = f"en:{tag}"
        if off in (food.allergens or ()) or pattern.search(text) or (
            tag in _GROUP_ALLERGENS.get(food.group, ()) and not known
        ):
            avoid.append(f"contains {label}")
        elif off in (food.traces or ()):
            avoid.append(f"may contain traces of {label}")

    if not composed and not avoid:
        unsure.append("no ingredients list to check")
    if avoid:
        return Verdict(AVOID, tuple(dict.fromkeys(avoid)), tuple(notes))
    if unsure:
        return Verdict(UNSURE, tuple(dict.fromkeys(unsure)), tuple(notes))
    if food.packaged and rules.allergens:
        notes.append("read the label: recipes change")
    return Verdict(OK, (), tuple(notes))


def check_all(foods: Iterable[Food], rules: Rules) -> Verdict:
    """A dish is as good as its worst ingredient."""
    verdicts = [(f, check(f, rules)) for f in foods]
    worst = next((s for s in (AVOID, UNSURE) if any(v.status == s for _, v in verdicts)), OK)
    reasons = [f"{f.name}: {r}" for f, v in verdicts if v.status == worst != OK for r in v.reasons]
    notes = [n for _, v in verdicts for n in v.notes]
    return Verdict(worst, tuple(dict.fromkeys(reasons)), tuple(dict.fromkeys(notes)))
