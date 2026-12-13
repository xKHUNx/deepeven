"""DeepEven: the agent, with no UI code.

Any UI calls `chat(session, text, on_step)`. `await on_step(title, detail)` is called
every time something happens (an LLM step, a tool call, a skill load), so the UI
can show it however it likes.
"""
import asyncio
import json
import os
import sys

import requests
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from pydantic import BaseModel, Field

from decoy_tools import get_weather
from number_tools import is_even, text_to_number

# -------------------
# ⚙️ Setup
# -------------------
OLLAMA_API_URL = "http://localhost:11434/api/chat"
# Any Ollama model that supports tool calling works. Pull it first: ollama pull <model>
OLLAMA_MODEL = "qwen3.5:2b"

# The model name saved with each recording (experiments/record_demo.py)
LOCAL_LABEL = "Local (Qwen 3.5 2B)"

SKILLS_DIR = os.path.join(os.path.dirname(__file__), "skills")
MCP_SERVER = os.path.join(os.path.dirname(__file__), "mcp_server.py")

MODES = ["LLM", "Chatbot", "Agentic Workflow", "Agent", "Agent + MCP", "Agent + Skills"]
# The modes where the LLM picks its own tools, in a loop
AGENT_MODES = {"Agent", "Agent + MCP", "Agent + Skills"}

# Safety net so a confused model can't loop forever
MAX_STEPS = 10

# Temperature 0 + a fixed seed: the same question gets (almost) the same answer every time
TEMPERATURE = 0
SEED = 42

# -------------------
# 🧰 Tools
# -------------------
# Each tool's input as a Pydantic model, so its JSON schema is generated for us
class TextToNumberInput(BaseModel):
    text: str = Field(..., description="The number as written, e.g. 'thirty million' or '3 million'")

class IsEvenInput(BaseModel):
    number: int = Field(..., description="The integer to check")

class WeatherInput(BaseModel):
    city: str = Field(..., description="The city, e.g. 'Kuala Lumpur'")

# A tool in the format the LLM API expects: name, description and input schema.
# The LLM never sees the Python code: this description is all it knows about the tool.
def tool_schema(name: str, description: str, model: type[BaseModel]) -> dict:
    return {
        "type": "function",
        "function": {"name": name, "description": description, "parameters": model.model_json_schema()},
    }

# Every local tool. Which ones the LLM actually gets depends on the mode (see local_tools)
tools = [
    tool_schema(
        "text_to_number",
        "Convert a number written in words or digits (e.g. 'thirty million', '3 million') into an integer.",
        TextToNumberInput,
    ),
    tool_schema(
        "is_even",
        "Check if an integer is even. Always pass a plain integer, not a string.",
        IsEvenInput,
    ),
    # A decoy: irrelevant to isEven, to check the agent picks the right tool
    tool_schema(
        "get_weather",
        "Get the current weather for a city.",
        WeatherInput,
    ),
]

def run_tool(fn, args: dict) -> str:
    # Errors go back to the LLM as text, so the agent can see them and try something else
    try:
        return str(fn(**args))
    except Exception as e:
        return f"Error: {e}"

# Tool name -> the Python that runs it. The LLM only sends a name and arguments;
# this is where they turn into a real function call.
TOOL_DISPATCH = {
    "text_to_number": lambda args: run_tool(text_to_number, args),
    "is_even": lambda args: run_tool(is_even, args),
    "get_weather": lambda args: run_tool(get_weather, args),
    "load_skill": lambda args: load_skill(args.get("skill_name", "")),
}

# -------------------
# 📖 Skills
# -------------------
# A skill is a folder with a SKILL.md: a short frontmatter (name + description)
# and the full instructions. The agent only sees the descriptions up front, and
# loads the instructions with load_skill when it decides it needs them.
# Split a SKILL.md into its frontmatter (name, description) and its body (the instructions)
def parse_skill(text: str) -> tuple[dict, str]:
    if not text.startswith("---"):
        return {}, text
    _, frontmatter, body = text.split("---", 2)
    meta = {}
    for line in frontmatter.strip().splitlines():
        key, _, value = line.partition(":")
        meta[key.strip()] = value.strip()
    return meta, body.strip()

# The name and description of every skill: the only part that goes into the system prompt
def list_skills() -> list[dict]:
    skills = []
    for folder in sorted(os.listdir(SKILLS_DIR)):
        path = os.path.join(SKILLS_DIR, folder, "SKILL.md")
        if os.path.isfile(path):
            with open(path, encoding="utf-8") as f:
                meta, _ = parse_skill(f.read())
            skills.append({"name": meta.get("name", folder), "description": meta.get("description", "")})
    return skills

# The load_skill tool: returns a skill's full instructions, only when the LLM asks for them
def load_skill(name: str) -> str:
    path = os.path.join(SKILLS_DIR, name, "SKILL.md")
    if name not in {s["name"] for s in list_skills()} or not os.path.isfile(path):
        return f"Error: no skill named '{name}'"
    with open(path, encoding="utf-8") as f:
        _, body = parse_skill(f.read())
    return body

# load_skill as a tool. The enum limits skill_name to skills that exist
def build_skill_loader_tool() -> dict:
    return {
        "type": "function",
        "function": {
            "name": "load_skill",
            "description": "Load a skill's full instructions. Use it when a skill's description matches the task.",
            "parameters": {
                "type": "object",
                "properties": {"skill_name": {"type": "string", "enum": [s["name"] for s in list_skills()]}},
                "required": ["skill_name"],
            },
        },
    }

# -------------------
# 🔌 MCP Connection
# -------------------
# One connection per chat, opened once and kept open. It lives in its own
# background task because the MCP stdio client must be opened and closed in
# the same task, and UIs often run each message in a different one.
class McpConnection:
    def __init__(self):
        self.tools: list[dict] = []
        self._requests: asyncio.Queue = asyncio.Queue()
        self._ready = asyncio.Event()
        self._error: Exception | None = None
        self._task: asyncio.Task | None = None

    async def open(self):
        self._task = asyncio.create_task(self._run())
        await self._ready.wait()
        if self._error:
            raise self._error

    async def _run(self):
        try:
            server = StdioServerParameters(command=sys.executable, args=[MCP_SERVER])
            async with stdio_client(server) as (read, write):
                async with ClientSession(read, write) as session:
                    await session.initialize()

                    # tools/list: ask the server what it offers, once
                    result = await session.list_tools()
                    self.tools = [
                        {
                            "type": "function",
                            "function": {"name": t.name, "description": t.description, "parameters": t.inputSchema},
                        }
                        for t in result.tools
                    ]
                    self._ready.set()

                    # tools/call: serve calls over the same connection until closed
                    while (request := await self._requests.get()) is not None:
                        name, args, future = request
                        try:
                            future.set_result(await session.call_tool(name, args))
                        except Exception as e:
                            future.set_exception(e)
        except Exception as e:
            self._error = e
            self._ready.set()

    # Hand a tools/call to the background task and wait for its answer
    async def call(self, name: str, args: dict) -> str:
        future = asyncio.get_running_loop().create_future()
        await self._requests.put((name, args, future))
        result = await future
        return result.content[0].text if result.content else ""

    # None tells the background task to stop, which closes the connection
    async def close(self):
        if self._task and not self._task.done():
            await self._requests.put(None)
            await self._task

# -------------------
# 🧠 System Prompts
# -------------------
ANSWER_FORMAT = (
    "When asked whether a number is even, answer ONLY 'True' or 'False'. "
    "For any other question, answer in one short sentence."
)

# The system prompt: the instructions the LLM gets before the user's first message
def build_system_prompt(mode: str) -> str:
    if mode == "Agent + Skills":
        skill_lines = "\n".join(f"- {s['name']}: {s['description']}" for s in list_skills())
        return (
            "You are DeepEven. You decide whether numbers are even.\n"
            "Never guess: use your tools and skills. "
            "Skills are instructions for specific situations. "
            "When a skill's description matches the task, load it with load_skill and follow it.\n"
            f"Available skills:\n{skill_lines}\n"
        ) + ANSWER_FORMAT

    if mode in AGENT_MODES:
        return (
            "You are DeepEven. You decide whether numbers are even.\n"
            "Never guess or do the math yourself: use your tools. "
            "Decide yourself which tools to call, in what order, and when you have enough to answer.\n"
        ) + ANSWER_FORMAT

    # LLM and Chatbot: no tools
    return "You are DeepEven. You decide whether numbers are even.\nYou do NOT have tools or skills.\n" + ANSWER_FORMAT

EXTRACT_PROMPT = (
    "Copy the number from the user's message exactly as written, in digits or words. "
    "Output only the number, nothing else."
)

def shown_prompt(mode: str) -> str:
    # Agentic Workflow mode only uses the LLM for step 1, so show that prompt instead
    return EXTRACT_PROMPT if mode == "Agentic Workflow" else build_system_prompt(mode)

def local_tools(mode: str) -> list:
    # The tools handed to the LLM in the non-MCP agent modes
    if mode == "Agent + Skills":
        # No is_even here: the parity-check skill teaches the LLM to work it out itself
        return [t for t in tools if t["function"]["name"] != "is_even"] + [build_skill_loader_tool()]
    if mode == "Agent":
        return tools
    return []

# Used by the UI side panel and the recordings, not by the agent itself
async def available(mode: str) -> dict:
    """What the LLM can use in this mode: {"tools": [(name, description)], "skills": [...]}."""
    if mode == "Agent + MCP":
        # Ask the server, the same way the agent does (tools/list)
        mcp = McpConnection()
        await mcp.open()
        tool_list = mcp.tools
        await mcp.close()
    else:
        tool_list = local_tools(mode)
    return {
        "tools": [(t["function"]["name"], t["function"]["description"]) for t in tool_list],
        "skills": [(s["name"], s["description"]) for s in list_skills()] if mode == "Agent + Skills" else [],
    }

# -------------------
# 🌐 LLM Calls
# -------------------
# One LLM call: send the whole conversation (plus the tools, if any) and get one message back.
# The message has either text (the answer) or tool_calls (the LLM asking us to run tools).
def call_ollama(messages: list, active_tools: list | None) -> dict:
    payload = {
        "model": OLLAMA_MODEL,
        "messages": messages,
        "stream": False,
        "think": False,  # skip the model's hidden reasoning step, for speed
        "options": {"temperature": TEMPERATURE, "seed": SEED},
    }
    if active_tools:
        payload["tools"] = active_tools
    response = requests.post(OLLAMA_API_URL, json=payload)
    response.raise_for_status()
    return response.json()["message"]

# -------------------
# 💾 Session: everything one chat remembers
# -------------------
class Session:
    def __init__(self, mode: str = "Agent"):
        self.mode = mode
        self.chat_history = [{"role": "system", "content": build_system_prompt(mode)}]
        self.mcp: McpConnection | None = None

    async def call_llm(self, messages: list, active_tools: list | None) -> dict:
        # requests blocks, so run it in a thread to keep the UI responsive
        return await asyncio.to_thread(call_ollama, messages, active_tools)

    async def close(self):
        if self.mcp:
            await self.mcp.close()
            self.mcp = None

# -------------------
# 🔁 The Agent Loop
# -------------------
# The LLM decides what happens next: which tool, in what order, and when to stop.
async def run_agent(session: Session, active_tools: list, execute) -> str:
    for _ in range(MAX_STEPS):
        msg = await session.call_llm(session.chat_history, active_tools)

        if msg.get("tool_calls"):
            # Act: run each tool the LLM asked for.
            # Observe: put each result in the history, then loop so the LLM sees them.
            session.chat_history.append(msg)
            for i, tool_call in enumerate(msg["tool_calls"]):
                name = tool_call["function"]["name"]
                args = tool_call["function"]["arguments"]
                tool_result = await execute(name, args)
                session.chat_history.append({
                    "role": "tool",
                    "tool_call_id": tool_call.get("id", f"call_{i}"),  # Ollama may not send an id
                    "content": tool_result,
                })
            continue

        # No tool calls: the LLM decided it has enough, so its text is the answer
        final_response = msg.get("content") or ""
        session.chat_history.append({"role": "assistant", "content": final_response})
        return final_response

    return f"Gave up after {MAX_STEPS} steps."

# Runs a tool call in this process. Only the tools offered in this mode may run:
# anything else goes back to the LLM as an error.
def make_local_executor(allowed: set[str], on_step):
    async def execute(name: str, args: dict) -> str:
        result = TOOL_DISPATCH[name](args) if name in allowed else f"Error: unknown tool '{name}'"
        title = f"📖 Skill: {args.get('skill_name')}" if name == "load_skill" else f"🔧 Tool: {name}"
        await on_step(title, f"{json.dumps(args)} → {result}")
        return result
    return execute

# Runs a tool call on the MCP server instead (tools/call)
def make_mcp_executor(mcp: McpConnection, on_step):
    async def execute(name: str, args: dict) -> str:
        try:
            result = await mcp.call(name, args)
        except Exception as e:
            result = f"Error: {e}"
        await on_step(f"🔌 MCP tool: {name}", f"tools/call {json.dumps(args)} → {result}")
        return result
    return execute

# -------------------
# 🛤️ The Agentic Workflow
# -------------------
# The code decides the steps. Same fixed path for every message.
async def run_workflow(session: Session, text: str, on_step) -> str:
    msg = await session.call_llm(
        [{"role": "system", "content": EXTRACT_PROMPT}, {"role": "user", "content": text}],
        None,
    )
    extracted = (msg.get("content") or "").strip()
    await on_step("1. LLM: extract the number", f"{text!r} → {extracted!r}")

    try:
        number = text_to_number(extracted)
    except ValueError as e:
        await on_step("2. Code: text_to_number", f"Error: {e}")
        return f"Agentic workflow failed at step 2: {e}"
    await on_step("2. Code: text_to_number", f"{extracted!r} → {number}")

    result = is_even(number)
    await on_step("3. Code: is_even", f"{number} → {result}")
    return str(result)

# -------------------
# 💬 One message in, one answer out
# -------------------
# Used when the caller doesn't want to see the steps
async def _no_step(title: str, detail: str):
    pass

# The one function a UI calls: send a message in the current mode, get the answer back
async def chat(session: Session, text: str, on_step=None) -> str:
    on_step = on_step or _no_step
    user_message = {"role": "user", "content": text}
    mode = session.mode

    if mode == "LLM":
        # No memory: only the system prompt and this one message
        msg = await session.call_llm([session.chat_history[0], user_message], None)
        return msg.get("content") or ""

    if mode == "Chatbot":
        session.chat_history.append(user_message)
        msg = await session.call_llm(session.chat_history, None)
        answer = msg.get("content") or ""
        session.chat_history.append({"role": "assistant", "content": answer})
        return answer

    if mode == "Agentic Workflow":
        return await run_workflow(session, text, on_step)

    # Agent modes
    session.chat_history.append(user_message)
    if mode == "Agent + MCP":
        if not session.mcp:
            session.mcp = McpConnection()
            await session.mcp.open()
            names = ", ".join(t["function"]["name"] for t in session.mcp.tools)
            await on_step("🔌 MCP: connected", f"tools/list → {names}")
        active_tools, execute = session.mcp.tools, make_mcp_executor(session.mcp, on_step)
    elif mode == "Agent + Skills":
        active_tools = local_tools(mode)
        execute = make_local_executor({"text_to_number", "get_weather", "load_skill"}, on_step)
    else:
        active_tools = local_tools(mode)
        execute = make_local_executor({"text_to_number", "is_even", "get_weather"}, on_step)
    return await run_agent(session, active_tools, execute)
