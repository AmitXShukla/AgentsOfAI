"""Writes the answers to Excel, with every row that was counted."""
from datetime import date

import xlsxwriter

from cells import read_text, show_results


def write_excel(path, done, table):
    book = xlsxwriter.Workbook(path)
    big = book.add_format({"bold": True, "font_size": 14, "font_color": "#34388f"})
    head = book.add_format({"bold": True, "bg_color": "#eef0fa", "bottom": 2, "bottom_color": "#e3a21a"})
    bold = book.add_format({"bold": True, "top": 1, "num_format": "#,##0.00"})
    wrap = book.add_format({"text_wrap": True, "valign": "top"})
    money = book.add_format({"num_format": "#,##0.00", "align": "left", "valign": "top"})
    day = book.add_format({"num_format": "yyyy-mm-dd", "align": "left"})
    amber = book.add_format({"bg_color": "#fbe6b8"})
    grey = book.add_format({"font_color": "#5f6378"})

    first = book.add_worksheet("Answers")
    for column, width in enumerate([44, 32, 50, 58]):
        first.set_column(column, column, width)
    first.write_row(0, 0, ["Question", "Answer", "How", "Please check"], head)

    columns = [name for name, about in table.columns.items() if about["kind"] != "month"]
    for number, (question, answer, check) in enumerate(done, start=1):
        first.write_string(number, 0, question, wrap)
        left_out = [f"Left out: {row.place}, {problem}" for row, problem in answer.doubtful] if answer else []
        first.write_string(number, 3, "\n".join([*check, *left_out]), wrap)
        if answer is None or answer.no_answer:
            first.write_string(number, 1, "The table can't tell" if answer else "No answer", wrap)
            first.write_string(number, 2, answer.no_answer if answer else "", wrap)
            continue
        first.write_string(number, 1, "\n".join((["Not sure:"] if check else []) + show_results(answer.results)), wrap)
        first.write_string(number, 2, answer.how, wrap)

        sheet = book.add_worksheet(f"Question {number}")
        sheet.set_column(0, 0, 24)
        sheet.set_column(1, len(columns) + 1, 13)
        sheet.set_column(len(columns) + 1, len(columns) + 1, 34)
        sheet.set_column(columns.index("customer") + 1 if "customer" in columns else 1, 3, 23)
        sheet.write_string(0, 0, question, big)
        sheet.write_string(1, 0, answer.how, grey)
        line = 3
        if answer.results[0][0]:
            for label, value in answer.results:
                sheet.write_string(line, 0, label)
                sheet.write_number(line, 1, value, money)
                line += 1
            line += 1
        sheet.write_row(line, 0, ["Where in your file", *columns], head)
        top = line + 1
        for row in answer.used:
            line += 1
            sheet.write_string(line, 0, row.place)
            for column, name in enumerate(columns, start=1):
                value = row.values[name]
                if isinstance(value, date):
                    sheet.write_datetime(line, column, value, day)
                elif isinstance(value, str):
                    sheet.write_string(line, column, value)         # text stays text, never a formula
                else:
                    sheet.write(line, column, value)
        if answer.column:                                           # Excel adds it up again
            place = columns.index(answer.column) + 1
            letter = xlsxwriter.utility.xl_col_to_name(place)
            total = sum(row.values[answer.column] for row in answer.used)
            line += 1
            sheet.write_string(line, 0, "Sum of these rows", bold)
            sheet.write_formula(line, place, f"=SUM({letter}{top + 1}:{letter}{line})", bold, round(total, 2))
        if answer.doubtful:
            line += 2
            sheet.write_string(line, 0, "Left out. Please correct these rows in your file:", amber)
            for row, problem in answer.doubtful:
                line += 1
                typed = [read_text(value) if (value := row.typed.get(name)) is not None else "" for name in columns]
                for column, text in enumerate([row.place, *typed, problem]):
                    sheet.write_string(line, column, text, amber)
    book.close()
