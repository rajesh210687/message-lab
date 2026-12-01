"""Fixed-text slots: code adds these word for word; the model never writes them."""
import json
from pathlib import Path

from schemas import Message, Sentence

ROOT = Path(__file__).resolve().parent.parent
_label = json.loads((ROOT / "data" / "label.json").read_text())

PRODUCT_LINE = (f"{_label['product']} ({_label['generic_name']}) {_label['strength']}, "
                f"{_label['form']}.")
DOSING_LINE = _label["dosing"]
SAFETY_TEXT = (ROOT / "data" / "safety.txt").read_text().strip()

FIXED_TEXTS = {PRODUCT_LINE, DOSING_LINE, SAFETY_TEXT}


def add_fixed_text(message: Message) -> Message:
    """Return a copy with product line first, then dosing and safety text last.

    Idempotent: any existing fixed sentence is removed first, so each appears once.
    """
    writer = [s for s in message.sentences if s.text not in FIXED_TEXTS]
    sentences = ([Sentence(text=PRODUCT_LINE)] + writer +
                 [Sentence(text=DOSING_LINE), Sentence(text=SAFETY_TEXT)])
    return message.model_copy(update={"sentences": sentences})
