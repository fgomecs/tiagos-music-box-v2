"""
learn_data.py - content for the Learn activities (no pygame here, so the voice/picture
download scripts can import it too).

PACKS: ready-made picture-card sets. Pictures are real photos fetched once on the Pi from
Wikipedia (v2/get_cards.py) - the page's main photo, with its source saved for credit.
CYCLES: life cycles for the "In order" activity (drawn, no download needed).
"""

LETTERS = {
    "en": list("abcdefghijklmnopqrstuvwxyz"),
    "es": list("abcdefghijklmnñopqrstuvwxyz"),
}
WORDS = {
    "en": dict(a="apple", b="ball", c="crab", d="dolphin", e="egg", f="fish", g="goat", h="hammer", i="igloo",
               j="jellyfish", k="kite", l="ladybug", m="moon", n="nest", o="octopus", p="penguin", q="queen",
               r="rain", s="snail", t="turtle", u="umbrella", v="van", w="whale", x="fox", y="yellow", z="zebra"),
    "es": dict(a="araña", b="ballena", c="cangrejo", d="delfín", e="estrella", f="flor", g="grúa", h="hormiga",
               i="isla", j="jirafa", k="kiwi", l="luna", m="mariposa", n="nube", ñ="ñandú", o="oso",
               p="pulpo", q="queso", r="ratón", s="sol", t="tortuga", u="uva", v="vaca", w="wafle",
               x="xilófono", y="yoyo", z="zapato"),
}

# (Wikipedia article for the photo, English word, Spanish word)
PACKS = {
    "sea": {"en": "Sea animals", "es": "Animales del mar", "items": [
        ("Octopus", "octopus", "pulpo"), ("Humpback_whale", "whale", "ballena"),
        ("Common_bottlenose_dolphin", "dolphin", "delfín"), ("Whale_shark", "shark", "tiburón"),
        ("Green_sea_turtle", "sea turtle", "tortuga marina"), ("Jellyfish", "jellyfish", "medusa"),
        ("Starfish", "starfish", "estrella de mar"), ("Crab", "crab", "cangrejo"),
        ("Seahorse", "seahorse", "caballito de mar"), ("Amphiprion_ocellaris", "clownfish", "pez payaso"),
        ("Harbor_seal", "seal", "foca"), ("Emperor_penguin", "penguin", "pingüino"),
    ]},
    "bugs": {"en": "Bugs", "es": "Bichos", "items": [
        ("Coccinella_septempunctata", "ladybug", "mariquita"), ("Monarch_butterfly", "butterfly", "mariposa"),
        ("Ant", "ant", "hormiga"), ("Western_honey_bee", "bee", "abeja"),
        ("Caterpillar", "caterpillar", "oruga"), ("Grasshopper", "grasshopper", "saltamontes"),
        ("Dragonfly", "dragonfly", "libélula"), ("Beetle", "beetle", "escarabajo"),
        ("Spider", "spider", "araña"), ("Snail", "snail", "caracol"),
        ("Firefly", "firefly", "luciérnaga"), ("Mantis", "praying mantis", "mantis"),
    ]},
    "build": {"en": "Building", "es": "Construir", "items": [
        ("Hammer", "hammer", "martillo"), ("Screwdriver", "screwdriver", "destornillador"),
        ("Saw", "saw", "serrucho"), ("Wrench", "wrench", "llave"),
        ("Excavator", "excavator", "excavadora"), ("Bulldozer", "bulldozer", "buldócer"),
        ("Crane_(machine)", "crane", "grúa"), ("Dump_truck", "dump truck", "volquete"),
        ("Concrete_mixer", "cement mixer", "mezcladora"), ("Brick", "brick", "ladrillo"),
        ("Ladder", "ladder", "escalera"), ("Tape_measure", "tape measure", "cinta métrica"),
    ]},
}

# life cycles: stage keys are drawn in learn.py; words for each stage
CYCLES = {
    "plant": {"short": ("Plant", "Planta"), "en": "How a plant grows", "es": "Cómo crece una planta",
              "stages": [("seed", "seed", "semilla"), ("sprout", "sprout", "brote"),
                         ("plant", "plant", "planta"), ("flower", "flower", "flor")]},
    "butterfly": {"short": ("Butterfly", "Mariposa"), "en": "Butterfly", "es": "Mariposa",
                  "stages": [("bfegg", "egg", "huevo"), ("caterpillar", "caterpillar", "oruga"),
                             ("chrysalis", "chrysalis", "crisálida"), ("butterfly", "butterfly", "mariposa")]},
    "turtle": {"short": ("Sea turtle", "Tortuga"), "en": "Sea turtle", "es": "Tortuga marina",
               "stages": [("tegg", "eggs in the sand", "huevos en la arena"), ("hatchling", "hatchling", "tortuguita"),
                          ("juvenile", "young turtle", "tortuga joven"), ("adult", "big turtle", "tortuga grande")]},
    "frog": {"short": ("Frog", "Rana"), "en": "Frog", "es": "Rana",
             "stages": [("frogspawn", "eggs", "huevos"), ("tadpole", "tadpole", "renacuajo"),
                        ("froglet", "froglet", "ranita"), ("frog", "frog", "rana")]},
}


def phrases():
    """Every sentence the box may say, per language (used to pre-record the voice)."""
    out = {"en": set(), "es": set()}
    for lang in ("en", "es"):
        for ch in LETTERS[lang]:
            out[lang].add(letter_phrase(ch, lang))
        for p in PACKS.values():
            out[lang].add(p[lang])
            for _, en, es in p["items"]:
                out[lang].add(en if lang == "en" else es)
        for c in CYCLES.values():
            out[lang].add(c[lang])
            for _, en, es in c["stages"]:
                out[lang].add(en if lang == "en" else es)
            out[lang].add(cycle_phrase(c, lang))
    return out


def letter_phrase(ch, lang):
    return f"{ch.upper()}. {WORDS[lang].get(ch, '')}."


def cycle_phrase(cycle, lang):
    words = [en if lang == "en" else es for _, en, es in cycle["stages"]]
    return ", ".join(words) + "."


def slug(text):
    import hashlib
    keep = "".join(c if c.isalnum() else "_" for c in text.lower())[:40]
    return f"{keep}_{hashlib.md5(text.encode()).hexdigest()[:6]}"
