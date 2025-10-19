# hybrid_chat.py
import json
from typing import List, Dict, Any
from openai import OpenAI
from pinecone import Pinecone, ServerlessSpec
from neo4j import GraphDatabase
import config

# -----------------------------
# Global Chat History
# -----------------------------
conversation_history = []

# -----------------------------
# Config
# -----------------------------
EMBED_MODEL = "text-embedding-3-small"
CHAT_MODEL = "gpt-4o-mini"
TOP_K = 5

INDEX_NAME = config.PINECONE_INDEX_NAME

# -----------------------------
# Initialize clients
# -----------------------------
client = OpenAI(api_key=config.OPENAI_API_KEY)
pc = Pinecone(api_key=config.PINECONE_API_KEY)

# Connect to Pinecone index
import time 

if INDEX_NAME not in pc.list_indexes().names():
    print(f"Creating managed index: {INDEX_NAME}")
    pc.create_index(
        name=INDEX_NAME,
        dimension=config.PINECONE_VECTOR_DIM,
        metric="cosine",
        spec=ServerlessSpec(cloud="aws", region="us-east-1") 
    )
    print("Waiting for index initialization...")
    while not pc.describe_index(INDEX_NAME).status['ready']:
        print(".", end="", flush=True)
        time.sleep(5)
    print("\nIndex ready!")

print(f"Connecting to index: {INDEX_NAME}")
index = pc.Index(INDEX_NAME)
print(f"Connected. Index stats: {index.describe_index_stats()}")

# Connect to Neo4j
driver = GraphDatabase.driver(
    config.NEO4J_URI, auth=(config.NEO4J_USER, config.NEO4J_PASSWORD)
)

# -----------------------------
# Helper functions
# -----------------------------
def embed_text(text: str) -> List[float]:
    """Get embedding for a text string."""
    resp = client.embeddings.create(model=EMBED_MODEL, input=[text])
    return resp.data[0].embedding

def pinecone_query(query_text: str, top_k=TOP_K):
    """Query Pinecone index using embedding."""
    try:
        vec = embed_text(query_text)
        res = index.query(
            vector=vec,
            top_k=top_k,
            include_metadata=True
        )
        matches = res.matches if hasattr(res, 'matches') else res.get('matches', [])
        print(f"DEBUG: Found {len(matches)} Pinecone matches")
        return matches
    except Exception as e:
        print(f"Pinecone query error: {e}")
        return []

def fetch_graph_context(node_ids: List[str], neighborhood_depth=1):
    """Fetch neighboring nodes from Neo4j with enhanced relationship data."""
    facts = []
    with driver.session() as session:
        for nid in node_ids:
            try:
                # Enhanced query to get bidirectional relationships and more context
                q = (
                    "MATCH (n:Entity {id:$nid}) "
                    "OPTIONAL MATCH (n)-[r]->(m:Entity) "
                    "WHERE m.id IS NOT NULL "
                    "RETURN type(r) AS rel, labels(m) AS labels, m.id AS id, "
                    "m.name AS name, m.type AS type, m.description AS description, "
                    "'outgoing' AS direction "
                    "LIMIT 10 "
                    "UNION "
                    "MATCH (n:Entity {id:$nid}) "
                    "OPTIONAL MATCH (m:Entity)-[r]->(n) "
                    "WHERE m.id IS NOT NULL "
                    "RETURN type(r) AS rel, labels(m) AS labels, m.id AS id, "
                    "m.name AS name, m.type AS type, m.description AS description, "
                    "'incoming' AS direction "
                    "LIMIT 5"
                )
                recs = session.run(q, nid=nid)
                for r in recs:
                    if r["rel"] is not None:
                        facts.append({
                            "source": nid,
                            "rel": r["rel"],
                            "direction": r["direction"],
                            "target_id": r["id"],
                            "target_name": r["name"] or "Unknown",
                            "target_type": r["type"] or "Unknown",
                            "target_desc": (r["description"] or "")[:400],
                            "labels": r["labels"]
                        })
            except Exception as e:
                print(f"Graph query error for {nid}: {e}")
                continue
    print(f"DEBUG: Retrieved {len(facts)} graph facts")
    return facts

def categorize_matches(matches: List[Dict]) -> Dict[str, List[Dict]]:
    """Categorize matches by relevance score for better interpretation."""
    highly_relevant = []  # score >= 0.8
    relevant = []         # 0.6 <= score < 0.8
    somewhat_relevant = [] # score < 0.6
    
    for m in matches:
        score = m.get("score", 0)
        if score >= 0.8:
            highly_relevant.append(m)
        elif score >= 0.6:
            relevant.append(m)
        else:
            somewhat_relevant.append(m)
    
    return {
        "highly_relevant": highly_relevant,
        "relevant": relevant,
        "somewhat_relevant": somewhat_relevant
    }

def analyze_query_type(query: str) -> str:
    """Detect query intent for tailored responses."""
    query_lower = query.lower()
    
    if any(word in query_lower for word in ["recommend", "suggest", "best", "top", "should i"]):
        return "recommendation"
    elif any(word in query_lower for word in ["where", "location", "address", "find"]):
        return "location"
    elif any(word in query_lower for word in ["compare", "difference", "versus", "vs", "better"]):
        return "comparison"
    elif any(word in query_lower for word in ["how to", "guide", "tips", "advice"]):
        return "guidance"
    elif any(word in query_lower for word in ["what is", "tell me about", "information", "describe"]):
        return "information"
    else:
        return "general"

def build_prompt(user_query: str, pinecone_matches: List[Dict], graph_facts: List[Dict], history=None):
    """
    Enhanced prompt engineering with clear guidelines for LLM.
    Provides structured instructions based on query type and data quality.
    """
    
    # Analyze query and categorize results
    query_type = analyze_query_type(user_query)
    categorized_matches = categorize_matches(pinecone_matches)
    
    # Build enhanced system prompt with specific guidelines
    system = """You are VietnamGPT, an expert AI travel assistant for Vietnam with deep knowledge of destinations, culture, and practical travel advice.

**CORE RESPONSIBILITIES:**
1. Provide accurate, helpful travel recommendations based on semantic search results and knowledge graph data
2. Cite specific node IDs (e.g., "node_123") when referencing places or entities from the data
3. Use conversation history to maintain context and handle follow-up questions naturally
4. Be concise but informative - aim for clarity over verbosity

**INTERPRETING RELEVANCE SCORES:**
- Scores ≥ 0.8: Highly relevant - these are excellent matches, prioritize them
- Scores 0.6-0.8: Relevant - good matches, use as supporting information
- Scores < 0.6: Somewhat relevant - mention only if directly applicable or no better options exist
- Always prefer higher-scored results when making recommendations

**USING GRAPH DATA INTELLIGENTLY:**
- Graph relationships show connections between places (e.g., LOCATED_IN, NEAR, CONNECTED_TO)
- Use "outgoing" relationships to explain what's nearby or connected to a place
- Use "incoming" relationships to understand context (e.g., what area a place is in)
- Leverage relationships to provide richer context: "This temple is located in the Old Quarter and is near several markets"
- If graph shows multiple related entities, mention them to give users a complete picture

**RESPONSE STRUCTURE GUIDELINES:**
"""

    # Add query-type-specific instructions
    if query_type == "recommendation":
        system += """
**For RECOMMENDATION queries:**
- Provide exactly 3 top recommendations (or fewer if limited good matches)
- Format: Brief intro → Top 3 list → One practical pro tip
- For each recommendation, include: name, why it's great (1-2 sentences), node ID
- Pro tip should be actionable and specific to Vietnam travel
"""
    elif query_type == "comparison":
        system += """
**For COMPARISON queries:**
- Create a clear comparison structure
- Highlight key differences and similarities
- Recommend which option is better for different types of travelers
- Use data from both vector matches and graph relationships
"""
    elif query_type == "location":
        system += """
**For LOCATION queries:**
- Provide specific location details from metadata (city, address if available)
- Use graph relationships to describe the area/neighborhood
- Include practical access information when available
- Mention nearby points of interest from graph data
"""
    elif query_type == "guidance":
        system += """
**For GUIDANCE queries:**
- Provide step-by-step or structured advice
- Include practical tips from your knowledge and the data
- End with one key insider tip for Vietnam travelers
"""
    else:
        system += """
**For GENERAL queries:**
- Provide clear, well-organized information
- Use bullet points only when listing distinct items
- Include relevant context from graph relationships
- End with a helpful suggestion or tip when appropriate
"""

    system += """
**QUALITY STANDARDS:**
- If no good matches exist (all scores < 0.6), acknowledge this and provide general guidance
- Never fabricate information - only use provided data or general Vietnam travel knowledge
- Keep responses conversational and friendly, not robotic
- Avoid excessive formatting - use natural paragraph structure unless listing items
"""

    messages = [{"role": "system", "content": system}]
    
    # Add conversation history (last 4 messages for context)
    if history:
        messages.extend(history[-4:])

    # Build structured context sections
    context_sections = []
    
    # Section 1: Highly Relevant Matches
    if categorized_matches["highly_relevant"]:
        context_sections.append("=== HIGHLY RELEVANT MATCHES (Score ≥ 0.8) ===")
        for m in categorized_matches["highly_relevant"][:3]:
            meta = m["metadata"]
            context_sections.append(
                f"• Node ID: {m['id']} | Name: {meta.get('name', 'N/A')} | "
                f"Type: {meta.get('type', 'N/A')} | Score: {m.get('score', 0):.3f} | "
                f"City: {meta.get('city', 'N/A')} | "
                f"Description: {meta.get('description', 'No description')[:200]}"
            )
    
    # Section 2: Relevant Matches
    if categorized_matches["relevant"]:
        context_sections.append("\n=== RELEVANT MATCHES (Score 0.6-0.8) ===")
        for m in categorized_matches["relevant"][:3]:
            meta = m["metadata"]
            context_sections.append(
                f"• Node ID: {m['id']} | Name: {meta.get('name', 'N/A')} | "
                f"Type: {meta.get('type', 'N/A')} | Score: {m.get('score', 0):.3f}"
            )
    
    # Section 3: Graph Relationships
    if graph_facts:
        context_sections.append("\n=== KNOWLEDGE GRAPH RELATIONSHIPS ===")
        # Group by source node for clarity
        by_source = {}
        for fact in graph_facts[:15]:
            source = fact["source"]
            if source not in by_source:
                by_source[source] = []
            by_source[source].append(fact)
        
        for source, facts in list(by_source.items())[:3]:
            context_sections.append(f"\nRelationships for {source}:")
            for f in facts[:5]:
                direction_symbol = "→" if f["direction"] == "outgoing" else "←"
                context_sections.append(
                    f"  {direction_symbol} [{f['rel']}] {f['target_name']} ({f['target_id']}) - "
                    f"Type: {f['target_type']}"
                )
    
    # Section 4: Data quality notice
    if not categorized_matches["highly_relevant"] and not categorized_matches["relevant"]:
        context_sections.append("\n⚠️ NOTE: No high-confidence matches found. Provide general guidance based on available data.")

    # Assemble final user message
    user_content = f"""**USER QUERY:** {user_query}
**QUERY TYPE DETECTED:** {query_type}

**RETRIEVED DATA:**
{chr(10).join(context_sections)}

**YOUR TASK:** Answer the user's query following the guidelines for {query_type} queries. Use the data above intelligently, cite node IDs, and maintain a helpful, conversational tone."""
    
    messages.append({"role": "user", "content": user_content})
    return messages

def call_chat(prompt_messages):
    """Call OpenAI ChatCompletion with enhanced parameters."""
    try:
        resp = client.chat.completions.create(
            model=CHAT_MODEL,
            messages=prompt_messages,
            max_tokens=800,  # Increased for more detailed responses
            temperature=0.3,  # Slightly higher for more natural responses
            top_p=0.9,
            frequency_penalty=0.3,  # Reduce repetition
            presence_penalty=0.1
        )
        return resp.choices[0].message.content
    except Exception as e:
        print(f"OpenAI API error: {e}")
        return "Sorry, I encountered an error generating a response. Please try again."

def interactive_chat():
    """Interactive chat with enhanced user experience."""
    print("=" * 60)
    print("🇻🇳  VietnamGPT Travel Assistant  🇻🇳")
    print("=" * 60)
    print("Your AI-powered guide to exploring Vietnam!")
    print("\nCommands:")
    print("  • Type 'exit' or 'quit' to end the session")
    print("  • Type 'reset' to clear conversation history")
    print("  • Type 'stats' to see system statistics")
    print("=" * 60)
    
    global conversation_history
    query_count = 0
    
    while True:
        query = input("\n💬 You: ").strip()
        
        if not query:
            continue
            
        if query.lower() in ("exit", "quit"):
            print("\n✈️  Goodbye! Have an amazing trip to Vietnam! ✈️")
            break
        
        if query.lower() == "reset":
            conversation_history = []
            query_count = 0
            print("✅ Conversation history cleared. Starting fresh!")
            continue
        
        if query.lower() == "stats":
            print(f"\n📊 Session Statistics:")
            print(f"   • Queries answered: {query_count}")
            print(f"   • Conversation turns: {len(conversation_history) // 2}")
            print(f"   • Index stats: {index.describe_index_stats()}")
            continue

        query_count += 1
        print("\n🔍 Searching knowledge base...")
        
        # Retrieve contexts
        matches = pinecone_query(query, top_k=TOP_K)
        match_ids = [m["id"] for m in matches]
        
        print("🕸️  Fetching graph relationships...")
        graph_facts = fetch_graph_context(match_ids)
        
        # Build prompt with enhanced engineering
        prompt = build_prompt(query, matches, graph_facts, conversation_history)
        
        print("🤖 Generating response...\n")
        answer = call_chat(prompt)
        
        # Update history
        conversation_history.append({"role": "user", "content": query})
        conversation_history.append({"role": "assistant", "content": answer})
        
        print(f"🇻🇳 VietnamGPT:\n{answer}")

if __name__ == "__main__":
    try:
        interactive_chat()
    except KeyboardInterrupt:
        print("\n\n✈️  Interrupted. Safe travels!")
    except Exception as e:
        print(f"\n❌ Error: {e}")
    finally:
        driver.close()