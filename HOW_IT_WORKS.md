# How it works - Symbat's guide

## In one sentence

"I built an AI agent that writes the weekly digital trading commentary: it pulls the numbers through tools, explains what drove revenue, and checks every figure against the data before the answer goes out."

## The idea in plain words

Imagine a junior analyst who is very good at writing but must never do maths in their head. Every time they need a number, they ask a calculator (the tools). When they finish writing, a checker reads the draft and confirms every number really came from the calculator. That is this agent.

- **The writer** is the AI model (Claude). It decides which numbers it needs and writes the commentary.
- **The calculator** is `analytics.py`: normal Python and pandas, the same maths as your deck.
- **The checker** is `verify_draft`: it finds every number in the draft and confirms it exists in the data.

This matters because AI models can make up numbers ("hallucinate"). In finance and trading, one wrong number destroys trust. Keeping the maths in code and checking the output fixes that. It is the same idea as your MSc tool (52% -> 92% accuracy).

## Each file, explained

| File | What it does | How to explain it |
|---|---|---|
| `sql/queries.sql` | The five BigQuery queries | "I turned millions of raw GA4 events into five weekly tables." |
| `data/*.csv` | The query results | "The agent works from these exports, so it's fast and repeatable." |
| `analytics.py` | All the calculations | "Every metric is a tested Python function: KPIs, the revenue bridge, country and device movers, categories, basket, funnel, data-quality checks." |
| `agent.py` | The AI agent | "Four parts: the model, the system prompt with clear limits, ten tools, and the loop the Claude Agent SDK runs." |
| `api.py` | Puts it online | "One endpoint, POST /run, protected by an API key." |
| `report.py` | Report without AI | "A template version, so anyone can run it without a key, and a baseline to compare the AI against." |
| `tests/` | Automatic checks | "Eight tests prove the numbers match my hand-checked analysis, the bridge adds up, and invented numbers get rejected." |
| `mintycode.yaml` | Registration details | "What the agent does, what it must not do, and its permissions, for the Mintycode registry." |

## The four parts of the agent (what the event asks for)

1. **Model:** `claude-sonnet-5-5`
2. **System prompt:** its job (weekly trading commentary), how to work (tools for every number, check data quality first, verify before answering), the format (headline, 3 drivers, risks, actions with a metric each), and what it must NOT do (invent numbers, claim the data is Burberry's, give investment advice, browse the web or run code, change data).
3. **Tools:** 10 read-only tools (see the README).
4. **Loop:** handled by the Claude Agent SDK.

## Run it on your Mac (step by step)

1. Install **Python 3.12** from python.org, and **Node.js** (LTS) from nodejs.org (Node is for the Mintycode CLI).
2. Unzip the project, open **Terminal**, and go into the folder, for example:
   `cd ~/Downloads/trading-insights-agent`
3. Create a private Python environment and install the packages:
   `python3 -m venv .venv`
   `source .venv/bin/activate`
   `pip install -r requirements.txt`
4. Try the no-AI report: `python report.py 2020-11-23`
5. Run the tests: `pytest -q` (you should see "8 passed").
6. Copy `.env.example` to `.env` and paste your Anthropic API key into it. Then ask the agent:
   `python agent.py "Summarise trading for the week starting 2020-11-23"`

## Put it on GitHub

1. On github.com, create a new **public** repository called `trading-insights-agent` (no README, since we already have one).
2. In Terminal, inside the folder:
   ```
   git init
   git add .
   git commit -m "Trading insights agent"
   git branch -M main
   git remote add origin https://github.com/symbatuteuliyeva30-byte/trading-insights-agent.git
   git push -u origin main
   ```
   The `.env` file with your keys is in `.gitignore`, so it is never uploaded.

## At the event (matches the guide)

| Guide part | What you do |
|---|---|
| 1. Set up | Install Node, then `npm install -g mintycode-cli` and `mintycode login` |
| 3. Build | Already done. Run the tests and one agent question to check |
| 4. Put it online | Render: New > Blueprint > your repo. Add `ANTHROPIC_API_KEY` and `AGENT_API_KEY`. Copy the URL |
| 5. Register | Put your URL and username in `mintycode.yaml`, then `mintycode commit` and `mintycode publish <id>` |
| 5.4 Permissions | All tools: read only, local CSV files only, no internet, no personal data, no code execution |
| 6. Scores | Public repo, public prompt, MIT licence, clear "must not do", declared permissions: all already in place |

## How to talk about it at Burberry

> "In my deck I suggested automating the weekly trading pack, with AI drafting the commentary and every figure checked. So I built it. The agent calls tested Python functions for every number, explains the revenue bridge, markets, categories and the funnel, flags data-quality issues, and a checker confirms each figure before the answer goes out. The checker even caught rounding mistakes in my own report code while I was building it."

## Questions you might get, with answers

- **"Why not let the AI do the maths?"** Language models can get numbers wrong. Keeping the maths in code makes every figure reproducible and auditable.
- **"What does the checker not catch?"** It proves a number exists in the data, not that it's attached to the right label. That's why a person still reviews the commentary before it's shared.
- **"How would this work at Burberry?"** Replace the CSVs with a live connection to the data warehouse, add full-price mix, markets and client metrics, and schedule it every Monday.
- **"Did you write all the code yourself?"** Be honest: "I built it with AI assistance. I designed the analysis and tools, tested every number, and I can walk you through any part of the code."

## Before you present it, make sure you can explain

1. The revenue bridge formula (README).
2. Why order value fell in peak week: items per order fell (6.45 -> 5.49) while price per item rose ($15.49 -> $16.34).
3. What each tool returns (README table).
4. What happens when you call `/run` without the API key (401).
