#!/usr/bin/env python3
"""
Starter RAG Agent for OmniTech Support — Orchestrator Pattern
==============================================================

This starter version demonstrates MCP best practices:
- The AGENT is an orchestrator — it discovers tools, builds prompts,
  and routes queries, but does NOT own data or classification logic.
- The MCP SERVER owns all data capabilities (classification, knowledge
  search, email/order lookup).
- Tool descriptions from the server drive the agent's routing decisions.

Key MCP Best Practices Demonstrated:
1. Tool Discovery:  Agent calls list_tools() at startup and uses the
   tool descriptions to understand what the server can do.
2. Tool Descriptions in Prompts:  Available tools are included in the
   LLM prompt so the model knows what context is available.
3. Server-Side Classification:  The agent delegates classification to
   the server's classify_query tool instead of hardcoding keywords.
4. Structured Results:  The agent parses JSON results from tools and
   assembles them into an augmented prompt for the LLM.

Architecture:
  Agent (this file)              MCP Server
  ┌──────────────────┐           ┌──────────────────────────┐
  │  1. Discover      │──list──▶│  Returns tool list with   │
  │     tools         │  tools  │  rich descriptions        │
  │                    │           │                          │
  │  2. Classify       │──call──▶│  classify_query           │
  │     via server    │  tool   │  → returns category +     │
  │                    │           │    prompt template       │
  │                    │           │                          │
  │  3. Retrieve       │──call──▶│  search_knowledge         │
  │     knowledge     │  tool   │  → returns relevant docs  │
  │                    │           │                          │
  │  4. Build prompt   │           │                          │
  │     + call LLM    │           │                          │
  │                    │           │                          │
  │  5. Return        │           │                          │
  │     response      │           │                          │
  └──────────────────┘           └──────────────────────────┘
"""

import os
import re
import json
from pathlib import Path
from huggingface_hub import InferenceClient
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

# ═══════════════════════════════════════════════════════════════════════════
# SECTION 1: CONFIGURATION
# ═══════════════════════════════════════════════════════════════════════════

# Hugging Face setup
HF_TOKEN = os.environ.get("HF_TOKEN", "")
HF_MODEL = "meta-llama/Llama-3.1-8B-Instruct"
HF_CLIENT = InferenceClient(token=HF_TOKEN) if HF_TOKEN else None

if not HF_TOKEN:
    print("WARNING: HF_TOKEN not set. LLM calls will be limited.")
    print("Set it with: export HF_TOKEN='your_token_here'")
    print("Get a token from: https://huggingface.co/settings/tokens")
    print()


# ═══════════════════════════════════════════════════════════════════════════
# SECTION 2: HELPER FUNCTIONS
# ═══════════════════════════════════════════════════════════════════════════

def unwrap_mcp_result(result) -> dict | str:
    """
    Extract and parse data from an MCP tool result.

    MCP tools return a result object with a .content list of TextContent.
    This helper extracts the text and tries to parse it as JSON.
    """
    try:
        text = result.content[0].text
        return json.loads(text)
    except (json.JSONDecodeError, IndexError, AttributeError):
        # Return raw text if not valid JSON
        try:
            return result.content[0].text
        except (IndexError, AttributeError):
            return str(result)


# ═══════════════════════════════════════════════════════════════════════════
# SECTION 3: AGENT CLASS — ORCHESTRATOR
# ═══════════════════════════════════════════════════════════════════════════

class SyncAgent:
    """
    Orchestrator-pattern RAG Agent.

    This agent does NOT own any data or classification logic.
    Instead, it:
    1. Discovers tools from the MCP server at startup
    2. Uses tool descriptions to decide which tools to call
    3. Assembles tool results into an augmented prompt
    4. Sends the prompt to the LLM for response generation
    """

    def __init__(self, verbose: bool = False):
        """Initialize the agent.

        Args:
            verbose: If True, print detailed workflow information (for CLI mode)
        """
        self.verbose = verbose

        # Conversation history for multi-turn context
        self.conversation_history = []
        self.max_history = 3

        # MCP session — set during connect_mcp()
        self.mcp_session = None
        self.mcp_tools = []          # Raw tool objects from server
        self.tool_descriptions = {}  # name → description mapping

    def clear_history(self):
        """Clear conversation history to start fresh."""
        self.conversation_history = []
        if self.verbose:
            print("[HISTORY] Conversation history cleared")

    # ─── MCP Connection ──────────────────────────────────────────────────

    async def connect_mcp(self):
        """
        Connect to the MCP server and discover available tools.

        MCP Best Practice: At startup, the agent calls list_tools() to
        learn what the server can do.  The tool descriptions are stored
        so the agent can include them in LLM prompts and make informed
        routing decisions — no hardcoded knowledge of the server needed.
        """
        server_params = StdioServerParameters(
            command="python3",
            args=["mcp_server_starter.py"],
            env=None
        )

        self.stdio_transport = stdio_client(server_params)
        self.stdio, self.write = await self.stdio_transport.__aenter__()
        self.mcp_session = ClientSession(self.stdio, self.write)

        await self.mcp_session.__aenter__()
        await self.mcp_session.initialize()

        # ── Tool Discovery ────────────────────────────────────────────
        # Fetch all available tools and cache their descriptions.
        response = await self.mcp_session.list_tools()
        self.mcp_tools = response.tools
        self.tool_descriptions = {
            tool.name: tool.description for tool in self.mcp_tools
        }

        if self.verbose:
            print(f"✓ Connected to MCP server")
            print(f"  Discovered {len(self.mcp_tools)} tools:")
            for tool in self.mcp_tools:
                print(f"    • {tool.name}: {tool.description[:80]}...")

    async def cleanup(self):
        """Clean up MCP connection"""
        if self.mcp_session:
            await self.mcp_session.__aexit__(None, None, None)
        if hasattr(self, 'stdio_transport'):
            await self.stdio_transport.__aexit__(None, None, None)

    # ─── MCP Tool Calling ────────────────────────────────────────────────

    async def call_tool(self, tool_name: str, arguments: dict) -> dict | str:
        """
        Call an MCP tool by name and return the parsed result.

        MCP Best Practice: The agent treats tools as opaque services —
        it sends a request and parses the response.  It doesn't need
        to know HOW the tool works internally.
        """
        if not self.mcp_session:
            return {"error": "MCP session not connected"}

        if self.verbose:
            print(f"  → Calling MCP tool: {tool_name}({json.dumps(arguments)})")

        try:
            result = await self.mcp_session.call_tool(tool_name, arguments)
            parsed = unwrap_mcp_result(result)
            if self.verbose:
                if isinstance(parsed, dict):
                    print(f"  ✓ Tool returned structured data")
                else:
                    print(f"  ✓ Tool returned text ({len(str(parsed))} chars)")
            return parsed
        except Exception as e:
            if self.verbose:
                print(f"  ✗ Tool call failed: {e}")
            return {"error": str(e)}

    # ─── Build Tool Summary for Prompts ──────────────────────────────────

    def get_tool_summary(self) -> str:
        """
        Build a summary of available tools for inclusion in the LLM prompt.

        MCP Best Practice: Including tool descriptions in the prompt lets
        the LLM understand what data sources and capabilities were used
        to gather the context it's seeing.
        """
        if not self.tool_descriptions:
            return "No tools available."

        lines = ["Available support tools:"]
        for name, desc in self.tool_descriptions.items():
            lines.append(f"  • {name}: {desc}")
        return "\n".join(lines)

    # ─── LLM Integration ─────────────────────────────────────────────────

    def query_llm(self, prompt: str) -> str:
        """
        Query Hugging Face LLM to generate a response.

        Args:
            prompt: The full prompt including context and question

        Returns:
            LLM's response text
        """
        if not HF_CLIENT:
            return json.dumps({
                "response": "I found relevant information in our knowledge base. However, the AI model is not configured. Please set HF_TOKEN to get AI-generated responses.",
                "action_needed": "none",
                "confidence": 0.5
            })

        try:
            response = HF_CLIENT.chat_completion(
                messages=[{"role": "user", "content": prompt}],
                model=HF_MODEL,
                max_tokens=500,
                temperature=0.7
            )
            return response.choices[0].message.content

        except Exception as e:
            error_msg = str(e)
            if "503" in error_msg or "loading" in error_msg.lower():
                return json.dumps({
                    "response": "The AI model is warming up. Please try again in a moment (this can take 20-30 seconds for the first request).",
                    "action_needed": "none",
                    "confidence": 0.5
                })
            return json.dumps({
                "response": "I encountered an error generating a response. Please try again.",
                "action_needed": "none",
                "confidence": 0.3
            })

    # ─── Main Query Handler (Orchestrator) ───────────────────────────────

    async def query(self, user_message: str) -> str:
        """
        Main query handler — orchestrates the full workflow.

        MCP Best Practice Workflow:
        1. CLASSIFY  → call classify_query tool on the server
        2. RETRIEVE  → call search_knowledge tool on the server
        3. ENRICH    → optionally call search_emails / search_orders
        4. PROMPT    → build augmented prompt with tool results + tool summary
        5. GENERATE  → send to LLM and parse response
        """

        if self.verbose:
            print(f"\n{'='*60}")
            print(f"Processing: {user_message[:50]}...")
            print(f"{'='*60}")

        # ── Step 1: Classify via MCP server ───────────────────────────
        # The agent delegates classification to the server rather than
        # doing it locally.  The server returns a category and a
        # recommended prompt template.
        if self.verbose:
            print(f"\n[STEP 1: CLASSIFY QUERY VIA MCP SERVER]")

        classification = await self.call_tool("classify_query", {"query": user_message})

        category = "general_inquiry"
        prompt_template = "You are a helpful customer support agent."
        if isinstance(classification, dict) and "error" not in classification:
            category = classification.get("category", "general_inquiry")
            prompt_template = classification.get("prompt_template", prompt_template)
            if self.verbose:
                print(f"  → Category: {category}")
                print(f"  → Template: {prompt_template[:60]}...")

        # ── Step 2: Search knowledge base via MCP server ──────────────
        if self.verbose:
            print(f"\n[STEP 2: SEARCH KNOWLEDGE BASE VIA MCP SERVER]")

        knowledge = await self.call_tool("search_knowledge", {"query": user_message})

        knowledge_context = ""
        if isinstance(knowledge, dict) and "results" in knowledge:
            for result in knowledge.get("results", []):
                source = result.get("source", "Unknown")
                content = result.get("content", "")
                knowledge_context += f"[Source: {source}]\n{content}\n\n---\n\n"
            if self.verbose:
                print(f"  ✓ Found {knowledge.get('total_found', 0)} relevant document(s)")
        elif isinstance(knowledge, str):
            knowledge_context = knowledge

        # ── Step 3: Enrich with email/order data if relevant ──────────
        # The agent uses the tool DESCRIPTIONS (from list_tools) to
        # decide whether to call additional tools.
        additional_context = ""
        query_lower = user_message.lower()

        # Check search_emails description for relevance cues
        email_desc = self.tool_descriptions.get("search_emails", "")
        if any(word in query_lower for word in ["email", "conversation", "ticket", "support history"]) or "@" in user_message:
            if self.verbose:
                print(f"\n[STEP 3a: ENRICHING WITH EMAIL DATA]")
            email_match = re.search(r'[\w\.-]+@[\w\.-]+', user_message)
            search_query = email_match.group(0) if email_match else user_message
            email_result = await self.call_tool("search_emails", {"query": search_query})
            if isinstance(email_result, str) and "No emails found" not in email_result:
                additional_context += f"\nCustomer Email History:\n{email_result}\n"

        # Check search_orders description for relevance cues
        if any(word in query_lower for word in ["order", "shipping", "delivery", "tracking", "ord-"]):
            if self.verbose:
                print(f"\n[STEP 3b: ENRICHING WITH ORDER DATA]")
            order_match = re.search(r'ORD-\d+', user_message, re.IGNORECASE)
            search_query = order_match.group(0) if order_match else user_message
            order_result = await self.call_tool("search_orders", {"query": search_query})
            if isinstance(order_result, str) and "No orders found" not in order_result:
                additional_context += f"\nOrder Information:\n{order_result}\n"

        # ── Step 4: Build augmented prompt ────────────────────────────
        # MCP Best Practice: Include the tool summary in the prompt so
        # the LLM knows what data sources were available and used.
        if self.verbose:
            print(f"\n[STEP 4: BUILDING AUGMENTED PROMPT]")
            if self.conversation_history:
                print(f"  → Including {len(self.conversation_history)} previous exchange(s)")
            print(f"  → Sending to Hugging Face LLM ({HF_MODEL})...")

        # Build conversation history context
        history_context = ""
        if self.conversation_history:
            history_lines = []
            for exchange in self.conversation_history[-self.max_history:]:
                history_lines.append(f"Customer: {exchange['user']}")
                history_lines.append(f"Agent: {exchange['assistant']}")
            history_context = "\n".join(history_lines)

        history_section = ""
        if history_context:
            history_section = f"\nPrevious Conversation:\n{history_context}\n"

        # The prompt uses the template from the classification tool
        # and includes the tool summary for transparency
        system_prompt = """{prompt_template}

{tool_summary}

Product Documentation:
{docs}
{context}
{history_section}
Instructions:
- Be friendly, helpful, and professional
- Use the documentation to answer product questions
- If email or order information is provided, use it to give personalized help
- Keep responses concise (2-4 sentences)
- If you don't know something, say so clearly
- Always provide specific, actionable help
- IMPORTANT: When using information from the documentation, cite the source document (e.g., "According to OmniTech_Returns_Policy_2024.pdf...")
- If there is conversation history, use it to provide continuity

Customer Question: {question}

Respond with JSON containing:
- "response": your helpful answer (2-4 sentences) - include source citations when referencing documentation
- "action_needed": "none", "create_ticket", or "escalate"
- "confidence": 0-1

JSON Response:"""

        full_prompt = system_prompt.format(
            prompt_template=prompt_template,
            tool_summary=self.get_tool_summary(),
            docs=knowledge_context,
            context=additional_context,
            history_section=history_section,
            question=user_message
        )

        # ── Step 5: Generate LLM response ────────────────────────────
        llm_response = self.query_llm(full_prompt)

        # Parse response (handle JSON wrapped in markdown)
        result = None
        try:
            result = json.loads(llm_response)
        except json.JSONDecodeError:
            json_match = re.search(r'```(?:json)?\s*(\{.*?\})\s*```', llm_response, re.DOTALL)
            if json_match:
                try:
                    result = json.loads(json_match.group(1))
                except json.JSONDecodeError:
                    pass

            if result is None:
                json_match = re.search(r'\{[^{}]*"response"[^{}]*\}', llm_response, re.DOTALL)
                if json_match:
                    try:
                        result = json.loads(json_match.group(0))
                    except json.JSONDecodeError:
                        pass

            if result is None:
                clean_response = re.sub(r'```(?:json)?|```', '', llm_response).strip()
                result = {
                    "response": clean_response[:500] if len(clean_response) > 500 else clean_response,
                    "action_needed": "none",
                    "confidence": 0.6
                }

        final_response = result.get("response", "I'm sorry, I couldn't generate a proper response.")

        # Save to conversation history
        self.conversation_history.append({
            "user": user_message,
            "assistant": final_response
        })
        if len(self.conversation_history) > self.max_history:
            self.conversation_history = self.conversation_history[-self.max_history:]

        if self.verbose:
            print(f"  ✓ LLM response received and parsed")
            print(f"  → Saved to conversation history ({len(self.conversation_history)}/{self.max_history} exchanges)")
            print(f"\n[WORKFLOW COMPLETE]")
            print(f"{'='*60}\n")

        return final_response


# ═══════════════════════════════════════════════════════════════════════════
# SECTION 4: Interactive mode (when run directly)
# ═══════════════════════════════════════════════════════════════════════════

async def interactive_agent():
    """Run an interactive REPL for querying the RAG agent."""

    print("\n" + "="*60)
    print("OmniTech RAG Agent — Starter Version (Orchestrator Pattern)")
    print("="*60)
    print("\nInitializing agent with verbose output enabled...")
    print("This will show the complete workflow for each query.\n")

    agent = SyncAgent(verbose=True)

    try:
        await agent.connect_mcp()
    except Exception as e:
        print(f"Warning: couldn't connect to MCP server: {e}")

    print("\n" + "-"*60)
    print("Ready! Try these example queries:")
    print("  • 'How do I reset my password?' (→ classify_query → account_security)")
    print("  • 'My device won't turn on' (→ classify_query → device_troubleshooting)")
    print("  • 'Tell me about OmniTech' (→ classify_query → general_inquiry)")
    print("-"*60)
    print("Commands: 'exit'/'quit' to stop, 'clear' to reset history")
    print("Note: The agent remembers your last 3 exchanges for context!")

    try:
        while True:
            try:
                user_input = input("\nYou: ").strip()
            except EOFError:
                break

            if not user_input:
                continue
            if user_input.lower() in ("exit", "quit"):
                break
            if user_input.lower() == "clear":
                agent.clear_history()
                print("Conversation history cleared. Starting fresh!")
                continue

            try:
                response = await agent.query(user_input)
                print(f"Agent: {response}\n")
            except Exception as e:
                print(f"Error processing query: {e}")

    except KeyboardInterrupt:
        print("\nInterrupted by user.")

    finally:
        try:
            await agent.cleanup()
        except Exception:
            pass


if __name__ == "__main__":
    import asyncio
    asyncio.run(interactive_agent())
