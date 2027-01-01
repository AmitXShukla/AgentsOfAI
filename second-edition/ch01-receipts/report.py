"""Writes the Excel file. All the adding happens here, in plain Python and Excel."""
import io
from collections import defaultdict

import xlsxwriter
from PIL import Image, ImageOps

from checks import cents


def small_picture(path, height=150):
    photo = ImageOps.exif_transpose(Image.open(path)).convert("RGB")
    photo.thumbnail((height, height))
    packed = io.BytesIO()
    photo.save(packed, "JPEG", quality=85)
    packed.seek(0)
    return packed


def write_excel(path, title, first_day, last_day, ready, check, left_out):
    totals = defaultdict(int)                       # (currency, category) -> cents
    for _, entry, _ in ready:
        totals[entry.receipt.currency, entry.receipt.category] += cents(entry.receipt.total)

    book = xlsxwriter.Workbook(path)
    big = book.add_format({"bold": True, "font_size": 16, "font_color": "#34388f"})
    head = book.add_format({"bold": True, "bg_color": "#eef0fa", "bottom": 2, "bottom_color": "#e3a21a"})
    money = book.add_format({"num_format": "#,##0.00"})
    bold_money = book.add_format({"num_format": "#,##0.00", "bold": True, "top": 1})
    bold = book.add_format({"bold": True, "top": 1})
    day = book.add_format({"num_format": "yyyy-mm-dd", "align": "left"})
    top = book.add_format({"valign": "top", "text_wrap": True, "align": "left"})
    left = book.add_format({"align": "left"})
    after_money = book.add_format({"indent": 1})

    # Sheet 1: the report
    sheet = book.add_worksheet("Report")
    sheet.set_landscape()
    sheet.fit_to_pages(1, 0)
    for column, width in enumerate([6, 12, 24, 34, 11, 10, 12, 16]):
        sheet.set_column(column, column, width)
    sheet.write("A1", title, big)
    sheet.write("A2", f"{first_day} to {last_day}")
    sheet.write_row("A4", ["No.", "Date", "Shop", "What", "Type", "Currency", "Amount", "Photo"], head)
    row = 4
    for number, entry, _ in sorted(ready, key=lambda item: (item[1].receipt.day, item[0])):
        r = entry.receipt
        sheet.write(row, 0, number, left)
        sheet.write_datetime(row, 1, r.day, day)
        for column, text in ((2, r.shop), (3, r.bought), (4, r.category), (5, r.currency)):
            sheet.write_string(row, column, text)       # text stays text, never a formula
        sheet.write_string(row, 7, entry.photo.name, after_money)
        sheet.write_number(row, 6, r.total, money)
        row += 1
    last = max(row, 5)

    row += 1
    sheet.write_row(row, 4, ["Type", "Currency", "Total"], head)
    row += 1
    lines = []
    for currency in sorted({c for c, _ in totals}, key=lambda c: -sum(v for (k, _), v in totals.items() if k == c)):
        for category in sorted(cat for c, cat in totals if c == currency):
            value = totals[currency, category] / 100
            sheet.write(row, 4, category)
            sheet.write(row, 5, currency)
            sheet.write_formula(row, 6, f"=SUMIFS(G5:G{last},E5:E{last},E{row + 1},F5:F{last},F{row + 1})", money, value)
            row += 1
        value = sum(v for (c, _), v in totals.items() if c == currency) / 100
        sheet.write(row, 4, "All", bold)
        sheet.write(row, 5, currency, bold)
        sheet.write_formula(row, 6, f"=SUMIFS(G5:G{last},F5:F{last},F{row + 1})", bold_money, value)
        lines.append(f"{value:,.2f} {currency}")
        row += 1

    # Sheets 2 and 3: what a person should see
    for name, items, why in (("Please check", check, "Why"), ("Left out", left_out, "Reason")):
        sheet = book.add_worksheet(name)
        sheet.set_landscape()
        sheet.fit_to_pages(1, 0)
        for column, width in enumerate([6, 34, 24, 12, 14, 16, 24]):
            sheet.set_column(column, column, width)
        sheet.write_row(0, 0, ["No.", why, "Shop", "Date", "Total read", "Photo", "Picture"], head)
        for row, (number, entry, reason) in enumerate(items, start=1):
            r = entry.receipt
            sheet.set_row(row, 118)
            sheet.write(row, 0, number, top)
            read = [r.shop, str(r.day or ""), f"{r.total or 0:.2f} {r.currency}"] if r else ["", "", ""]
            for column, text in enumerate([reason, *read, entry.photo.name], start=1):
                sheet.write_string(row, column, text, top)
            sheet.insert_image(row, 6, entry.photo.name,
                               {"image_data": small_picture(entry.photo), "x_offset": 4, "y_offset": 4})
    book.close()

    return (f"In the report: {len(ready)} receipts, {' and '.join(lines) or 'nothing yet'}\n"
            f"Please check:  {len(check)}\n"
            f"Left out:      {len(left_out)}\n"
            f"Saved as:      {path}")
