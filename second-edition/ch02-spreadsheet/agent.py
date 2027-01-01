"""Ask a messy spreadsheet questions. The model decides what to calculate, and Python calculates it.

python agent.py                                      asks you for a question, again and again
python agent.py "Who worked the most in February?"   one question
"""
import argparse
import re

import ollama
from langchain.agents import create_agent
from langchain.agents.middleware import ModelCallLimitMiddleware
from langchain_ollama import ChatOllama

from cells import show_results
from names import SMALL, ask_same, check_model, fix_names, save_names
from save import write_excel
from second import doubts, second_count
from table import Table
from tidy import SAMPLE, open_recipe, tidy

BROKEN = re.compile("pars|syntax|EOF|element type", re.I)             # what Ollama says about a broken tool call

RULES = """You answer questions about a table. You can't see the table, so never say a number yourself.
{about}

Work like this:
1. Call calculate.
2. If the answer starts with "Not yet", correct your input and call calculate again.
3. As soon as the result answers the question, stop. The last result is the answer.
If the table has nothing about what the question needs, call cannot_answer.

Two examples from another day:
"What was the longest painting job in January?"
calculate(work="largest", column="hours", where="job = 'Painting' AND month = '2026-01'", per="")
"How many jobs did each person do?"
calculate(work="count", column="", where="", per="person")"""

QUESTIONS = ["How much should Larkfoot pay us for the work in February?",
             "Which customer still has to pay us the most money?",
             "How many hours did Bob work in March?",
             "How much profit did we make in March?"]


def about(table):
    """Describe the columns in words. The model reads this instead of the table."""
    lines = [f"One row is {table.recipe['one_row']}.", "The columns:"]
    for name, column in table.columns.items():
        line = f"- {name}: {column.get('meaning') or column['kind']}"
        if name in table.names:
            names = table.names[name]
            line += f". One of: {', '.join(names[:40])}" + (f", and {len(names) - 40} more" if names[40:] else "")
        elif column["kind"] == "date":
            days = [row.values[name] for row in table.rows if row.values[name]]
            line += f", from '{min(days)}' to '{max(days)}'" if days else ""
        elif column["kind"] == "month":
            line += ", written as '2026-03'"
        elif column["kind"] == "yes_no":
            line += ", 'yes' or 'no'"
        lines.append(line)
    return "\n".join(lines)


def show_step(step, show):
    for update in step.values():
        for message in (update or {}).get("messages", []):
            for call in getattr(message, "tool_calls", []):
                values = ", ".join(f"{key}={value}" for key, value in call["args"].items() if value)
                show(f"AGENT     {call['name']}({values})")
            if message.type == "tool":
                show("\n".join("          " + line for line in message.text.splitlines()))


def ask(question, table, model, second, show=print):
    """Run the agent on one question. Python shows the answer, not the model."""
    agent = create_agent(model, tools=[table.calculate, table.cannot_answer],
                         system_prompt=RULES.format(about=about(table)),
                         middleware=[ModelCallLimitMiddleware(run_limit=8)])        # never run forever
    table.answer = None
    show(f"\nQUESTION  {question}")
    for nudge in ("", "\nUse the tools. Call calculate or cannot_answer now."):
        request = {"messages": [{"role": "user", "content": question + nudge}]}
        try:
            for step in agent.stream(request, stream_mode="updates", config={"max_concurrency": 1}):
                show_step(step, show)
        except ollama.ResponseError as error:
            if not BROKEN.search(str(error)):           # a real problem, such as too little memory
                raise
            show("          (the model wrote a broken tool call)")
        if table.answer:
            break                                       # a small model may forget to use the tools. Then we ask once more

    answer = table.answer
    check = doubts(answer, second(question, table))
    if answer is None:
        show("ANSWER    none. Try to ask in another way.")
    elif answer.no_answer:
        show(f"ANSWER    The table can't tell. {answer.no_answer}")
    else:
        show(("NOT SURE  " if check else "ANSWER    ") + "\n          ".join(show_results(answer.results)))
        show(f"HOW       {answer.how} ({len(answer.used)} rows)")
    for row, problem in answer.doubtful if answer else []:
        show(f"LEFT OUT  {row.place}: {problem}")
    for doubt in check:
        show(f"CHECK     {doubt}")
    return answer, check


if __name__ == "__main__":
    words = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    words.add_argument("question", nargs="?")
    words.add_argument("--table", default=SAMPLE)
    words.add_argument("--model", default=SMALL)
    words.add_argument("--save-as", default="answers.xlsx")
    words.add_argument("--practice", action="store_true", help="no AI: a stand-in plays its part")
    chosen = words.parse_args()

    if chosen.practice:
        from practice import PracticeModel, practice_same, practice_second
        print("PRACTICE: a stand-in plays the part of the model. This is not an AI.\n")
        recipe, model, same, second = open_recipe(), PracticeModel(), practice_same, practice_second
        recipe["names_file"] = recipe["names_file"].with_name("practice_names.csv")
    else:
        check_model(chosen.model)
        recipe = open_recipe(chosen.table)
        model = ChatOllama(model=chosen.model, temperature=0, reasoning=False, num_ctx=8192, num_predict=600)
        same = lambda column, one, other: ask_same(column, one, other, chosen.model)
        second = lambda question, table: second_count(question, table, about(table), chosen.model)

    rows, _ = tidy(recipe)
    print(f"{len(rows)} rows, {sum(bool(row.problems) for row in rows)} of them have a problem.")
    if not recipe["names_file"].exists():
        print("Are these the same?")
    save_names(fix_names(rows, recipe, same), recipe["names_file"])
    print(f"The names are in {recipe['names_file'].name}. Correct them there if one is wrong.")

    table, done = Table(rows, recipe), []
    if chosen.practice or chosen.question:
        for question in QUESTIONS if chosen.practice else [chosen.question]:
            done.append((question, *ask(question, table, model, second)))
    else:
        while question := input("\nYour question (press Enter to stop): ").strip():
            done.append((question, *ask(question, table, model, second)))
    if done:
        write_excel(chosen.save_as, done, table)
        print(f"\nSaved as: {chosen.save_as}")
