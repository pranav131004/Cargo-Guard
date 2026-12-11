"""
Compare a shipment invoice with what the models saw in the X-ray scan.

Pure function: no database, no model calls. It never changes the risk
score or the verdict; it is extra information for the officer.

Detectors: YOLO (Model 1, knives and scissors) and, when switched on,
CARGO_MODEL (Model 2, general cargo items such as phones and laptops).

Wording rules:
- MATCHED only when a detector saw that category at or above its threshold.
- An item YOLO cannot recognise (laptop, clothes, phone, machinery...)
  is NEEDS_VERIFICATION, never "missing".
- An item YOLO can recognise but did not see is also NEEDS_VERIFICATION:
  it may be hidden, overlapped or packed in a way the model was not
  trained on. Not seeing it is not proof it is absent.
- UNDECLARED only for an above-threshold YOLO detection whose category
  is not on the invoice.
- Quantity: the X-ray can only show "at least N". Fewer seen than
  declared is never a discrepancy; more seen than declared is.
- Weight: compared only between documents (invoice lines vs the
  shipment's declared weight). Weight is never estimated from the image.
"""
from collections import defaultdict
from typing import Dict, Iterable, List, Optional

from app.schemas.invoice import (
    WEIGHT_UNITS_TO_KG,
    ComparisonSummary,
    DetectedItem,
    Discrepancy,
    InvoiceComparisonOut,
    InvoiceIn,
    LineResult,
    UndeclaredResult,
)
from app.services.item_categories import CATEGORY_SYNONYMS, canonical_category, checkable_categories

EXPERIMENTAL_SOURCES = {"OPEN_VOCAB"}
# Trained detectors: their above-threshold boxes can confirm a line
# (MATCHED) or flag an undeclared item.
DETECTOR_SOURCES = {"YOLO", "CARGO_MODEL"}


def _who(items: List[DetectedItem]) -> str:
    """'YOLO', 'Model 2 (<name>)' or both, for officer-facing text."""
    names = []
    if any(i.source == "YOLO" for i in items):
        names.append("YOLO")
    cargo = [i for i in items if i.source == "CARGO_MODEL"]
    if cargo:
        names.append(f"Model 2 ({cargo[0].model})")
    return " and ".join(names) or "A detector"


def _weight_kg(weight: Optional[float], unit: Optional[str]) -> Optional[float]:
    if weight is None:
        return None
    factor = WEIGHT_UNITS_TO_KG.get((unit or "kg").strip().lower())
    return None if factor is None else weight * factor


def _category(item) -> Optional[str]:
    """Category from the item's name; if that is unknown, from its description."""
    return canonical_category(item.label) or canonical_category(item.description)


def compare_invoice(
    invoice: InvoiceIn,
    detected: List[DetectedItem],
    detection_sources: List[str],
    declared_weight_kg: Optional[float] = None,
    weight_tolerance: float = 0.10,
    extra_checkable: Optional[Iterable[str]] = None,
) -> InvoiceComparisonOut:
    """
    extra_checkable: categories a detector can see that are not fixed in
    item_categories.CHECKABLE_BY_SOURCE (Model 2's categories, read from
    its weights' class names).
    """
    sources = list(dict.fromkeys(detection_sources))
    model2_categories = sorted(set(extra_checkable or []))
    checkable = checkable_categories(sources) | set(model2_categories)

    strong = [d for d in detected if d.above_threshold and d.source != "CLIP_SCENE"]
    low = [d for d in detected if not d.above_threshold]
    scene_hints = [d for d in detected if d.source == "CLIP_SCENE" and d.above_threshold]

    by_cat_yolo: Dict[str, List[DetectedItem]] = defaultdict(list)
    by_cat_exp: Dict[str, List[DetectedItem]] = defaultdict(list)
    for d in strong:
        if not d.canonical_name:
            continue
        if d.source in DETECTOR_SOURCES:
            by_cat_yolo[d.canonical_name].append(d)
        elif d.source in EXPERIMENTAL_SOURCES:
            by_cat_exp[d.canonical_name].append(d)
    low_by_cat: Dict[str, List[DetectedItem]] = defaultdict(list)
    for d in low:
        if d.canonical_name:
            low_by_cat[d.canonical_name].append(d)

    lines: List[LineResult] = []
    declared_cats = set()
    for item in invoice.items:
        label = item.label
        cat = _category(item)
        if cat:
            declared_cats.add(cat)
        base = dict(item=label, canonical_name=cat, quantity=item.quantity)

        if cat and by_cat_yolo.get(cat):
            seen = by_cat_yolo[cat]
            classes = ", ".join(sorted({s.name for s in seen}))
            by_yolo = any(s.source == "YOLO" for s in seen)
            lines.append(LineResult(
                **base, status="MATCHED",
                reason_code="DETECTED_BY_YOLO" if by_yolo else "DETECTED_BY_CARGO_MODEL",
                reason=f"{_who(seen)} saw {len(seen)} object(s) of this kind ({classes}).",
                evidence=seen, seen_count=len(seen),
            ))
        elif cat and by_cat_exp.get(cat):
            seen = by_cat_exp[cat]
            lines.append(LineResult(
                **base, status="POSSIBLE_MATCH", reason_code="DETECTED_BY_EXPERIMENTAL_MODEL",
                reason="Only an experimental model (not validated on cargo X-ray) "
                       "suggests this item. An officer should confirm it.",
                evidence=seen, seen_count=len(seen),
            ))
        elif cat and low_by_cat.get(cat):
            lines.append(LineResult(
                **base, status="NEEDS_VERIFICATION", reason_code="ONLY_LOW_CONFIDENCE_DETECTION",
                reason="Something like this was seen, but only with low confidence. "
                       "Please check the image or inspect the goods.",
                evidence=low_by_cat[cat], seen_count=0,
            ))
        elif cat and cat in checkable:
            lines.append(LineResult(
                **base, status="NEEDS_VERIFICATION", reason_code="NOT_DETECTED",
                reason="The model can recognise this kind of item but did not see it. "
                       "It may be hidden, overlapped or packed differently. "
                       "This does not mean it is missing.",
                seen_count=0,
            ))
        elif cat:
            lines.append(LineResult(
                **base, status="NEEDS_VERIFICATION", reason_code="NO_MODEL_FOR_CATEGORY",
                reason=f"The current model cannot recognise '{cat}' in X-ray images, "
                       "so it cannot be confirmed from the scan. This does not mean it is missing.",
            ))
        else:
            lines.append(LineResult(
                **base, status="NEEDS_VERIFICATION", reason_code="UNKNOWN_CATEGORY",
                reason="This item is not in the known item list, so it cannot be "
                       "checked against the scan. This does not mean it is missing.",
            ))

    # Seen in the scan but not on the invoice
    undeclared: List[UndeclaredResult] = []
    for d in strong:
        if d.canonical_name and d.canonical_name in declared_cats:
            continue
        if d.source in DETECTOR_SOURCES:
            undeclared.append(UndeclaredResult(
                detected=d, status="UNDECLARED",
                reason=f"{_who([d])} saw {d.name} (confidence {d.confidence:.2f}) "
                       "but the invoice does not declare this kind of item.",
            ))
        elif d.source in EXPERIMENTAL_SOURCES:
            undeclared.append(UndeclaredResult(
                detected=d, status="POSSIBLE_UNDECLARED",
                reason=f"An experimental model suggests '{d.name}', which is not on "
                       "the invoice. Needs an officer to confirm.",
            ))

    # Quantity: only "more seen than declared" is a discrepancy
    discrepancies: List[Discrepancy] = []
    qty_by_cat: Dict[str, float] = defaultdict(float)
    qty_complete: Dict[str, bool] = defaultdict(lambda: True)
    for item in invoice.items:
        cat = _category(item)
        if not cat:
            continue
        if item.quantity is None:
            qty_complete[cat] = False
        else:
            qty_by_cat[cat] += item.quantity
    for cat, seen in by_cat_yolo.items():
        if cat in qty_by_cat and qty_complete[cat] and len(seen) > qty_by_cat[cat]:
            discrepancies.append(Discrepancy(
                kind="quantity", item=cat, declared=qty_by_cat[cat], observed=len(seen),
                message=f"Invoice declares {qty_by_cat[cat]:g} {cat} item(s) but {_who(seen)} "
                        f"saw at least {len(seen)}.",
            ))

    # Weight: invoice lines vs shipment declaration (documents only)
    notes: List[str] = []
    line_weights = [_weight_kg(i.weight, i.weight_unit_or_default) for i in invoice.items]
    if invoice.items and declared_weight_kg and all(w is not None for w in line_weights):
        total = sum(line_weights)
        declared = float(declared_weight_kg)
        if declared > 0 and abs(total - declared) / declared > weight_tolerance:
            discrepancies.append(Discrepancy(
                kind="weight", declared=round(declared, 3), observed=round(total, 3),
                message=f"Invoice lines add up to {total:.2f} kg but the shipment declares "
                        f"{declared:.2f} kg (more than {weight_tolerance:.0%} apart). "
                        "This compares documents only, not the X-ray.",
            ))
    elif invoice.items and declared_weight_kg:
        notes.append("Weight not compared: not every invoice line has a usable weight.")

    if not invoice.items:
        notes.append("The invoice has no items, so every confirmed detection is undeclared.")
    if not detected:
        notes.append("The scan has no detections from any model.")
    for h in scene_hints:
        notes.append(
            f"Scene hint from {h.model}: image looks similar to '{h.name}' "
            f"(similarity {h.similarity:.2f}). Not a detection; not used for matching."
        )
    if "CARGO_MODEL" in sources:
        notes.append(
            "YOLO (Model 1) recognises 5 kinds of knives and scissors. Model 2 "
            f"recognises: {', '.join(model2_categories) or 'nothing usable'}. "
            "Other goods are marked NEEDS_VERIFICATION, never missing."
        )
    else:
        notes.append(
            "Phase 1 uses only the YOLO model, which recognises 5 kinds of knives and "
            "scissors. Other goods are marked NEEDS_VERIFICATION, never missing."
        )

    summary = ComparisonSummary(
        matched=sum(l.status == "MATCHED" for l in lines),
        possible_match=sum(l.status == "POSSIBLE_MATCH" for l in lines),
        needs_verification=sum(l.status == "NEEDS_VERIFICATION" for l in lines),
        undeclared=sum(u.status == "UNDECLARED" for u in undeclared),
        possible_undeclared=sum(u.status == "POSSIBLE_UNDECLARED" for u in undeclared),
        discrepancies=len(discrepancies),
    )
    parts = [f"{summary.matched} matched", f"{summary.needs_verification} need verification"]
    if summary.possible_match:
        parts.append(f"{summary.possible_match} possible match")
    parts.append(f"{summary.undeclared} undeclared")
    if summary.possible_undeclared:
        parts.append(f"{summary.possible_undeclared} possibly undeclared")
    parts.append(f"{summary.discrepancies} discrepancies")
    summary.text = ", ".join(parts) + "."

    return InvoiceComparisonOut(
        status="success",
        invoice_number=invoice.invoice_number,
        detection_sources=sources,
        lines=lines,
        undeclared=undeclared,
        low_confidence=low,
        discrepancies=discrepancies,
        summary=summary,
        notes=notes,
    )


def known_categories() -> List[str]:
    return sorted(CATEGORY_SYNONYMS)
