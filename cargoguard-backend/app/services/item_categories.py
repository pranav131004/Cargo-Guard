"""
Shared item names used to compare invoice lines with what the models see.

Invoice text ("Kitchen knives", "Mobile phones") and model labels
("Folding_Knife") are both turned into one canonical category ("knife",
"phone"). Only categories some model can actually see are checkable.
"""
import re
from typing import Dict, List, Optional, Set

# canonical category -> words / phrases that mean it (lower case)
CATEGORY_SYNONYMS: Dict[str, List[str]] = {
    # Categories the current YOLO model (OPIXray, 5 classes) can see
    "knife": [
        "knife", "knives", "blade", "blades", "cutter", "cutters", "box cutter",
        "dagger", "machete", "multi-tool", "multitool", "multi tool",
        "folding knife", "pocket knife", "utility knife", "straight knife",
        "kitchen knife", "kitchen knives", "cutlery knife",
    ],
    "scissors": ["scissor", "scissors", "shears"],
    # Other known categories. laptop and phone can be seen by Model 2
    # when it is switched on; the rest by no model yet.
    "laptop": ["laptop", "laptops", "notebook computer", "notebook computers", "macbook"],
    "phone": ["phone", "phones", "mobile", "mobiles", "mobile phone", "mobile phones",
              "smartphone", "smartphones", "cell phone", "cellphone", "handset", "handsets"],
    "clothing": ["clothes", "clothing", "garment", "garments", "apparel", "shirt", "shirts",
                 "t-shirt", "t-shirts", "tshirt", "tshirts", "tee", "tees", "polo", "polos",
                 "hoodie", "hoodies", "sweater", "sweaters", "socks", "trousers", "pants", "jeans", "dress", "dresses", "textile",
                 "textiles", "jacket", "jackets"],
    "machinery": ["machinery", "machine", "machines", "machine part", "machine parts",
                  "engine", "engines", "pump", "pumps", "gearbox", "motor", "motors"],
    # Categories Model 2 (general cargo items) can see, when it is switched on
    "tablet": ["tablet", "tablets", "ipad", "ipads", "tablet computer", "tablet computers"],
    "powerbank": ["power bank", "power banks", "powerbank", "powerbanks",
                  "portable charger", "portable chargers", "battery pack", "battery packs"],
    "liquid": ["liquid", "liquids", "bottle", "bottles", "bottled water", "water bottle",
               "water bottles", "mineral water", "beverage", "beverages", "drink", "drinks",
               "juice", "liquid container", "liquid containers"],
    "lighter": ["lighter", "lighters", "cigarette lighter", "cigarette lighters"],
    "cosmetics": ["cosmetic", "cosmetics", "perfume", "perfumes", "lotion", "lotions",
                  "shampoo", "makeup", "make-up"],
    "electronics": ["electronics", "electronic", "camera", "cameras",
                    "television", "tv", "monitor", "monitors", "charger", "chargers"],
    "footwear": ["shoe", "shoes", "footwear", "boot", "boots", "sandal", "sandals"],
    "books": ["book", "books", "paper", "printed matter"],
    "toys": ["toy", "toys"],
    "food": ["food", "rice", "spices", "tea", "coffee", "snacks"],
    "tools": ["hand tool", "hand tools", "spanner", "wrench", "hammer", "screwdriver", "pliers"],
}

# Which canonical categories each detection source can actually check.
CHECKABLE_BY_SOURCE: Dict[str, Set[str]] = {
    "YOLO": {"knife", "scissors"},
}

# Model 2 class names that the synonym list cannot read by itself.
# Model 2 is LDXray (Mobile_Phone, Liquid_Container, Nonmetallic_Lighter...).
# The po1 / po2 / water entries are kept so older HiXray-style weights still
# map (HiXray calls portable chargers PO1 / PO2). Keys are normalised:
# lower case, letters and digits only.
CARGO_CLASS_TO_CATEGORY: Dict[str, str] = {
    "po1": "powerbank",
    "po2": "powerbank",
    "portablecharger1": "powerbank",
    "portablecharger2": "powerbank",
    "water": "liquid",
    "nonmetalliclighter": "lighter",
    "mobilephone": "phone",
    "liquidcontainer": "liquid",
}


# YOLO (OPIXray) class -> canonical category
YOLO_CLASS_TO_CATEGORY: Dict[str, str] = {
    "Folding_Knife": "knife",
    "Multi-tool_Knife": "knife",
    "Straight_Knife": "knife",
    "Utility_Knife": "knife",
    "Scissor": "scissors",
}


def _normalize(text: str) -> str:
    text = text.lower().replace("_", " ")
    text = re.sub(r"[^a-z0-9\- ]+", " ", text)
    return re.sub(r"\s+", " ", text).strip()


# longest phrases first, so "box cutter" wins over "box"
_PHRASES = sorted(
    ((p, cat) for cat, phrases in CATEGORY_SYNONYMS.items() for p in phrases),
    key=lambda pc: len(pc[0]),
    reverse=True,
)


def canonical_category(text: Optional[str]) -> Optional[str]:
    """Return the canonical category for free text, or None if unknown."""
    if not text:
        return None
    if text in YOLO_CLASS_TO_CATEGORY:
        return YOLO_CLASS_TO_CATEGORY[text]
    norm = f" {_normalize(text)} "
    for phrase, cat in _PHRASES:
        if f" {phrase} " in norm:
            return cat
    return None


def cargo_class_category(class_name: Optional[str]) -> Optional[str]:
    """Canonical category for a Model 2 class name (e.g. "PO1" -> "powerbank")."""
    if not class_name:
        return None
    key = "".join(ch for ch in str(class_name).lower() if ch.isalnum())
    return CARGO_CLASS_TO_CATEGORY.get(key) or canonical_category(str(class_name))


def checkable_categories(sources: List[str]) -> Set[str]:
    out: Set[str] = set()
    for s in sources:
        out |= CHECKABLE_BY_SOURCE.get(s, set())
    return out
