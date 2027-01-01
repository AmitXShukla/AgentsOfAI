from datetime import date

from checks import problems, same_purchase
from reader import Receipt


def make(**changes):
    form = dict(shop="A", day=date(2026, 3, 10), currency="USD", subtotal=10.0, tax=1.0, tip=None,
                total=11.0, bought="tea", category="Meals")
    return Receipt(**{**form, **changes})


def test_a_good_receipt_has_no_problems():
    assert problems(make()) == []
    assert problems(make(tip=2.0, total=13.0)) == []
    assert problems(make(subtotal=None, tax=None)) == []


def test_tax_inside_the_price_is_fine():
    assert problems(make(subtotal=10.0, tax=1.67, total=10.0)) == []


def test_small_cents_do_not_hurt():
    assert problems(make(subtotal=0.1, tax=0.2, total=0.3)) == []


def test_problems_are_found():
    assert "add up to 11.00" in problems(make(total=17.0))[0]
    assert problems(make(day=None)) == ["no date"]
    assert problems(make(total=None)) == ["no total"]
    assert problems(make(currency="$")) == ["the currency is not clear"]
    assert problems(None) == ["the photo could not be read"]


def test_copies():
    assert same_purchase(make(), make(shop="A, spelled differently"))
    assert not same_purchase(make(), make(currency="CAD"))
    assert not same_purchase(make(day=None), make(day=None))
