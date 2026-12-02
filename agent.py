"""
agent.py - the AI agent.

Built with the Claude Agent SDK. It has the four parts every agent needs:
  1. MODEL          - the language model that does the thinking
  2. SYSTEM_PROMPT  - its job, how it works, and what it must NOT do
  3. TOOLS          - the functions it may call (all in analytics.py)
  4. LOOP           - run by the SDK: the model asks for a tool, we run it,
                      the result goes back to the model, repeat until done

Run it:  python agent.py "Summarise trading for the week starting 2020-11-23"
"""

from __future__ import annotations

import asyncio
import json
import re
import sys

from claude_agent_sdk import (
    AssistantMessage,
    ClaudeAgentOptions,
    ResultMessage,
    TextBlock,
    create_sdk_mcp_server,
    query,
    tool,
)
from dotenv import load_dotenv

import analytics

load_dotenv()  # reads ANTHROPIC_API_KEY from a .env file if there is one

# 1. The model -------------------------------------------------------------
MODEL = "claude-sonnet-5-5"

# 2. The system prompt -----------------------------------------------------
SYSTEM_PROMPT = """You are a digital trading insights agent. You help an ecommerce trading team understand weekly online sales performance and write a short weekly trading commentary: what happened, why, so what, and what to do next.

Your data is the Google Merchandise Store public GA4 sample (Google's own online shop), covering 1 Nov 2020 to 31 Jan 2021. Weeks start on Monday and are identified by their Monday date, e.g. 2020-11-23. Amounts are in US dollars.

How you work:
1. Every number you report must come from a tool result. Never calculate, estimate or round numbers in your head beyond normal rounding of a tool's value.
2. Always call check_data_quality for the week first. If the week is unreliable, say so at the start and explain why.
3. For a weekly summary, call get_weekly_kpis, get_revenue_bridge, get_breakdown (country, then device), get_category_performance, get_basket_metrics and get_funnel.
4. Before giving your final answer, call verify_draft with your full draft and the week. If any number is unverified, correct or remove it, then verify again.

Format for a weekly summary (under 250 words, plain English for commercial colleagues who are not analysts):
- One headline sentence: the revenue change and its main driver.
- Three bullet points on the drivers (traffic, conversion, basket; where; what sold).
- One or two risks or data notes.
- Two or three recommended actions, each with one metric to track.

You must NOT:
- invent, estimate or forecast any number that the tools did not return;
- present this data as belonging to Burberry or any company other than the Google Merchandise Store sample;
- give financial or investment advice;
- use anything outside your tools: no web browsing, files or code execution;
- change or delete any data."""


# 3. The tools -------------------------------------------------------------
def _ok(data: dict) -> dict:
    return {"content": [{"type": "text", "text": json.dumps(data, default=str)}]}


def _fail(message: str) -> dict:
    return {"content": [{"type": "text", "text": message}], "is_error": True}


@tool("list_weeks", "List the weeks available in the data (Monday dates) with their revenue.", {})
async def list_weeks(args: dict) -> dict:
    return _ok(analytics.list_weeks())


@tool("check_data_quality",
      "Check a week (and the week before) for data problems such as partial weeks, missing order IDs "
      "or untracked add-to-basket events. Input: week (Monday date, YYYY-MM-DD).",
      {"week": str})
async def check_data_quality(args: dict) -> dict:
    try:
        return _ok(analytics.check_data_quality(args["week"]))
    except ValueError as e:
        return _fail(str(e))


@tool("get_weekly_kpis",
      "Get sessions, orders, revenue, conversion rate and average order value for a week, compared "
      "with the previous week. Input: week (YYYY-MM-DD).",
      {"week": str})
async def get_weekly_kpis(args: dict) -> dict:
    try:
        return _ok(analytics.get_weekly_kpis(args["week"]))
    except ValueError as e:
        return _fail(str(e))


@tool("get_revenue_bridge",
      "Split the week-on-week revenue change into traffic, conversion and basket-size effects "
      "(they add up exactly to the total change). Input: week (YYYY-MM-DD).",
      {"week": str})
async def get_revenue_bridge(args: dict) -> dict:
    try:
        return _ok(analytics.get_revenue_bridge(args["week"]))
    except ValueError as e:
        return _fail(str(e))


@tool("get_breakdown",
      "Show which countries or devices drove the revenue change, biggest movers first. "
      "Inputs: week (YYYY-MM-DD) and dimension ('country' or 'device').",
      {"week": str, "dimension": str})
async def get_breakdown(args: dict) -> dict:
    try:
        return _ok(analytics.get_breakdown(args["week"], args["dimension"]))
    except ValueError as e:
        return _fail(str(e))


@tool("get_category_performance",
      "Revenue by product category for a week, with the change vs the previous week. Input: week (YYYY-MM-DD).",
      {"week": str})
async def get_category_performance(args: dict) -> dict:
    try:
        return _ok(analytics.get_category_performance(args["week"]))
    except ValueError as e:
        return _fail(str(e))


@tool("get_basket_metrics",
      "Explain average order value as price per item x items per order, vs the previous week. "
      "Input: week (YYYY-MM-DD).",
      {"week": str})
async def get_basket_metrics(args: dict) -> dict:
    try:
        return _ok(analytics.get_basket_metrics(args["week"]))
    except ValueError as e:
        return _fail(str(e))


@tool("get_funnel",
      "Customer journey for a week: sessions that viewed a product, added to basket, started checkout "
      "and purchased, with rates and a device split. Input: week (YYYY-MM-DD).",
      {"week": str})
async def get_funnel(args: dict) -> dict:
    try:
        return _ok(analytics.get_funnel(args["week"]))
    except ValueError as e:
        return _fail(str(e))


@tool("get_product_signals",
      "Most-viewed products with the lowest and highest add-to-basket rates over the whole period.",
      {})
async def get_product_signals(args: dict) -> dict:
    return _ok(analytics.get_product_signals())


@tool("verify_draft",
      "Check every number in a draft answer against the data before sending it. Returns any numbers "
      "that could not be verified. Inputs: text (the full draft) and week (YYYY-MM-DD).",
      {"text": str, "week": str})
async def verify_draft(args: dict) -> dict:
    try:
        return _ok(analytics.verify_draft(args["text"], args["week"]))
    except ValueError as e:
        return _fail(str(e))


TOOLS = [list_weeks, check_data_quality, get_weekly_kpis, get_revenue_bridge, get_breakdown,
         get_category_performance, get_basket_metrics, get_funnel, get_product_signals, verify_draft]

trading_server = create_sdk_mcp_server(name="trading", version="1.0.0", tools=TOOLS)

OPTIONS = ClaudeAgentOptions(
    model=MODEL,
    system_prompt=SYSTEM_PROMPT,
    mcp_servers={"trading": trading_server},
    allowed_tools=[f"mcp__trading__{t.name}" for t in TOOLS],
    tools=[],              # no built-in tools: no shell, files or web - only the trading tools
    setting_sources=[],    # ignore any local Claude settings on the machine it runs on
    max_turns=25,
)


# 4. The loop (run by the SDK) ----------------------------------------------
async def run_agent(question: str) -> dict:
    """Ask the agent a question. Returns its answer plus an independent number check."""
    answer_parts: list[str] = []
    final: str | None = None
    async for message in query(prompt=question, options=OPTIONS):
        if isinstance(message, AssistantMessage):
            for block in message.content:
                if isinstance(block, TextBlock):
                    answer_parts.append(block.text)
        elif isinstance(message, ResultMessage) and message.result:
            final = message.result
    output = final or (answer_parts[-1] if answer_parts else "")

    # Independent check after the agent finishes: verify the numbers again ourselves.
    weeks = [w for w in re.findall(r"\b\d{4}-\d{2}-\d{2}\b", question + " " + output) if w in analytics.WEEKS]
    verification = analytics.verify_draft(output, weeks[0]) if weeks else None
    return {"output": output, "verification": verification}


if __name__ == "__main__":
    q = " ".join(sys.argv[1:]) or "Summarise trading for the week starting 2020-11-23."
    result = asyncio.run(run_agent(q))
    print(result["output"])
    print("\nNumber check:", json.dumps(result["verification"]))
