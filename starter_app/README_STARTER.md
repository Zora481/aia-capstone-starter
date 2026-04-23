# Starter OmniTech Support — MCP Best Practices Edition

This directory contains the **starter version** of the OmniTech support system. It demonstrates MCP best practices using the **orchestrator pattern**: the MCP server owns all data and intelligence, while the agent acts as a lightweight orchestrator.

## What's Different from the Full Solution?

| Feature | Full Solution | Starter Version |
|---------|--------------|-----------------|
| **Complexity** | Production-ready, full-featured | Educational, focused on MCP patterns |
| **MCP Server** | Classification, KB, SQLite, tickets, email/order lookup | Classification + KB search (2 tools) |
| **Agent Role** | Orchestrator + security + metrics | Pure orchestrator (MCP best practices) |
| **UI Tabs** | Chat + 4 debug tabs | Chat only |
| **State Mgmt** | Complex state tracking | Simple chat history |
| **Metrics** | Detailed timing & analytics | None |
| **Use Case** | Deploy to production | Learn MCP best practices |

## MCP Best Practices Demonstrated

1. **Server Owns Data & Intelligence** — Classification and knowledge base search live in the MCP server. The agent never touches ChromaDB or classification keywords directly.

2. **Tool Discovery** — The agent calls `list_tools()` at startup to learn what the server can do. No hardcoded knowledge of the server's internals. The server uses **FastMCP** — the recommended high-level framework — which auto-generates tool schemas from Python type hints and docstrings.

3. **Rich Tool Descriptions** — Each tool has a detailed description that tells the agent when and why to use it. The agent uses these descriptions to make routing decisions.

4. **Tool Descriptions in Prompts** — The agent includes the available tool summary in the LLM prompt, giving the model transparency about what data sources were used.

5. **Structured Results** — Tools return JSON with clear fields, making it easy for the agent to parse and assemble context.

## Files Included

```
mcp_server_starter.py         # MCP server — owns classification and KB search
rag_agent_starter.py          # RAG agent — orchestrator that discovers and calls tools
gradio_app_starter.py         # Clean chat-only Gradio interface
gradio_starter_styles.css     # External CSS for clean styling
README_STARTER.md             # This file
SETUP.md                      # Setup documentation
```

## Quick Start

### 1. Install Dependencies

From the project root directory:
```bash
pip install -r requirements/requirements.txt
```

### 2. Set Your Hugging Face Token

```bash
export HF_TOKEN="your-hf-token-here"
```

Get a free token at: https://huggingface.co/settings/tokens

### 3. Run the Chat Interface

From the project root:
```bash
cd starter_app
python3 gradio_app_starter.py
```

Then open http://localhost:7860 in your browser!

## Understanding Each Component

### MCP Server (`mcp_server_starter.py`)

**What it does:** Owns all data and intelligence — classification and knowledge search.

**MCP Best Practices:**
- Loads and indexes PDFs into ChromaDB internally (the agent never touches the vector store)
- Exposes 2 tools with rich descriptions:
  - `classify_query` — categorizes queries and returns a prompt template
  - `search_knowledge` — semantic search over PDF documentation

**Key Design Principle:** The server is self-contained. If you swap the agent for a different one, the same MCP server works without changes.

**Data:**
- Product knowledge: 4 PDFs split into per-page chunks (~25 chunks) loaded into ChromaDB from `../knowledge_base_pdfs/`

### RAG Agent (`rag_agent_starter.py`)

**What it does:** Acts as a lightweight orchestrator using the MCP protocol.

**MCP Best Practices:**
- **Tool Discovery:** Calls `list_tools()` at startup, caches tool names and descriptions
- **No Hardcoded Logic:** Delegates classification to `classify_query` tool instead of maintaining local keyword lists
- **Tool Summary in Prompts:** Includes `get_tool_summary()` in every LLM prompt so the model knows what tools were used
- **Structured Workflow:** Classify → Search Knowledge → Build Prompt → Generate Response

**Try running it standalone:**
```bash
cd starter_app
python3 rag_agent_starter.py
```

**The orchestrator workflow in `query()`:**
1. Call `classify_query` on the MCP server → get category + prompt template
2. Call `search_knowledge` on the MCP server → get relevant documentation
3. Build augmented prompt using server-provided template + tool summary
4. Send to HF LLM → parse and return response

### Gradio App (`gradio_app_starter.py`)

**What it does:** Provides a clean chat interface

**Features:**
- Simple chatbot UI with professional branding
- Calls `agent.query()` for each message
- Maintains chat history
- Loads CSS from external file (`gradio_starter_styles.css`)

**Example queries to try:**
- "How do I reset my password?" (→ classify_query → account_security → search_knowledge)
- "My device won't turn on" (→ classify_query → device_troubleshooting → search_knowledge)
- "What is your return policy?" (→ classify_query → general_inquiry → search_knowledge)
- "Tell me about OmniTech products" (→ classify_query → general_inquiry → search_knowledge)

## How It All Works Together

```
┌─────────────────────────────────────────────────────────────┐
│                        USER                                  │
│                 (Web Browser)                                │
└────────────────────────┬────────────────────────────────────┘
                         │
                         ▼
┌─────────────────────────────────────────────────────────────┐
│                  GRADIO APP                                  │
│              (gradio_app_starter.py)                         │
│                                                              │
│  • Displays chat interface                                  │
│  • Manages chat history                                     │
│  • Calls agent.query()                                      │
└────────────────────────┬────────────────────────────────────┘
                         │
                         ▼
┌─────────────────────────────────────────────────────────────┐
│               RAG AGENT (Orchestrator)                       │
│              (rag_agent_starter.py)                          │
│                                                              │
│  1. Discover tools ──────────────────────┐                  │
│  2. Classify via server ─────────────────┤                  │
│  3. Search knowledge via server ─────────┤                  │
│  4. Build prompt + call LLM              │                  │
│                                           │                  │
│  (Agent has NO local data or KB)         │                  │
└──────────────────────────────────────────┼──────────────────┘
                                           │ MCP Protocol
                                           │ (stdio/JSON-RPC)
                                           ▼
                         ┌─────────────────────────────────────┐
                         │         MCP SERVER                  │
                         │     (mcp_server_starter.py)         │
                         │                                     │
                         │  • classify_query                   │
                         │    (keyword matching + templates)   │
                         │                                     │
                         │  • search_knowledge                 │
                         │    (ChromaDB over 4 PDF docs)       │
                         └─────────────────────────────────────┘
```

## Learning Path

### Step 1: Understand the MCP Server
1. Open `mcp_server_starter.py`
2. See how `@mcp.tool()` decorators define tools — FastMCP generates schemas from type hints and docstrings
3. See how `classify_query` returns a category AND a prompt template
4. See how `search_knowledge` does semantic search and returns structured JSON

### Step 2: Understand the Agent (Orchestrator)
1. Open `rag_agent_starter.py`
2. See how `connect_mcp()` discovers tools and caches descriptions
3. See how `get_tool_summary()` creates a tool summary for the LLM prompt
4. Follow the workflow in `query()` — every data operation goes through MCP
5. Notice: the agent has NO local ChromaDB, NO keyword lists, NO data

### Step 3: Run the Full System
1. Run `python3 gradio_app_starter.py`
2. Try the example queries
3. Watch the terminal for the MCP tool call workflow
4. Notice how classification and knowledge search happen on the server

### Step 4: Experiment!
- Add a new PDF to `../knowledge_base_pdfs/` and restart — the server picks it up
- Add a new tool to the MCP server and see the agent discover it
- Modify the `classify_query` categories on the server side
- Customize the look by editing `gradio_starter_styles.css`

## Common Questions

**Q: Where is the data stored?**
A:
- ALL data lives in the MCP server: PDFs indexed in ChromaDB
- The agent has NO local data — it gets everything through MCP tool calls
- This is the MCP best practice: server owns data, agent orchestrates

**Q: Why doesn't the agent do classification itself?**
A: MCP best practice says the server should own intelligence about its domain. If classification logic changes, you only update the server — every agent benefits automatically.

**Q: Can I see the MCP tool calls?**
A: Run `python3 rag_agent_starter.py` directly — verbose mode shows every MCP tool call, arguments, and results.

**Q: How is this different from the full solution?**
A: The full solution adds email/order lookup, developer mode, metrics, security monitoring, ticket creation, SQLite, and more. This starter version focuses on demonstrating clean MCP patterns with just two tools.

**Q: Can I deploy this?**
A: This is for learning! Use the full solution files for actual deployment.

**Q: How do I add a new tool?**
A: Add a new `@mcp.tool()` decorated function in `mcp_server_starter.py`. FastMCP auto-generates the schema from your type hints and docstring. The agent will discover it automatically at the next startup.

## Next Steps

Once you understand these starter examples:

1. **Read the full solutions:**
   - `extra/mcp_server_full_solution.txt`
   - `extra/rag_agent_full_solution.txt`
   - `extra/gradio_app_solution.txt`

2. **Explore the differences:**
   - See how email/order lookup tools are added
   - See how metrics and security are added
   - Understand the developer mode features
   - Learn about SQLite integration

3. **Build your own:**
   - Modify these starter examples
   - Add new tools to the MCP server
   - Add new products to the knowledge base
   - Experiment with different prompts

## Troubleshooting

**Error: "HF_TOKEN not set" or model loading slowly**
```bash
export HF_TOKEN="your-hf-token-here"
```
Note: The first request may take 20-30 seconds as the model loads.

**Error: "Module not found: mcp"**
```bash
pip install -r requirements/requirements.txt
```

**Error: "ChromaDB not found"**
```bash
pip install chromadb
```

**Port 7860 already in use:**
```bash
# Edit gradio_app_starter.py and change server_port to 7861 or another port
```

## Summary

This starter version demonstrates MCP best practices:
- **Server owns data**: Classification and vector store live in the server
- **Agent is an orchestrator**: Discovers tools, calls them, assembles context, prompts LLM
- **Rich tool descriptions**: Drive routing decisions without hardcoded logic
- **Tool transparency**: LLM prompt includes what tools were available
- ~350 lines of well-commented code showing the correct MCP architecture
