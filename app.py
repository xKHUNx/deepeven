"""Chainlit UI for DeepEven. All the agent code is in agent.py."""
import chainlit as cl

from agent import MODES, Session, available, chat, shown_prompt

# Shown under each mode in the mode picker
MODE_DESCRIPTIONS = {
    "LLM": "One message in, one answer out. No memory, no tools.",
    "Chatbot": "Like LLM, but it remembers the conversation.",
    "Agentic Workflow": "Fixed steps: the LLM extracts the number, then code runs text_to_number → is_even.",
    "Agent": "The LLM decides which tools to call, in what order, and when to stop.",
    "Agent + MCP": "Same agent, but the tools are served by an MCP server.",
    "Agent + Skills": "Same agent, plus skills it loads when it needs them.",
}

# Example messages shown as buttons on an empty chat
STARTERS = [cl.Starter(label=text, message=text) for text in ["42", "thirty million", "-7", "negative three hundred and forty eight million"]]


# The mode picker in the header. Switching mode starts a fresh chat.
@cl.set_chat_profiles
async def chat_profiles():
    return [
        cl.ChatProfile(name=mode, markdown_description=MODE_DESCRIPTIONS[mode], default=(mode == "Agent"), starters=STARTERS)
        for mode in MODES
    ]


def what_it_sees(mode: str, seen: dict | None) -> str:
    """Markdown for the side panel: the prompt, tools and skills the LLM gets in this mode.
    seen=None means the tools aren't known yet (MCP server still starting)."""
    prompt_title = "Prompt for step 1 (the only LLM step)" if mode == "Agentic Workflow" else "System prompt"
    # Quote the prompt as is ("\-" so its skill lines don't turn into a markdown list)
    lines = ["\\" + line if line.startswith("- ") else line for line in shown_prompt(mode).splitlines()]
    md = f"### {prompt_title}\n\n" + "\n".join(f"> {line}" for line in lines)

    md += "\n\n### " + ("MCP tools (from `tools/list`)" if mode == "Agent + MCP" else "Tools")
    if seen is None:
        return md + "\n\n⏳ Starting the MCP server and asking it with `tools/list`..."
    if seen["tools"]:
        md += "\n\n" + "\n".join(f"- `{name}`: {desc}" for name, desc in seen["tools"])
    elif mode == "Agentic Workflow":
        md += "\n\nNone for the LLM. The code runs `text_to_number`, then `is_even`."
    else:
        md += "\n\nNone."

    if seen["skills"]:
        md += "\n\n### Skills\n\nOnly these descriptions are in the prompt:\n\n"
        md += "\n".join(f"- `{name}`: {desc}" for name, desc in seen["skills"])
    return md


# A new chat: a fresh Session (empty memory) in the picked mode
@cl.on_chat_start
async def start():
    mode = cl.user_session.get("chat_profile") or "Agent"
    cl.user_session.set("session", Session(mode))

    # Side panel: what the LLM can see in this mode
    await cl.ElementSidebar.set_title(f"{mode} mode")
    if mode == "Agent + MCP":
        # The server takes a few seconds to start, so show the prompt first
        await cl.ElementSidebar.set_elements([cl.Text(name="What DeepEven can see", content=what_it_sees(mode, None))])
    await cl.ElementSidebar.set_elements([cl.Text(name="What DeepEven can see", content=what_it_sees(mode, await available(mode)))])


# Show every step the agent takes as a collapsible Chainlit step
async def on_step(title: str, detail: str):
    async with cl.Step(name=title, type="tool") as step:
        step.output = detail


# Each message goes through the agent; only the final answer is sent as a reply
@cl.on_message
async def on_message(message: cl.Message):
    answer = await chat(cl.user_session.get("session"), message.content, on_step)
    await cl.Message(content=answer).send()


# Close the MCP connection, if this chat opened one
@cl.on_chat_end
async def end():
    await cl.user_session.get("session").close()
