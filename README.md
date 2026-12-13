# DeepEven: isEven() with an agent

👋✨ Hello, I'm DeepEven 🤖, an AI-powered agentic system to determine if numbers are even.

This is the code for the blog post [AI Agents for beginners: isEven() with an agent](https://xkhunx.github.io/2026/12/13/ai-agents-for-beginners-iseven). It solves the same silly task six different ways, to show the difference between an LLM, a chatbot, an agentic workflow and an agent, plus tools, MCP and skills.

> ⚠️ This is a **satirical project** for learning. Please don't use AI for isEven(). `x % 2 == 0` is about 250 million times faster.

![DeepEven in Agent mode: asked "thirty million", it calls text_to_number then is_even and answers True. Asked "Why?", it explains that 30,000,000 ends in a zero. The side panel shows the system prompt and tools it can see.](docs/screenshot.png)

## Modes

Pick a mode from the dropdown at the top left of the app:

| Mode | How it works |
|------|-------------|
| LLM | One message in, one answer out. No memory, no tools |
| Chatbot | Same, but it remembers the conversation |
| Agentic Workflow | Fixed steps: the LLM extracts the number, then code runs `text_to_number` → `is_even` |
| Agent | The LLM decides which tools to call, in what order, and when to stop |
| Agent + MCP | Same agent, but the tools are served by an MCP server |
| Agent + Skills | Same agent, but no `is_even` tool: it loads skills that tell it how to work out the answer |

## Getting started

You need:

- **Python 3.12**
- [Ollama](https://ollama.com)

Install the dependencies:

```bash
pip install -r requirements.txt
```

Pull the model. Any Ollama model with tool calling works (change `OLLAMA_MODEL` in `agent.py`), but to replicate the results in the post, use Qwen 3.5 2B. It's about 2.7 GB, small enough to run on a laptop CPU.

```bash
ollama pull qwen3.5:2b
```

Then start the app:

```bash
chainlit run app.py
```

It opens at `http://localhost:8000`. Try "42", "thirty million" or "-7", then ask "Why?".

## Project structure

| File | What it is |
|---|---|
| `agent.py` | Everything about the agent: the modes, the agent loop, the agentic workflow, tools, skills and the MCP client. No UI code |
| `app.py` | The Chainlit UI on top of `agent.py` |
| `number_tools.py` | The plain Python tools: `text_to_number` and `is_even` |
| `decoy_tools.py` | `get_weather`, a deliberately irrelevant tool, to check the agent picks the right one |
| `mcp_server.py` | An MCP server offering the same tools, used in Agent + MCP mode |
| `skills/` | The skills for Agent + Skills mode: `parity-check`, `roman-numerals`, and a decoy `haiku` |
| `chainlit.md` | The Readme popup in the app |
| `experiments/record_demo.py` | Runs every mode on the questions from the post, each followed by "Why?", and saves every step |
| `experiments/compare_models.py` | Scores each mode on a few fixed questions, for one or more Ollama models |
| `experiments/demo_runs.json` | The recording behind the playground in the post |

## Reproducing the results

The post's scorecard and playground come from `experiments/demo_runs.json`. To record a fresh run without overwriting it:

```bash
python experiments/record_demo.py experiments/my_runs.json
```

All modes use temperature 0 and a fixed seed, so you should get **similar** answers, but not always identical ones. As the post found, answers can change after restarting Ollama.

## License

[MIT](LICENSE)
