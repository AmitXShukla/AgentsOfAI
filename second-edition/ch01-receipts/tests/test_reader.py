import base64
import io
import json

import pytest
from PIL import Image

import reader

GOOD = {"shop": "Tin Cup Coffee", "day": "2026-03-10", "currency": "USD", "subtotal": 11.25, "tax": 1.21,
        "tip": None, "total": 12.46, "bought": "coffee", "category": "Meals"}


def test_photo_and_form_reach_the_model(ollama, receipts):
    ollama.answers = [json.dumps(GOOD)]
    receipt = reader.read_receipt(receipts / "IMG_2103.jpg")
    assert receipt.total == 12.46 and str(receipt.day) == "2026-03-10"
    asked = ollama.asked[0]
    assert asked["model"] == reader.SMALL
    assert asked["think"] is False
    assert asked["options"]["temperature"] == 0
    assert set(asked["format"]["required"]) == set(GOOD)
    picture = Image.open(io.BytesIO(base64.b64decode(asked["messages"][0]["images"][0])))
    assert max(picture.size) == 1200


def test_extra_words_around_the_json(ollama, receipts):
    ollama.answers = ["Here it is:\n```json\n" + json.dumps(GOOD) + "\n```\nC:/some/path user>"]
    assert reader.read_receipt(receipts / "IMG_2103.jpg").shop == "Tin Cup Coffee"


def test_bad_answers_become_none():
    assert reader.to_receipt("I see a receipt.") is None
    assert reader.to_receipt('{"shop": "Tin Cup') is None
    assert reader.to_receipt(json.dumps({**GOOD, "day": "10th of March"})) is None
    assert reader.to_receipt(json.dumps({**GOOD, "category": "Fun"})) is None


def test_sideways_phone_photo_is_turned(tmp_path):
    photo = Image.new("RGB", (400, 200), "white")
    exif = Image.Exif()
    exif[274] = 6                                   # "hold the phone upright"
    photo.save(tmp_path / "phone.jpg", exif=exif)
    turned = Image.open(io.BytesIO(base64.b64decode(reader.open_photo(tmp_path / "phone.jpg"))))
    assert turned.size == (200, 400)


def test_iphone_photo_opens(tmp_path):
    Image.new("RGB", (300, 400), "white").save(tmp_path / "photo.heic")
    assert reader.open_photo(tmp_path / "photo.heic")


def test_clear_messages_when_the_model_is_missing(ollama, monkeypatch):
    client = reader.ollama.Client()                     # looks at OLLAMA_HOST again
    monkeypatch.setattr(reader.ollama, "list", client.list)
    with pytest.raises(SystemExit, match="ollama pull"):
        reader.check_model(reader.SMALL)
    ollama.models = [reader.SMALL]
    reader.check_model(reader.SMALL)
    monkeypatch.setattr(reader.ollama, "list", reader.ollama.Client("http://127.0.0.1:9").list)
    with pytest.raises(SystemExit, match="not running"):
        reader.check_model(reader.SMALL)
