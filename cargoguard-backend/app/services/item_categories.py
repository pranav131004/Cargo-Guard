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
    # Known categories that NO current model can see (Phase 1)
    "laptop": ["laptop", "laptops", "notebook computer", "notebook computers", "macbook"],
    "phone": ["phone", "phones", "mobile", "mobiles", "mobile phone", "mobile phones",
              "smartphone", "smartphones", "cell phone", "cellphone", "handset", "handsets"],
    "clothing": ["clothes", "clothing", "garment", "garments", "apparel", "shirt", "shirts",
                 "t-shirt", "t-shirts", "tshirt", "tshirts", "tee", "tees", "polo", "polos",
                 "hoodie", "hoodies", "sweater", "sweaters", "socks", "trousers", "pants", "jeans", "dress", "dresses", "textile",
                 "textiles", "jacket", "jackets"],
    "machinery": ["machinery", "machine", "machines", "machine part", "machine parts",
                  "engine", "engines", "pump", "pumps", "gearbox", "motor", "motors"],
    "electronics": ["electronics", "electronic", "tablet", "tablets", "camera", "cameras",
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


def checkable_categories(sources: List[str]) -> Set[str]:
    out: Set[str] = set()
    for s in sources:
        out |= CHECKABLE_BY_SOURCE.get(s, set())
    return out
