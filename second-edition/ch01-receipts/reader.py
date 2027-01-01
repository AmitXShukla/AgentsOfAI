"""Reads one receipt photo with a model that runs on your own computer."""
import base64
import io
import json
from datetime import date
from typing import Literal

import ollama
from langchain_ollama import ChatOllama
from PIL import Image, ImageOps
from pillow_heif import register_heif_opener
from pydantic import BaseModel, ValidationError

register_heif_opener()                  # iPhone photos are often .heic files

SMALL = "qwen3.5:4b-q4_K_M"             # a download of about 3.3 GB
LARGE = "qwen3.5:9b-q4_K_M"             # a download of about 6.6 GB


class Receipt(BaseModel):
    shop: str
    day: date | None
    currency: str
    subtotal: float | None
    tax: float | None
    tip: float | None
    total: float | None
    bought: str
    category: Literal["Travel", "Hotel", "Meals", "Office", "Other"]


QUESTION = """Read this receipt. Answer only with JSON, with these fields:
shop: the name of the shop
day: the date, written as YYYY-MM-DD. In the USA, 03/09/2026 is March 9
currency: three letters, such as USD or CAD
subtotal, tax, tip: the amounts, or null if they are not there. Service is a tip
total: what was paid in the end, with the tip. Not the cash, not the change
bought: what was bought, in a few words
category: Travel, Hotel, Meals, Office or Other
If you cannot read something, write null. Do not guess."""


def check_model(model):
    """Stop early, with a clear message, if the model is not there."""
    try:
        here = {found.model for found in ollama.list().models}
    except ConnectionError:
        raise SystemExit("Ollama is not running. Open the Ollama app, then try again.") from None
    if model not in here:
        raise SystemExit(f"This model is not on your computer yet. Run: ollama pull {model}")


def open_photo(path, closer=False):
    """Turn the photo the right way up, make it smaller, and pack it as text."""
    photo = ImageOps.exif_transpose(Image.open(path)).convert("RGB")
    if closer:                          # the second look: stronger contrast, more dots
        photo = ImageOps.autocontrast(ImageOps.grayscale(photo), cutoff=2).convert("RGB")
    size = 1800 if closer else 1200
    photo.thumbnail((size, size))
    packed = io.BytesIO()
    photo.save(packed, "JPEG", quality=90)
    return base64.b64encode(packed.getvalue()).decode()


def to_receipt(text):
    """Find the first { ... } in the answer, and check it against our form."""
    try:
        found, _ = json.JSONDecoder().raw_decode(text[text.index("{"):])
        return Receipt.model_validate(found)
    except (ValueError, ValidationError):
        return None                     # an honest "I could not read it"


def read_receipt(path, closer=False, model=SMALL):
    reader = ChatOllama(model=model, temperature=0, reasoning=False,
                        num_ctx=8192, num_predict=500,
                        format=Receipt.model_json_schema())
    answer = reader.invoke([{"role": "user", "content": [
        {"type": "text", "text": QUESTION},
        {"type": "image", "base64": open_photo(path, closer), "mime_type": "image/jpeg"},
    ]}])
    return to_receipt(answer.content)


if __name__ == "__main__":
    import sys

    check_model(SMALL)
    print(read_receipt(sys.argv[1]))
