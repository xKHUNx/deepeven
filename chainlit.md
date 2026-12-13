# isEven() with AI 🤖✨

👋✨ Hello, I'm DeepEven 🤖 — an AI-powered agentic system to determine if numbers are even.

Now you can tell your boss you're leveraging AI to solve problems!

Pick a mode from the dropdown at the top to see the same silly task done six different ways:

| Mode | How it works |
|------|-------------|
| LLM | One message in, one answer out. No memory, no tools |
| Chatbot | Same, but it remembers the conversation |
| Agentic Workflow | Fixed steps: LLM extracts the number, code runs `text_to_number` → `is_even` |
| Agent | The LLM decides which tools to call, in what order, and when to stop |
| Agent + MCP | Same agent, tools served by an MCP server |
| Agent + Skills | Same agent, plus skills it loads when it needs them |

💬 Try: "42", "thirty million", "-7" or "are 7, 12 and twenty even?". Then ask "Why?"
