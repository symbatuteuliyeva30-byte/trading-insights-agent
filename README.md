# Trading Insights Agent

An AI agent that does the Monday-morning job of a digital trading analyst: it reads a week of ecommerce data, works out **what happened, why, and what to do next**, and writes a short trading commentary for commercial colleagues. **Every number it writes is checked against the data before it is sent.**

Built for AI Agent Builder Day with the Claude Agent SDK (Python).

> **Data:** the Google Merchandise Store public GA4 sample (Google's own online shop), 1 Nov 2020 to 31 Jan 2021, from BigQuery. It is public, anonymised data, not data from any other company.

## Example

Ask: *"Summarise trading for the week starting 2020-11-23"* (Black Friday week). The no-AI report mode produces:

```
Revenue +25.5% to $47.9k (from $38.2k), mainly driven by conversion.

- Traffic +$2.7k, conversion +$12.4k, basket size -$5.4k. Conversion moved from 1.47% to 1.92%;
  average order value from $99.88 to $89.69.
- Biggest market mover: United States (+$4.7k, 46.3% of revenue).
- Items per order 6.45 -> 5.49; price per item $15.49 -> $16.34.
- 23.4% of sessions viewed a product; 40.3% of checkouts became a purchase.

Number check: 25 numbers checked, 0 unverified
```

The AI agent writes a more natural version of this, adds recommendations, and can answer follow-up questions such as *"Which country drove growth?"* or *"Why did order value fall?"*.

## How it works

```
 question ──► AI model (claude-sonnet-5-5) ──► calls tools ──► analytics.py (pandas) ──► CSV data
                     │                                               ▲
                     └── draft answer ──► verify_draft ──────────────┘
                                             │
                     final answer ◄── every number confirmed (or fixed)
```

| Part | File | What it is |
|---|---|---|
| Model | `agent.py` (`MODEL`) | `claude-sonnet-5-5` |
| System prompt | `agent.py` (`SYSTEM_PROMPT`) | The agent's job, how it works, and what it must not do |
| Tools | `agent.py` -> `analytics.py` | 10 tools, listed below. The model never calculates numbers itself |
| Loop | Claude Agent SDK | Sends the question, runs the tools the model asks for, repeats |
| Web API | `api.py` | `POST /run`, protected by an API key |
| No-AI report | `report.py` | The same weekly report from a template, no API key needed |
| Data | `data/`, `sql/queries.sql` | Five BigQuery queries exported to CSV |

### Tools

| Tool | What it returns |
|---|---|
| `list_weeks` | Available weeks and their revenue |
| `check_data_quality` | Partial weeks, missing order IDs, untracked add-to-basket events |
| `get_weekly_kpis` | Sessions, orders, revenue, conversion, average order value vs last week |
| `get_revenue_bridge` | Revenue change split into traffic, conversion and basket effects (they add up exactly) |
| `get_breakdown` | Biggest movers by country or device |
| `get_category_performance` | Revenue by category vs last week |
| `get_basket_metrics` | Order value = price per item x items per order |
| `get_funnel` | Product view -> add to basket -> checkout -> purchase, by device |
| `get_product_signals` | Most-viewed products with the lowest and highest add-to-basket rates |
| `verify_draft` | Checks every number in a draft against the data |

**Tool permissions:** all tools are read-only and only read the CSV files in `data/`. No tool writes or deletes data, uses the internet, runs code or touches personal data. The agent's built-in tools (shell, files, web) are switched off (`tools=[]`).

### The revenue bridge

Revenue = sessions x conversion rate x average order value (AOV). Comparing this week (1) with last week (0):

- Traffic effect = (sessions1 - sessions0) x CR0 x AOV0
- Conversion effect = sessions1 x (CR1 - CR0) x AOV0
- Basket effect = sessions1 x CR1 x (AOV1 - AOV0)

The three add up exactly to the total change, the same logic as a budget variance bridge in finance.

### The number check, and its limit

`verify_draft` finds every number in the text and confirms that the same value (after normal rounding) exists in the tool results, matching the type: a percentage must match a percentage, a dollar amount a dollar amount. Dates and small counts ("3 actions") are skipped. The API runs this check again after the agent finishes and returns the result with every answer.

**Limit:** it proves each number exists in the data, not that it is attached to the right label. A human should still read the commentary before it is shared.

## Run it

Requires Python 3.10 or newer.

```bash
git clone https://github.com/symbatuteuliyeva30-byte/trading-insights-agent
cd trading-insights-agent
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env          # then add your keys
```

1. **No-AI report** (no key needed): `python report.py 2020-11-23`
2. **Tests:** `pytest -q`
3. **The AI agent:** `python agent.py "Summarise trading for the week starting 2020-11-23"`
4. **The web API:** `uvicorn api:app --reload`, then:

```bash
curl -X POST http://localhost:8000/run \
  -H "Content-Type: application/json" -H "x-api-key: $AGENT_API_KEY" \
  -d '{"input": "Why did order value fall in the week starting 2020-11-23?"}'
```

Without the `x-api-key` header the API returns 401.

## Deploy and register

1. Push to GitHub, then on [Render](https://render.com) choose **New > Blueprint** and pick the repository (`render.yaml` is included). Set `ANTHROPIC_API_KEY` and `AGENT_API_KEY` in Render's environment settings.
2. Put your Render URL and Mintycode username in `mintycode.yaml`, then run `mintycode commit` and `mintycode publish <id>`.

## Data and limits

- Public, anonymised GA4 sample: some values show as "(not set)", add-to-basket tracking starts mid-November, early November is missing order IDs. `check_data_quality` flags these.
- Product views cannot be matched to purchases, so product signals use add-to-basket rates.
- Country and device totals can differ slightly from weekly totals.

## About this project

Built by Symbat Uteuliyeva with AI assistance (Claude), including help writing code. I designed the analysis, checked every query result and number, and the insights are my own.

License: MIT.
