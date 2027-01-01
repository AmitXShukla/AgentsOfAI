"""Count twice. The same question again, in a fresh start and in another form."""
from typing import Literal

import duckdb
from langchain_ollama import ChatOllama
from pydantic import BaseModel

from cells import show
from names import SMALL, to_form
from table import Answer, NoRows


class Plan(BaseModel):
    needs: str
    possible: bool
    work: Literal["sum", "count", "average", "largest", "smallest"]
    column: str
    where: str
    per: str


QUESTION = """{about}

Somebody asks: {question}

Plan the one calculation that answers this. Answer only with JSON, with these fields:
needs: what we must know, in a few words
possible: false if the table has no column for it, else true
work: sum, count, average, largest or smallest. count gives the number of rows
column: the column with the numbers, or "" for count
where: which rows, as an SQL condition, or "" for all rows
per: a column name for one result for each, or "" for one result"""


def second_count(question, table, about, model=SMALL):
    planner = ChatOllama(model=model, temperature=0, reasoning=False, num_ctx=8192, num_predict=400,
                         format=Plan.model_json_schema())
    plan = to_form(planner.invoke(QUESTION.format(about=about, question=question)).text, Plan)
    return follow(plan, table)


def follow(plan, table):
    """Do what the plan says. Give back None if the plan doesn't work."""
    if plan is None:
        return None
    if not plan.possible:
        return Answer(how="", no_answer=plan.needs or "no reason given")
    try:
        return table.count(plan.work, plan.column, plan.where, plan.per)
    except NoRows:
        return Answer(how="", no_answer="no rows match")
    except (ValueError, duckdb.Error):
        return None


def doubts(answer, second):
    """Compare the two counts. An empty list means: they are the same."""
    if answer is None:
        return ["the agent found no answer"]
    if second is None:
        return ["the second count did not work, so nothing confirms this"]
    if second.no_answer and not answer.no_answer:
        return [f"the second try says that the table can't tell ({second.no_answer})"]
    if second.results != answer.results:             # another number, or a number instead of none
        label, value = second.results[0]
        return [f"the second count says {label + ': ' if label else ''}{show(value)} ({second.how})"]
    return []
