#!/usr/bin/env python3
"""
Starter MCP Server for OmniTech Support
========================================

This starter version demonstrates MCP (Model Context Protocol) best practices:
- The SERVER owns data and intelligence (classification, knowledge search)
- The AGENT is just an orchestrator that discovers and calls tools
- Tools have rich descriptions so agents know how to use them

Architecture (MCP Best Practices):
  ┌─────────────────────────────────────────────────────────┐
  │  MCP Server (this file) - owns data & capabilities      │
  │                                                          │
  │  Tools exposed:                                          │
  │   • classify_query    → categorize customer queries      │
  │   • search_knowledge  → semantic search over PDF docs    │
  └─────────────────────────────────────────────────────────┘

The agent connects via stdio, discovers tools via list_tools(),
and uses the tool descriptions to decide what to call and when.

This server uses FastMCP — the recommended high-level framework
for building MCP servers. FastMCP auto-generates tool schemas from
Python type hints and docstrings, eliminating boilerplate.
"""

import json
import os
import re
import sys
from pathlib import Path
from mcp.server.fastmcp import FastMCP
import chromadb
from chromadb.utils import embedding_functions
import pypdf

# ═══════════════════════════════════════════════════════════════════════════
# SECTION 1: CLASSIFICATION AND KNOWLEDGE BASE
# ═══════════════════════════════════════════════════════════════════════════

# ─── Classification keywords ─────────────────────────────────────────────
# The server owns classification logic — the agent should NOT duplicate this.

CATEGORY_KEYWORDS = {
    "account_security": {
        "keywords": [
            "password", "reset", "login", "account", "locked", "security",
            "authentication", "sign in", "signin", "log in", "2fa", "two-factor"
        ],
        "description": "Account access, passwords, security settings, and authentication issues"
    },
    "device_troubleshooting": {
        "keywords": [
            "won't turn on", "not working", "broken", "device", "repair",
            "troubleshoot", "fix", "error", "crash", "frozen", "battery",
            "charging", "screen", "power", "restart", "reboot"
        ],
        "description": "Hardware problems, device malfunctions, and technical troubleshooting"
    }
}

# Knowledge base directory - where the PDF files live (in parent directory)
KNOWLEDGE_BASE_DIR = Path(__file__).parent.parent / "knowledge_base_pdfs"


# ─── Knowledge base setup (ChromaDB vector store) ────────────────────────
# The server loads PDFs and manages the vector store internally.

def load_pdf_documents():
    """Load and parse PDF documents from knowledge base directory."""
    documents = []

    if not KNOWLEDGE_BASE_DIR.exists():
        print(f"✗ Knowledge base directory not found: {KNOWLEDGE_BASE_DIR}", file=sys.stderr)
        return documents

    print(f"Loading PDFs from: {KNOWLEDGE_BASE_DIR}", file=sys.stderr)

    for filename in os.listdir(KNOWLEDGE_BASE_DIR):
        if not filename.endswith('.pdf'):
            continue

        file_path = KNOWLEDGE_BASE_DIR / filename
        filename_without_ext = filename.replace('.pdf', '')
        try:
            with open(file_path, 'rb') as f:
                pdf_reader = pypdf.PdfReader(f)
                page_count = 0
                for page_num, page in enumerate(pdf_reader.pages, start=1):
                    page_text = page.extract_text() or ""
                    page_text = re.sub(r'\s+', ' ', page_text.strip())

                    # Skip pages with very little text
                    if len(page_text) < 50:
                        continue

                    documents.append({
                        "id": f"{filename_without_ext}_page{page_num}",
                        "text": page_text,
                        "source": filename,
                        "page": page_num
                    })
                    page_count += 1

            print(f"  ✓ Loaded: {filename} ({page_count} pages)", file=sys.stderr)

        except Exception as e:
            print(f"  ✗ Failed to load {filename}: {e}", file=sys.stderr)

    return documents


def setup_vector_store():
    """Set up ChromaDB with PDF documentation for semantic search."""
    chroma_client = chromadb.Client()
    embedding_function = embedding_functions.DefaultEmbeddingFunction()

    # Clear old collection if it exists
    try:
        chroma_client.delete_collection("omnitech_docs_starter")
    except Exception:
        pass

    collection = chroma_client.create_collection(
        name="omnitech_docs_starter",
        embedding_function=embedding_function
    )

    documents = load_pdf_documents()
    if not documents:
        print("✗ No documents loaded! Knowledge search will not work.", file=sys.stderr)
        return collection

    for doc in documents:
        collection.add(
            documents=[doc["text"]],
            metadatas=[{"source": doc["source"], "page": doc["page"]}],
            ids=[doc["id"]]
        )

    print(f"✓ Knowledge base ready: {collection.count()} chunks loaded", file=sys.stderr)
    return collection


# Initialize the vector store at server startup
COLLECTION = setup_vector_store()


# ═══════════════════════════════════════════════════════════════════════════
# SECTION 2: MCP SERVER SETUP — TOOL DEFINITIONS (using FastMCP)
# ═══════════════════════════════════════════════════════════════════════════
#
# FastMCP is the recommended way to build MCP servers. Instead of manually
# defining Tool schemas and routing call_tool() by name, you simply:
#   1. Create a FastMCP instance
#   2. Decorate Python functions with @mcp.tool()
#   3. FastMCP auto-generates schemas from type hints and docstrings
#
# The agent still discovers tools via list_tools() — FastMCP handles that
# automatically. Tool descriptions come from the function docstrings.
# ═══════════════════════════════════════════════════════════════════════════

mcp = FastMCP("omnitech-support-starter")


@mcp.tool()
def classify_query(query: str) -> str:
    """Classify a customer support query into a category.

    Returns the category name, a description of that category,
    and a recommended prompt template for generating responses.
    ALWAYS call this tool first for any customer query to determine
    the appropriate handling workflow.
    Categories: account_security, device_troubleshooting, general_inquiry.

    Args:
        query: The customer's support query to classify
    """
    query_lower = query.lower()

    detected_category = "general_inquiry"
    for category, info in CATEGORY_KEYWORDS.items():
        for keyword in info["keywords"]:
            if keyword in query_lower:
                detected_category = category
                break
        if detected_category != "general_inquiry":
            break

    # Build a category-specific prompt template for the agent to use
    prompt_templates = {
        "account_security": (
            "You are helping with an account security issue. "
            "Prioritize safety: recommend password resets, 2FA, and "
            "warn about phishing. Be reassuring but thorough."
        ),
        "device_troubleshooting": (
            "You are helping troubleshoot a device issue. "
            "Walk through diagnostic steps systematically. "
            "Start simple (restart, check power) before suggesting repairs."
        ),
        "general_inquiry": (
            "You are helping with a general support question. "
            "Use the knowledge base to provide accurate information. "
            "Be friendly and helpful."
        )
    }

    category_desc = CATEGORY_KEYWORDS.get(detected_category, {}).get(
        "description", "General support inquiry"
    )

    result = {
        "category": detected_category,
        "description": category_desc,
        "prompt_template": prompt_templates.get(detected_category, prompt_templates["general_inquiry"]),
        "query": query
    }
    return json.dumps(result, indent=2)


@mcp.tool()
def search_knowledge(query: str, n_results: int = 2) -> str:
    """Search the product knowledge base (PDFs) using semantic similarity.

    Returns relevant documentation passages with source attribution.
    Use this tool to find product information, policies, troubleshooting
    steps, or any factual information about OmniTech products and services.
    Call this AFTER classify_query to retrieve context for the response.

    Args:
        query: The search query — use the customer's question or keywords
        n_results: Number of results to return (default: 2, max: 5)
    """
    n_results = min(n_results, 5)

    if COLLECTION.count() == 0:
        return json.dumps({
            "results": [],
            "message": "Knowledge base is empty — no documents loaded."
        })

    results = COLLECTION.query(
        query_texts=[query],
        n_results=n_results
    )

    if not results['documents'] or not results['documents'][0]:
        return json.dumps({
            "results": [],
            "message": "No relevant documentation found."
        })

    # Build structured results with source attribution
    search_results = []
    for i, doc in enumerate(results['documents'][0]):
        source = results['metadatas'][0][i].get('source', 'Unknown')
        page_num = results['metadatas'][0][i].get('page', 'N/A')
        distance = results['distances'][0][i] if results.get('distances') else None
        search_results.append({
            "source": source,
            "page": page_num,
            "content": doc[:1500],  # Truncate very long docs
            "relevance_score": round(1 - distance, 3) if distance is not None else None
        })

    result = {
        "results": search_results,
        "total_found": len(search_results),
        "query": query
    }
    return json.dumps(result, indent=2)


# ═══════════════════════════════════════════════════════════════════════════
# SECTION 3: MAIN — START THE SERVER
# ═══════════════════════════════════════════════════════════════════════════

if __name__ == "__main__":
    mcp.run()
