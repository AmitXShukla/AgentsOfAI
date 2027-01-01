"""Plain Python that checks what the model read. No AI in this file."""


def cents(amount):
    return round(amount * 100)          # 12.46 becomes 1246, so nothing is lost


def problems(receipt):
    """List everything about this receipt that a person should look at."""
    if receipt is None:
        return ["the photo could not be read"]
    found = []
    if receipt.day is None:
        found.append("no date")
    if not (len(receipt.currency) == 3 and receipt.currency.isupper()):
        found.append("the currency is not clear")
    if not receipt.total or receipt.total < 0:
        found.append("no total")
    elif receipt.subtotal is not None:
        tax, tip = receipt.tax or 0, receipt.tip or 0
        added = receipt.subtotal + tax + tip
        tax_inside = receipt.subtotal + tip     # in many countries, prices include tax
        if all(abs(cents(receipt.total) - cents(sum_)) > 1 for sum_ in (added, tax_inside)):
            found.append(f"the parts add up to {added:.2f}, but the total says {receipt.total:.2f}")
    return found


def same_purchase(one, other):
    """The same day, currency and total. Probably two photos of one receipt."""
    return (one.day is not None and one.total is not None and other.total is not None
            and (one.day, one.currency, cents(one.total))
            == (other.day, other.currency, cents(other.total)))
