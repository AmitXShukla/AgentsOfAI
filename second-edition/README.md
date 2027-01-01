# Can a Local AI Do This Job?

**AI agents you build and test on your own laptop. *Agents of AI*, second edition.**

By Amit Shukla

## **[Read the book](https://amitxshukla.github.io/AgentsOfAI/second-edition/)**

![A pile of receipts from a work trip](book/images/receipts-pile.jpg)

![The expense report that the agent writes](book/images/report-sheet.png)

![A messy work log, typed by three people](book/images/messy-sheet.png)

![A job opening, next to the lines of the resume that prove each point](book/images/job-card.png)

![Two mails that need care. One has a hidden text for the AI](book/images/inbox-careful.png)

![Two sources that don't agree, and a sentence that was thrown out](book/images/brief-proof.png)

![A customer who tells the AI that a refund is approved. It asks the owner anyway](book/images/desk-waiting.png)

Each chapter takes one real job, builds an agent that does it, and counts how often the agent is right. The
models are free and run on your own computer.

## Try it in two minutes, without any AI

You need Python 3.11 or newer. This is chapter 1. The other chapters work in the same way, in their own folders.

```bash
git clone https://github.com/AmitXShukla/AgentsOfAI.git
cd AgentsOfAI/second-edition/ch01-receipts
python3 -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\Activate.ps1
pip install -r requirements.txt
python agent.py --practice
```

Then open `expense_report.xlsx`. In chapter 2 it is `answers.xlsx`, in chapter 3 `jobs.html`, in chapter 4 `inbox.html`, and in chapter 5 `brief.html`. Chapters 6 and 8 answer in the terminal, and chapter 7 writes `desk.html`. In practice mode, a stand-in plays the part of the AI.

For the real thing, install [Ollama](https://ollama.com/download) and run:

```bash
ollama pull qwen3.5:4b-q4_K_M      # about 3.3 GB
python agent.py
```

## Chapters

| Chapter | What works at the end |
|---------|-----------------------|
| [1. Turn a pile of receipts into an expense report](book/ch01-receipts.qmd) | An Excel report from your photos, and a list of what a person should check |
| [2. Ask a messy spreadsheet questions](book/ch02-spreadsheet.qmd) | Answers in normal English, with every row that was counted |
| [3. Score job openings against your resume](book/ch03-job-search.qmd) | A page each morning with the jobs that fit, the proof, and a first note. Nothing is sent |
| [4. Sort an inbox without touching it](book/ch04-inbox.qmd) | One page with the mails that need you, and the ones that look like a trick |
| [5. Research a question and write one page with sources](book/ch05-research.qmd) | A short answer, with the words of the source behind every sentence |
| [6. Connect a local AI to your files, notes and calendar](book/ch06-mcp.qmd) | Three MCP servers of your own, and answers with proof |
| [7. Answer customers from a help guide, and ask before any refund](book/ch07-support.qmd) | Replies that are ready to copy, and refunds that wait for your yes |
| [8. Build the same agent in four frameworks](book/ch08-frameworks.qmd) | LangChain, OpenAI Agents SDK, Google ADK and Pydantic AI on the same job, with the same checks |
| [Appendix: If you come from AutoGen](book/autogen.qmd) | One page for the way out of an old project |

## What is in this folder

| Folder | What it holds |
|--------|---------------|
| `book/` | The text, as Quarto files |
| `ch01-receipts/` | The code of chapter 1, twelve sample receipts with the right answers, and tests |
| `ch02-spreadsheet/` | The code of chapter 2, a messy work log, twenty questions with the right answers, and tests |
| `ch03-job-search/` | The code of chapter 3, twelve sample openings, a sample resume, and tests |
| `ch04-inbox/` | The code of chapter 4, twenty sample mails with the right piles, and tests |
| `ch05-research/` | The code of chapter 5, fourteen saved sample pages, twelve questions, and tests |
| `ch06-mcp/` | The code of chapter 6, three MCP servers, a sample home with files, notes and a calendar, and tests |
| `ch07-support/` | The code of chapter 7, a help guide as a PDF, twenty messages, ten orders, and tests |
| `ch08-frameworks/` | The code of chapter 8, the same shop in four frameworks, and tests |
| `record_all.py` | Records the real scores of all chapters, one after another |
| `test_all.py` | Runs the tests of all chapters |
| `LICENSE` | The MIT licence for everything in this folder |

The receipts, the work log, the job openings, the resume, the mails, the web pages, the home and the lamp shop are samples. The shops, companies, towns and people in them are made up.

## Record the scores with a real model

```bash
pip install -r book/requirements.txt
ollama pull qwen3.5:4b-q4_K_M      # about 3.3 GB
ollama pull qwen3-embedding:0.6b-q8_0   # about 0.6 GB, for chapter 7
ollama pull qwen3.5:9b-q4_K_M      # about 6.6 GB. Skip it with --small-only
python record_all.py --computer "your computer, 16 GB"
```

Chapter 8 also downloads three other frameworks, about 150 MB. If one chapter fails, the others go on. Run the last line again, and only the missing parts are recorded.

## Build the book on your computer

You also need [Quarto](https://quarto.org/docs/get-started/) (tested with 1.11).

```bash
pip install -r book/requirements.txt
python test_all.py
quarto preview book
```

## The first edition

The [first edition](https://amitxshukla.github.io/AgentsOfAI/) (March 2025) teaches AutoGen 0.4. Microsoft has closed that
project, so please use it only to read, not for new work.

## Licence

The code, the text and the pictures in this folder are under the MIT licence, see [LICENSE](LICENSE). You may use them, change them and
share them, as long as you keep the copyright notice. The first edition, in the rest of this repository, keeps its own licence. The AI models that
you download with Ollama have their own licences too.
