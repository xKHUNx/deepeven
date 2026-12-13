"""Record every mode x input (plus a "Why?" follow-up) so the blog can replay them.

Usage (from the project folder): python experiments/record_demo.py [output.json]
"""
import ast
import asyncio
import json
import os
import sys
import time
from datetime import date

PROJECT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, PROJECT)
os.chdir(PROJECT)
sys.stdout.reconfigure(encoding="utf-8")  # answers can contain emoji, e.g. ✅

import agent  # noqa: E402

# (input, is it even?)
INPUTS = [
    ("42", True),
    ("thirty million", True),
    ("-7", False),
    ("negative three hundred and forty eight million", True),
    ("is XLII even?", True),
    ("is 1,000,001 even?", False),
    ("what about seven?", False),
    ("is 3.5 even?", False),  # only integers can be even
]
FOLLOW_UP = "Why?"


# Score the first answer: the prompt asks for True or False, so only how it starts counts
def verdict(answer: str, expected: bool) -> str:
    a = answer.strip().lower().replace("*", "")
    said_true = a.startswith(("true", "yes"))
    said_false = a.startswith(("false", "no"))
    if said_true == said_false:
        return "unclear"
    return "ok" if said_true == expected else "wrong"


def offered(mode: str, session: agent.Session) -> dict:
    """What the model could see: its tools and skills."""
    if mode == "Agent + MCP" and session.mcp:
        tool_list = session.mcp.tools
    elif mode == "Agent + Skills":
        tool_list = [t for t in agent.tools if t["function"]["name"] != "is_even"] + [agent.build_skill_loader_tool()]
    elif mode in ("Agent",):
        tool_list = agent.tools
    else:
        tool_list = []
    return {
        "tools": [{"name": t["function"]["name"], "description": t["function"]["description"]} for t in tool_list],
        "skills": agent.list_skills() if mode == "Agent + Skills" else [],
    }


# One run: a fresh session, the question, then "Why?", saving every step along the way
async def record(mode: str, text: str, expected: bool) -> dict:
    session = agent.Session(mode)
    events: list[dict] = []

    async def on_step(title, detail):
        events.append({"type": "step", "title": title, "detail": detail})

    # Log what the LLM says on every call (the workflow logs its LLM step itself)
    call_llm = session.call_llm

    async def logged_call_llm(messages, active_tools):
        start = time.perf_counter()
        msg = await call_llm(messages, active_tools)
        seconds = round(time.perf_counter() - start, 2)
        if mode != "Agentic Workflow":
            calls = []
            for c in msg.get("tool_calls") or []:
                args = c["function"]["arguments"]
                calls.append({"name": c["function"]["name"], "args": json.loads(args) if isinstance(args, str) else args})
            events.append({"type": "llm", "content": msg.get("content") or "", "tool_calls": calls, "seconds": seconds})
        return msg

    session.call_llm = logged_call_llm  # swap in the logging version for this session only

    turns = []
    try:
        for message in (text, FOLLOW_UP):
            events = []
            start = time.perf_counter()
            try:
                answer = await asyncio.wait_for(agent.chat(session, message, on_step), timeout=300)
            except Exception as e:
                answer = f"Error: {type(e).__name__}: {e}"
            seconds = round(time.perf_counter() - start, 2)
            turns.append({"user": message, "events": events, "answer": answer, "seconds": seconds})
            print(f"  {mode:17} {message[:30]:30} -> {answer[:70]!r}", flush=True)
        seen = offered(mode, session)
    finally:
        await session.close()

    return {
        "mode": mode,
        "input": text,
        "verdict": verdict(turns[0]["answer"], expected),
        "turns": turns,
        **seen,
    }


async def main(out_path: str):
    runs = []
    for mode in agent.MODES:
        for text, expected in INPUTS:
            runs.append(await record(mode, text, expected))
            save(out_path, runs)  # after every run, so a crash keeps what's done
    print(f"Saved {len(runs)} runs to {out_path}")


def functions_in(path: str) -> dict:
    """The source of each top-level function in a file, with its decorators."""
    with open(path, encoding="utf-8") as f:
        text = f.read()
    lines = text.splitlines()
    out = {}
    for node in ast.parse(text).body:
        if isinstance(node, ast.FunctionDef):
            start = min([d.lineno for d in node.decorator_list] + [node.lineno])
            out[node.name] = "\n".join(lines[start - 1:node.end_lineno])
    return out


def sources() -> dict:
    """The code behind each tool, and the full text of each skill, so the blog can show them."""
    local = {**functions_in("number_tools.py"), **functions_in("decoy_tools.py")}
    skills = {}
    for s in agent.list_skills():
        with open(os.path.join(agent.SKILLS_DIR, s["name"], "SKILL.md"), encoding="utf-8") as f:
            skills[s["name"]] = f.read().strip()
    return {
        "tools": {
            "text_to_number": local["text_to_number"],
            "is_even": local["is_even"],
            "get_weather": local["get_weather"],
            "load_skill": functions_in("agent.py")["load_skill"],
        },
        "mcp_tools": functions_in("mcp_server.py"),
        "skills": skills,
    }


def save(out_path: str, runs: list):
    data = {
        "meta": {
            "model": agent.LOCAL_LABEL,
            "temperature": agent.TEMPERATURE,
            "seed": agent.SEED,
            "recorded": date.today().isoformat(),
        },
        "modes": agent.MODES,
        "inputs": [t for t, _ in INPUTS],
        "prompts": {m: agent.shown_prompt(m) for m in agent.MODES},
        "runs": runs,
        "sources": sources(),
    }
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)


if __name__ == "__main__":
    asyncio.run(main(sys.argv[1] if len(sys.argv) > 1 else "experiments/demo_runs.json"))
