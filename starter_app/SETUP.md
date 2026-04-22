# Starter App Setup

## Directory Structure

The starter version has been organized into the `starter_app/` subdirectory:

```
starter_app/
├── mcp_server_starter.py         # MCP server (classification, KB search, email/order data)
├── rag_agent_starter.py          # RAG agent orchestrator (discovers and calls MCP tools)
├── gradio_app_starter.py         # Gradio UI
├── starter_data.json             # Sample emails and orders
├── gradio_starter_styles.css     # Styling
├── README_STARTER.md             # Full documentation
└── SETUP.md                      # This file
```

## Architecture (MCP Best Practices)

- **MCP Server** owns all data and intelligence: classification, PDF knowledge base (ChromaDB), email/order lookup
- **Agent** is a pure orchestrator: discovers tools via `list_tools()`, delegates all data operations to the server
- **Gradio App** provides the UI and calls the agent

## Path References

All path references work from the subdirectory:

- **PDFs**: Loaded by the MCP server from `../knowledge_base_pdfs/` (parent directory)
- **Data**: Loaded by the MCP server from `starter_data.json` (same directory)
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
- MCP server loads 4 PDFs into ChromaDB, plus 4 emails and 4 orders from starter_data.json
- MCP server exposes 5 tools: classify_query, search_knowledge, search_emails, search_orders, list_capabilities
- RAG agent discovers tools at startup and uses orchestrator pattern
- Gradio app creates successfully with CSS styling

## Next Steps

See README_STARTER.md for complete documentation and usage examples.
