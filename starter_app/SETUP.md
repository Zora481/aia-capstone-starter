# Starter App Setup

## Directory Structure

The starter version has been organized into the `starter_app/` subdirectory:

```
starter_app/
├── mcp_server_starter.py         # MCP server (classification, KB search)
├── rag_agent_starter.py          # RAG agent orchestrator (discovers and calls MCP tools)
├── gradio_app_starter.py         # Gradio UI
├── gradio_starter_styles.css     # Styling
├── README_STARTER.md             # Full documentation
└── SETUP.md                      # This file
```

## Architecture (MCP Best Practices)

- **MCP Server** owns all data and intelligence: classification, PDF knowledge base (ChromaDB). Built with **FastMCP** — the recommended high-level framework that auto-generates tool schemas from type hints
- **Agent** is a pure orchestrator: discovers tools via `list_tools()`, delegates all data operations to the server
- **Gradio App** provides the UI and calls the agent

## Path References

All path references work from the subdirectory:

- **PDFs**: Loaded by the MCP server from `../knowledge_base_pdfs/` (parent directory)
- **CSS**: Loaded by the Gradio app from `gradio_starter_styles.css` (same directory)

## Running the App

From the project root:
```bash
cd starter_app
python3 gradio_app_starter.py
```

Or with the full path:
```bash
python3 starter_app/gradio_app_starter.py
```

## Testing

All components have been tested and verified:
- MCP server loads 4 PDFs into ChromaDB (split into per-page chunks)
- MCP server exposes 2 tools: classify_query, search_knowledge
- RAG agent discovers tools at startup and uses orchestrator pattern
- Gradio app creates successfully with CSS styling

## Next Steps

See README_STARTER.md for complete documentation and usage examples.
