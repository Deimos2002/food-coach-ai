"""Food groups of the French food guide, and the milk sugar in a food (France-first design).

Two questions about a product, answered from its catalogue data and never guessed:

- ``classify_ciqual`` / ``classify_packaged``: which group does it belong to? ``None`` means
  "can't tell", and ``DISH`` means a mix whose parts are not recorded. The food guide counts
  both only in its upper bounds.
- ``milk_sugar``: how much of its sugar can be lactose or galactose? The ANSES limit does not
  count those two, so the answer is a range per 100 g; the sugar rule uses the end that never
  overstates.

Pure: no I/O. Decimal only.
"""

from __future__ import annotations

import re
from decimal import Decimal
from enum import StrEnum

from app.domain.values import Range
from app.services.search import normalize

ZERO = Decimal(0)


class FoodGroup(StrEnum):
    FRUIT_VEG = "fruit_veg"
    PULSES = "pulses"
    NUTS = "nuts"
    WHOLEGRAIN = "wholegrain"
    STARCH = "starch"
    OILY_FISH = "oily_fish"
    FISH = "fish"
    POULTRY = "poultry"
    RED_MEAT = "red_meat"
    PROCESSED_MEAT = "processed_meat"
    EGGS = "eggs"
    DAIRY = "dairy"
    SWEET = "sweet"
    SNACK = "snack"
    SUGARY_DRINK = "sugary_drink"
    JUICE = "juice"
    DRINK = "drink"
    ALCOHOL = "alcohol"
    FAT = "fat"
    DISH = "dish"
    OTHER = "other"


G = FoodGroup

# Everything below is matched on ``normalize``d text (lowercase, no accents).
_WHOLE = re.compile(
    r"\bwhole[ -]?(?:grain|meal|wheat)|\bwholemeal|\bcomplete?s?\b|\bintegral|\bbrown rice\b"
    r"|\briz brun\b|\boat ?(?:flake|meal|bran)|\brolled oat|\bflocons? d.avoine|\boats?\b|\bquinoa\b"
    r"|\bbuckwheat|\bsarrasin|\bbulgur|\bboulgour|\bmultigrain"
)
_OILY = re.compile(
    r"salmon|saumon|sardine|mackerel|maquereau|herring|hareng|anchov|anchois|trout|truite"
    r"|\beel\b|anguille|sprat|pilchard"
)
_POULTRY = re.compile(
    r"\b(?:chicken|poulet|turkey|dinde|poultry|volaille|duck|canard|goose|oie|hen|poule|quail"
    r"|caille|guinea|pintade|pigeon|rabbit|lapin|ostrich|autruche|capon|chapon|pheasant"
    r"|feathered|white)\b"
)
_NOT_SALTED = re.compile(
    r"unsalted|no added salt|without (?:added )?salt|non sale|sans sel|not salted"
)
_SALTED = re.compile(r"\bsalted\b|\bsalee?s?\b|grillee?s? (?:et )?salee?s?")
_NOT_NUTS = re.compile(
    r"\bseeds?\b(?! and peanuts)|flaxseed|tahini|coconut|chestnut|soybean"
)
_ALCOHOL_FREE = re.compile(r"alcohol free|non alcoholic|sans alcool|0[.,]0 ?%|\bzero alcool")
_DRIED = re.compile(r"\bdried\b|\bsecs?\b|\bseche|raisin|dates?\b|dattes?|pruneaux?|prunes?\b|compote")
_MILKY = re.compile(r"\bmilk|\blait|latte|cappuccino|lacte|chocolate|chocolat|cocoa|cacao")


def _sugary(sugars: Decimal | None) -> bool:
    """Drinks above 1 g of sugar per 100 ml. An unknown amount is treated as sugary, so a
    drink is never silently cleared."""
    return sugars is None or sugars > 1


def classify_ciqual(
    grp: str, ssgrp: str, sssgrp: str, name_en: str, sugars: Decimal | None = None
) -> FoodGroup | None:
    """The group of a Ciqual food from its official group codes; the name only decides
    inside a code (whole grain, oily fish, poultry, salted nuts)."""
    name = normalize(name_en)
    sub, leaf = ssgrp, sssgrp
    if grp == "01":
        return G.DISH
    if sub == "0201" or sub == "0204":
        return G.FRUIT_VEG
    if sub == "0202":
        return G.STARCH
    if sub == "0203":
        return G.PULSES
    if sub == "0205":
        if _NOT_NUTS.search(name):  # seeds, coconut, chestnuts: the guide's daily nuts are not these
            return G.OTHER
        return G.SNACK if _SALTED.search(name) and not _NOT_SALTED.search(name) else G.NUTS
    if sub == "0303":
        return G.SNACK
    if grp == "03":
        return G.WHOLEGRAIN if _WHOLE.search(name) else G.STARCH
    if sub in ("0401", "0402"):
        if leaf[-2:] in ("03", "04") or _POULTRY.search(name):
            return G.POULTRY
        return G.RED_MEAT
    if sub == "0403":
        if leaf == "040309":
            return G.OTHER
        return G.DISH if leaf == "040307" else G.PROCESSED_MEAT
    if sub == "0404":
        return G.RED_MEAT if "burger" in name else G.PROCESSED_MEAT
    if sub in ("0405", "0406", "0407", "0408", "0409"):
        if "surimi" in name or "bread" in name:
            return G.DISH
        return G.OILY_FISH if _OILY.search(name) else G.FISH
    if sub == "0410":
        return G.EGGS
    if grp == "05":
        if sub == "0504":
            return G.FAT
        if leaf in ("050203", "050204", "050205"):
            return G.SWEET
        return G.OTHER if leaf == "050306" else G.DAIRY
    if sub == "0601":
        return G.DRINK
    if sub == "0602":
        if leaf == "060201":
            return G.JUICE
        return G.SUGARY_DRINK if _sugary(sugars) else G.DRINK
    if sub == "0603":
        return G.DRINK if _ALCOHOL_FREE.search(name) else G.ALCOHOL
    if sub == "0707":
        if sugars is not None and sugars <= 15:
            return G.WHOLEGRAIN if _WHOLE.search(name) or "muesli" in name else G.STARCH
        return G.SWEET
    if grp in ("07", "08"):
        return G.SWEET
    if grp == "09":
        return G.FAT
    if grp in ("10", "11"):
        return G.OTHER
    return None


# Open Food Facts "pnns_groups_2", present on single-product lookups.
_PNNS: dict[str, FoodGroup] = {
    "fruits": G.FRUIT_VEG, "vegetables": G.FRUIT_VEG, "dried fruits": G.FRUIT_VEG,
    "legumes": G.PULSES, "potatoes": G.STARCH, "cheese": G.DAIRY, "milk and yogurt": G.DAIRY,
    "dairy desserts": G.SWEET, "ice cream": G.SWEET, "sweets": G.SWEET,
    "chocolate products": G.SWEET, "biscuits and cakes": G.SWEET, "pastries": G.SWEET,
    "appetizers": G.SNACK, "salty and fatty products": G.SNACK,
    "processed meat": G.PROCESSED_MEAT, "eggs": G.EGGS, "fats": G.FAT,
    "dressings and sauces": G.OTHER, "soups": G.DISH, "one-dish meals": G.DISH,
    "pizza pies and quiches": G.DISH, "sandwiches": G.DISH,
    "alcoholic beverages": G.ALCOHOL, "fruit juices": G.JUICE,
    "fruit nectars": G.SUGARY_DRINK, "sweetened beverages": G.SUGARY_DRINK,
    "artificially sweetened beverages": G.DRINK, "unsweetened beverages": G.DRINK,
    "waters and flavored waters": G.DRINK, "teas and herbal teas and coffees": G.DRINK,
}

# First match wins, tried on the category and then on the name. Every alternative starts at a
# word ("semoule" is not "moule"). Mixed dishes and sweets come before their ingredients:
# "chicken pizza" is a dish; "fruit yogurt" is dairy.
_PLAIN = (
    r"(?:canned|frozen|fresh|dried|raw|sliced|mixed|vacuum|packed|pickled|seasoned|grated|grilled"
    r"|organic|cooked|french|mashed|green|red|baby|surgeles?|poele|\d+|petits?|mini|duo"
    r"|trio|melange|bouquets?|salade|concasse|de|d|des|en)"
)
_PACKAGED: list[tuple[re.Pattern[str], FoodGroup]] = [
    (re.compile(rf"\b(?:{p})"), g)
    for p, g in (
        ((r"alcohol free|sans alcool|non alcoholic|diet (?:cola|soda)|artificially sweetened"
         r"|unsweetened (?:beverage|flavored)"), G.DRINK),
        ((r"(?:wines?|vins?|beers?|bieres?|champagnes?|whisk(?:e)?ys?|rums?|rhums?|vodkas?|gins?"
         r"|liqueurs?|cidres?|ciders?|cremants?|spirits?|pastis|cotes? du|bordeaux|beaujolais"
         r"|alcoholic beverages|boissons? alcooli\w+|punchs?|sangrias?|proseccos?|cognacs?|aoc|\\w+ ales?|ales?|moulin a vent|minervois)\b"
         r"(?! vinegar)(?<!muscat aoc)"), G.ALCOHOL),
        ((r"plant based|vegetarian|veggie|vegetale?s?\b|vegetaux|vegan|tofu|seitan|coconutmilk"
         r"|\w+ substitutes?\b|substitutes?\b|laits? (?:d )?(?:.?amandes?|.?avoine|soja|riz|coco)"), G.OTHER),
        # A nut or a fruit in the name is not always one to eat.
        (r"dishes with scallops", G.DISH),
        (r"scallops?|(?:noix|coquilles?) (?:de )?(?:la )?(?:saint|st|mer)\b|st\.? jacques", G.FISH),
        (r"noix de (?:joue|boeuf|veau|porc|entrecote)", G.RED_MEAT),
        (r"pom(?:mes?)? (?:de terre )?noisettes?|noisettes? a poeler", G.STARCH),
        (r"(?:chocolate )?(?:almond|hazelnut|cashew|walnut|coconut|oat|rice)s?[- ]based drinks?", G.OTHER),
        (r"(?:light )?(?:\w+ )*soft drinks?|boissons? rafraichissantes?", G.SUGARY_DRINK),
        (r"tuiles? salees?", G.SNACK),
        ((r"financiers?|sables? (?:a|au|aux|coco|choco)\b|^barquettes?$|lulu la barquette"
          r"|barres? (?:amande|noisette|proteinee|energ|choco)\w*|(?:peanut|nut|protein) bars?"
          r"|(?:hazelnut|chestnut|chocolate) spreads?|almond paste|pates? d.amandes?|pralin\w*"
          r"|nougats?|tuiles? (?:aux|d)|boissons? a base de produits laitiers"), G.SWEET),
        (r"shelf stable prepared fruit", G.FRUIT_VEG),
        (r"compotes?|(?:\w+ )?applesauces?", G.FRUIT_VEG),
        (r"yogh?urts?|yaourts?|skyrs?|fromages? blancs?|petits? suisses?|kefir|faisselles?|specialites? laitieres?|danonino|(?:\w+ )?lit de fruits?",
         G.DAIRY),
        (r"biscuits? aperitif|puff pastry appetizers|biscuits aperitifs", G.SNACK),
        (r"pates? (?:brisee|feuilletee|sablee)|tagl?i?atelles? aux oeufs|pates? aux oeufs|(?:dry )?egg pastas?|durum wheat semolinas", G.STARCH),
        ((r"pizzas?\b(?! dough)|sandwich|burgers?\b|quiche|lasagn|ravioli|tortellini|cannelloni"
         r"|cappelletti|girasoli|paella|couscous (?!graine)|couscous$|tabbouleh|taboule|hachis"
         r"|parmentier|cassoulet|moussaka|meals?\b|plats? (?:prepare|cuisine)|soupe?s?\b"
         r"|veloute|gaspacho|gazpacho|nems?\b|samossa|sushi|gratin|risotto|choucroute|quenelle"
         r"|remoulade|celeriac in|piemontaise|surimi|breaded|panee?s?\b|nuggets?|cordons? bleus?"
         r"|fish fingers|croque|tortilla de|omelette|fried rice|croquette|carbonara|\w+ carbonara"
         r"|(?:beef )?cottage pies?|crepes? (?:au )?jambon|fish in sauce|frozen fish in sauce|bun.?s\b|tortelloni|wraps?\b|tartines?\b|(?:instant )?noodles?|nouilles?|repas|tajines?|tarte flambee|flammekueche|mushroom pies?|potato salads?|batonnets? de poisson|vegetable cakes?|pasta salad|salades? (?:de (?:pates|riz|perles)|composee)|blanquettes?|girasoli|pates fraiches (?:farcies|fourrees)"),
         G.DISH),
        ((r"(?:whole )?foies? gras|country style pate|hams?\b|raw cured ham|jambons?\b|lardons?|bacons?\b|saucissons?|saucisses?"
         r"|sausages?|knacks?|knackis?|chorizo|salami|mortadelle|rillettes?|pates? (?:de campagne"
         r"|en croute|de foie)|terrines?\b|charcuterie|boudins?|chipolata|merguez|andouill|coppa"
         r"|pancetta|rosette|chicken breast slices|turkey breast slices|blancs? de (?:poulet|dinde)"
         r"|cured|bon paris|poitrines? (?:demi|1/2) sel|poitrines? fumee"), G.PROCESSED_MEAT),
        ((r"nectars?|sodas?\b|colas?\b|energy drinks?|iced? teas?|the glace|lemonades?|limonades?|carbonated drinks|ginger ale"
         r"|citron+ades?|sirops?\b|(?<!in )(?<!light )syrups?|mate glace|sweetened beverages|fruit based beverages|tonic"
         r"|boissons? (?:aux fruits|gazeuse|energisante)"), G.SUGARY_DRINK),
        (r"juices?\b|jus\b|smoothies?|squeezed|tropicana|granini|multivitamines?", G.JUICE),
        ((r"biscuits?|cookies?|cakes?|gateaux?|chocolat|jams?\b|confitures?|pastr(?:y|ies)\b"
         r"|patisserie|viennoiser|croissants?|brioches?|milk bread|pains? au lait|madeleines?"
         r"|doughnuts?|beignets?|sweet fritters|chouquettes?|cand(?:y|ies)|bonbons?|sucres?\b"
         r"|sugars?\b|honeys?|miels?\b|ice creams?|glaces?\b|sorbets?|desserts?|puddings?"
         r"|mousses?\b|liegeois|cremes? brulee|flans?\b|brownies?|gaufres?|waffles?|crepes?\b"
         r"|petit beurre|gouter|\w+ pies?|cream puff|profiteroles?|ice pops?|tartes?\b|tartelettes?|tartlets?|cereal bars?"
         r"|marshmallow|cocoa|pates? a tartiner|apple turnovers?|chaussons?|caramel|king cakes?"
         r"|galettes? des rois|muffins?|macarons?|meringues?|chewing gum|eclairs?|nutella|snacks sucres"
         r"|spreads? with"), G.SWEET),
        ((r"crisps?\b|chips\b|salty snacks?|puffed salty|crackers?|appetizers|popcorn|pop corn"
         r"|bretzels?|tuc\b|salted peanuts?|cacahuetes? (?:grillees|salees)"), G.SNACK),
        (r"ecrase de pommes? de terre|l ecrase de pomme|fougasses?", G.STARCH),
        (r"(?:mackerel|sardine|salmon|tuna) rillettes|rillettes de (?:maquereau|sardine|saumon)",
         G.OILY_FISH),
        (r"boissons? (?:au )?soja|soy based drinks|\\w+ \\w+ soy based drinks", G.OTHER),
        (r"(?:\w+ )*oils?\b|huiles?", G.FAT),
        ((r"sauces?|ketchup|moutardes?|mustards?|vinaigres?|vinegars?|epices?|spices?|sels?\b"
         r"|salts?\b|condiments?|cornichons?|bouillons?|olives?\b|pestos?|persillade"), G.OTHER),
        ((r"(?:mature )?cheeses?|fromages?|emmental|comte\b|camembert|mozzarella|gruyere|raclette|roquefort"
         r"|bries?\b|parmesan|gouda|(?:young )?goudas?|(?:young )?mimolettes?|beaufort|edam|chevres?\b|brebis|tomme|morbier|munster|saint[- ]nectaire|reblochon|cantal|feta|milks?\b|laits?\b|demi ecreme"), G.DAIRY),
        ((r"butters?\b|beurres?\b|oils?\b|huiles?|margarines?|creams?\b"
         r"|cremes? (?:fraiche|liquide|epaisse|entiere|fluide)s?"), G.FAT),
        (r"waters?\b|eaux?\b|teas?\b|thes?\b|coffees?|cafes?\b|infusions?|herbal", G.DRINK),
        ((r"lentils?|lentilles?|chickpeas?|pois chiches?|haricots? (?:rouges?|blancs?|noirs?)"
         r"|kidney beans?|white beans?|flageolets?|pois casses?|split peas?|legumes? secs?|pulses?"
         r"|houmous|hummus|falafels?|feves?\b|edamame"), G.PULSES),
        (r"noix (?:de )?coco|grated coconut", G.OTHER),
        ((r"(?:whole )?almonds?|amandes?|walnuts?|noix\b|hazelnuts?|noisettes?|cashews?|pistach|pecans?"
         r"|nuts\b|peanuts?|cacahuetes?|pine nuts?"), G.NUTS),
        ((r"(?:smoked )?salmons?|saumons?|sardines?|(?:tinned )?mackerels?|maquereaux?|herrings?"
         r"|harengs?|anchov|anchois|trouts?|truites?"), G.OILY_FISH),
        ((r"tunas?\b|thons?\b|cods?\b|cabillauds?|fish(?:es)?\b|poissons?|colins?\b|merlus?"
         r"|lieu\b|crevettes?|shrimps?|prawns?|moules?\b|mussels?|seafoods?|fruits de mer|crabes?"
         r"|calamars?|hakes?\b"), G.FISH),
        (r"eggs?\b|oeufs?\b", G.EGGS),
        ((r"chickens?|poulets?|turkeys?|dindes?|poultry|volailles?|ducks?\b|canards?|pintades?"
         r"|poulardes?|chapons?|capons?"), G.POULTRY),
        ((r"beefs?\b|boeufs?\b|steaks?|veals?\b|veaux?\b|porks?\b|porcs?\b|lambs?\b|agneaux?"
         r"|viande hachee|roti de"), G.RED_MEAT),
        (r"potato(?:es)?|pommes? de terre|frites|frozen fries|frozen pre fried|fries\b|purees? de pomme",
         G.STARCH),
        # Fruit and vegetable words only count at the start: a strawberry water is not fruit.
        ((rf"(?<!.)(?:{_PLAIN} )*(?:compotes?|(?:\w+ )?applesauces?|applesauces?|vegetables?|legumes?\b|haricots? verts?"
         r"|green beans?|peas?\b|petits pois|carrots?|carottes?|tomato(?:es)?|tomates?|ratatouille"
         r"|sweet corn|corn salad|mais\b|epinards?|spinach|salads?\b|salades?|crudites?|fruits?\b"
         r"|bananas?|bananes?|apples?\b|pommes?\b|poires?\b|pears?\b|peach|peches?\b|fraises?\b"
         r"|strawberr|framboises?|raspberr|myrtilles?|raisins?\b|grapes?|kiwis?|mangues?|mango"
         r"|ananas|pineapples?|abricots?|apricots?|cerises?|oranges?|clementines?|courgettes?"
         r"|brocolis?|champignons?|mushrooms?|avocats?|avocados?|concombres?|poireaux?|choux?\b"
         r"|betteraves?|beetroots?|beets?\b|onions?|oignons?|poelees? (?:de )?leg|celeriac|celeri|poivrons?"
         r"|peppers?\b|pruneaux|champignon mushrooms|puree de)"), G.FRUIT_VEG),
        ((r"wholemeal|whole ?grain|complete?s?\b|flocons? d.avoine|rolled oats?|muesli|quinoa"
         r"|boulgour|bulgur|sarrasin"), G.WHOLEGRAIN),
        ((r"pastas?\b|pates?\b|spaghettis?|penne|coquillettes?|tagliatelles?|torti|linguine|gnocchi"
         r"|gnocchis?|rices?\b|riz\b|breads?\b|breads with|pains?\b|baguettes?|\w+-french-baguette"
         r"|semoules?|semolinas?|farines?|flours?|crispbreads?|biscottes?|toasts?\b|purees?\b"
         r"|doughs?\b|pate a pizza|cereals?\b|cereales?|corn flakes|wheat"), G.STARCH),
    )
]


_SWEETENED = re.compile(r"sweetener|edulcor|artificially sweetened")
_LIGHT = re.compile(r"\b(?:zero|light|diet|max)\b|\bsans sucres?\b|sugar[ -]?free")
_NOT_A_SODA = re.compile(
    r"\b(?:teas?|thes?|coffees?|cafes?|infusions?|tisanes?|chicoree|eaux?|waters?|laits?|milk|soja|soy"
    r"|amandes?|almond|avoine|oat|bieres?|beers?|alcool|alcohol)\b(?!.*\b(?:glacee?s?|iced?)\b)")


def is_light_drink(name: str) -> bool:
    """A soda or iced tea sweetened without sugar. The French food guide counts it with the sugary
    drinks: it keeps the taste for sweet things."""
    text = normalize(name)
    return bool(_SWEETENED.search(text) or _LIGHT.search(text) and not _NOT_A_SODA.search(text))


# The nut is only a flavour, a filling or a topping.
_NUT_FLAVOUR = re.compile(
    r"\bgout\b|saveur|\baux (?:\w+ )?(?:noix|amandes|noisettes)|\bpains?\b|\bbreads?\b|cappuc"
    r"|croquante?s? |cancoillotte|canistrelli|clusters|cruesli|muesli|\btart|mochi|\bcremes?\b|rondele"
    r"|\bbroyes?\b|snacking|\bpq\b|enrobees?|caramel|granola|choco|biscuit"
)


def classify_packaged(
    category: str | None, name: str, sugars: Decimal | None = None, pnns: str | None = None
) -> FoodGroup | None:
    """The group of a packaged product: Open Food Facts' own food group when it has one,
    else the first pattern that matches its category, else its name."""
    group = None
    text = normalize(f"{category or ''} {name}")
    if pnns:
        key = normalize(pnns).replace("-", " ").replace("one dish", "one-dish").replace("plant based", "plant based")
        group = _PNNS.get(key)
        if key == "cereals" or key == "bread":
            group = G.WHOLEGRAIN if _WHOLE.search(text) else G.STARCH
        elif key == "meat":
            group = G.POULTRY if _POULTRY.search(text) else G.RED_MEAT
        elif key == "fish and seafood":
            group = G.OILY_FISH if _OILY.search(text) else G.FISH
        elif key == "nuts":
            group = G.SNACK if _SALTED.search(text) and not _NOT_SALTED.search(text) else G.NUTS
    if group is None:
        for source in (category, name):
            t = re.sub(r"\b[a-z]{2}:", "", normalize(source or "")).replace("-", " ")
            group = next(
                (g for p, g in _PACKAGED
                 if t and p.search(t) and not (g is G.NUTS and _NUT_FLAVOUR.search(text))),
                None,
            )
            if group is not None:
                break
    if "beverage" in (category or "").lower() and group in (None, G.FRUIT_VEG):
        group = G.SUGARY_DRINK
    if group is G.FISH and _OILY.search(text):
        return G.OILY_FISH
    if sugars is not None and (
        (group is G.FRUIT_VEG and sugars > 20 and not _DRIED.search(text))
        or (group in (G.STARCH, G.WHOLEGRAIN) and sugars > 15)
    ):
        return G.SWEET  # a raspberry pastry, a filled cereal
    if group in (G.STARCH, G.WHOLEGRAIN):
        return G.WHOLEGRAIN if _WHOLE.search(text) else G.STARCH
    zero = sugars is None and re.search(r"\bzero\b|\bsans sucres?\b|sugar.free", text)
    if group is G.SUGARY_DRINK and (zero or not _sugary(sugars)):
        return G.DRINK
    if group is G.DRINK and sugars is not None and sugars > 1 and "alcohol" not in text:
        return G.SUGARY_DRINK
    if group is G.NUTS and _SALTED.search(text) and not _NOT_SALTED.search(text):
        return G.SNACK
    return group


# --- milk sugar ----------------------------------------------------------------------------

_NO_MILK = frozenset({
    G.FRUIT_VEG, G.PULSES, G.NUTS, G.WHOLEGRAIN, G.STARCH, G.OILY_FISH, G.FISH, G.POULTRY,
    G.RED_MEAT, G.EGGS, G.JUICE, G.ALCOHOL,
})
# shortcut: the most lactose + galactose a food of the kind can hold, g per 100 g. Milk and
# yogurt hold 3-6; milk chocolate and ice cream up to about 10.
_MAX_MILK_SUGAR = Decimal(6)
_MAX_MILK_SUGAR_SWEET = Decimal(12)
# Milk powder, condensed milk and whey hold up to 50 or 70: not measured, the share is unknown.
_DRY = re.compile(
    r"\bpoudre|\bpowder|\bdried\b|deshydrat|lyophilis|concentr|condens|confiture de lait|dulce de leche"
    r"|lactoserum|\bwhey")
_MILK_WORD = re.compile(r"\bmilk|\blaits?\b|\blacte|lactoserum|\bwhey|dulce de leche")


def milk_sugar(group: FoodGroup | None, name: str = "") -> Range:
    """Grams of lactose + galactose per 100 g a food may hold when they are not measured."""
    if group in _NO_MILK:
        return Range.point(ZERO)
    if group in (G.DRINK, G.SUGARY_DRINK) and not _MILKY.search(normalize(name)):
        return Range.point(ZERO)
    text = normalize(name)
    if _DRY.search(text) and (group is G.DAIRY or _MILK_WORD.search(text)):
        return Range(ZERO, None)
    return Range(ZERO, _MAX_MILK_SUGAR_SWEET if group is G.SWEET else _MAX_MILK_SUGAR)


def countable_sugars(sugars: Range, amount: Range, milk_per_100: Range) -> Range:
    """The sugars that count towards the ANSES limit: ``sugars`` (of the whole portion) minus
    the lactose and galactose that ``amount`` grams can hold. Never below 0, and never above
    the recorded sugars."""
    most = None if milk_per_100.upper is None or amount.upper is None else (
        milk_per_100.upper * amount.upper / 100)
    least = milk_per_100.lower * amount.lower / 100
    lower = ZERO if most is None else max(ZERO, sugars.lower - most)
    upper = None if sugars.upper is None else max(lower, sugars.upper - least)
    return Range(lower, upper)
