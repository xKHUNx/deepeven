"""Run the same questions through each mode and score the answers.

Usage (from the project folder): python experiments/compare_models.py qwen3.5:2b [more Ollama models...]
"""
import asyncio
import os
import sys

PROJECT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, PROJECT)
os.chdir(PROJECT)

import agent  # noqa: E402

# (input, is it even?) for every mode
CASES = [
    ("42", True),
    ("thirty million", True),
    ("-7", False),
    ("negative three hundred and forty eight million", True),
]

# Extra cases for Agent + Skills only: (input, is it even?, the skill it should pick)
SKILL_CASES = [
    ("42", True, "parity-check"),
    ("is XLII even?", True, "roman-numerals"),
]

# Irrelevant on purpose: the agent should never use these
DECOYS = {"get_weather", "haiku"}

MODES = agent.MODES  # all six
RUNS = 2  # each question twice, to check the answers repeat


# The prompt asks for True or False, so only how the answer starts counts
def verdict(answer: str, expected: bool) -> str:
    a = answer.strip().lower().replace("*", "")
    said_true = a.startswith(("true", "yes"))
    said_false = a.startswith(("false", "no"))
    if said_true == said_false:
        return "??"
    return "OK" if said_true == expected else "WRONG"


# One question in a fresh session. Returns the answer and the names of the tools/skills used
async def ask(mode: str, text: str) -> tuple[str, list[str]]:
    steps = []

    async def on_step(title, detail):
        steps.append(title.split(": ", 1)[-1])

    session = agent.Session(mode)
    try:
        answer = await asyncio.wait_for(agent.chat(session, text, on_step), timeout=180)
    except Exception as e:
        answer = f"ERROR {type(e).__name__}"
    await session.close()
    return answer, [s for s in steps if s != "connected"]


async def run(model: str):
    agent.OLLAMA_MODEL = model  # switch the model for every call that follows
    print(f"\n######## {model}")

    for mode in MODES:
        score, used, decoys = 0, 0, 0
        for text, expected in CASES:
            for _ in range(RUNS):
                answer, steps = await ask(mode, text)
                v = verdict(answer, expected)
                score += v == "OK"
                used += bool(steps)
                decoys += any(s in DECOYS for s in steps)
                print(f"  {mode:17} {text[:30]:30} {v:5} steps={steps} answer={answer[:100]!r}")
        total = len(CASES) * RUNS
        print(f"  == {mode}: correct {score}/{total}, used tools/skills {used}/{total}, used a decoy {decoys}/{total}")

    # Did the agent pick the right skill?
    score, picked, decoys = 0, 0, 0
    for text, expected, skill in SKILL_CASES:
        for _ in range(RUNS):
            answer, steps = await ask("Agent + Skills", text)
            v = verdict(answer, expected)
            score += v == "OK"
            picked += skill in steps
            decoys += any(s in DECOYS for s in steps)
            print(f"  {'Skill choice':17} {text[:30]:30} {v:5} want={skill} steps={steps} answer={answer[:100]!r}")
    total = len(SKILL_CASES) * RUNS
    print(f"  == Skill choice: correct {score}/{total}, picked the right skill {picked}/{total}, used a decoy {decoys}/{total}")

    # Follow-up demo: which modes remember the first question when asked "Why?"
    for mode in MODES:
        session = agent.Session(mode)
        steps = []

        async def on_step(title, detail):
            steps.append(title.split(": ", 1)[-1])

        a1 = await agent.chat(session, "thirty million", on_step)
        a2 = await agent.chat(session, "Why?", on_step)
        await session.close()
        print(f"  {mode} follow-up: {a1[:40]!r} then Why? -> {a2[:160]!r} steps={steps}")


async def main():
    for model in sys.argv[1:]:
        await run(model)


asyncio.run(main())
