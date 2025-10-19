import streamlit as st
from datetime import datetime

# Import core functions
try:
    from hybrid_chat import (
        pinecone_query, 
        fetch_graph_context, 
        build_prompt, 
        call_chat, 
        conversation_history
    )
    IMPORTS_SUCCESSFUL = True
except ImportError:
    st.error("❌ Unable to load required modules. Please check your setup.")
    st.stop()

# ============================================================================
# PAGE CONFIG
# ============================================================================
st.set_page_config(
    page_title="VietnamGPT",
    page_icon="🇻🇳",
    layout="centered"
)

# ============================================================================
# SIMPLE CSS
# ============================================================================
st.markdown("""
<style>
    /* Hide Streamlit branding */
    #MainMenu {visibility: hidden;}
    footer {visibility: hidden;}
    header {visibility: hidden;}
    
    /* Clean background */
    .main {
        background-color: #f8f9fa;
    }
    
    /* Header */
    .app-header {
        background: linear-gradient(135deg, #DA251C 0%, #FFCD00 100%);
        padding: 2.5rem;
        border-radius: 20px;
        margin-bottom: 2rem;
        text-align: center;
        box-shadow: 0 5px 15px rgba(0,0,0,0.1);
    }
    
    .app-title {
        color: white;
        font-size: 2.8rem;
        font-weight: 800;
        margin: 0;
        text-shadow: 2px 2px 4px rgba(0,0,0,0.2);
    }
    
    .app-subtitle {
        color: white;
        font-size: 1.1rem;
        margin: 0.8rem 0 0 0;
        opacity: 0.95;
    }
    
    /* Flag decoration */
    .flag-container {
        text-align: center;
        margin: 1rem 0;
    }
    
    .flag-img {
        width: 120px;
        border-radius: 8px;
        box-shadow: 0 3px 10px rgba(0,0,0,0.15);
    }
    
    /* Chat messages */
    .stChatMessage {
        background: white;
        border-radius: 15px;
        padding: 1.2rem;
        margin: 1rem 0;
        box-shadow: 0 2px 8px rgba(0,0,0,0.08);
        border-left: 5px solid #DA251C;
    }
    
    /* Sidebar */
    [data-testid="stSidebar"] {
        background-color: #ffffff;
    }
    
    /* Buttons */
    .stButton button {
        border-radius: 10px;
        font-weight: 600;
        transition: all 0.2s;
    }
</style>
""", unsafe_allow_html=True)

# ============================================================================
# SESSION STATE
# ============================================================================
if "messages" not in st.session_state:
    st.session_state.messages = []

if IMPORTS_SUCCESSFUL and not st.session_state.messages:
    conversation_history.clear()

# ============================================================================
# HEADER WITH FLAGS
# ============================================================================
st.markdown("""
<div class="app-header">
    <div class="app-title">VietnamGPT 🇻🇳</div>
    <div class="app-subtitle">Your AI Travel Assistant for Vietnam</div>
</div>
""", unsafe_allow_html=True)

# ============================================================================
# SIDEBAR
# ============================================================================
with st.sidebar:
    # Flag in sidebar
    st.image("https://upload.wikimedia.org/wikipedia/commons/thumb/2/21/Flag_of_Vietnam.svg/320px-Flag_of_Vietnam.svg.png", 
             use_container_width=True)
    
    st.markdown("---")
    st.markdown("### 🎛️ Controls")
    
    # Clear conversation button
    if st.button("🗑️ Clear Conversation", use_container_width=True, type="primary"):
        st.session_state.messages = []
        conversation_history.clear()
        st.rerun()
    
    st.markdown("---")
    
    # Settings
    st.markdown("### ⚙️ Settings")
    top_k = st.slider("Search depth", 3, 10, 5, help="Number of results to search")
    
    st.markdown("---")
    
    # Conversation stats
    if len(st.session_state.messages) > 0:
        st.markdown("### 📊 Session")
        user_msgs = len([m for m in st.session_state.messages if m["role"] == "user"])
        st.metric("Questions Asked", user_msgs)
        
        st.markdown("---")
        
        # Export conversation
        st.markdown("### 💾 Export")
        conv_text = f"VietnamGPT Conversation\n{datetime.now().strftime('%B %d, %Y %I:%M %p')}\n\n"
        conv_text += "="*50 + "\n\n"
        
        for msg in st.session_state.messages:
            role = "You" if msg["role"] == "user" else "VietnamGPT"
            conv_text += f"{role}:\n{msg['content']}\n\n{'-'*50}\n\n"
        
        st.download_button(
            label="📥 Download Chat",
            data=conv_text,
            file_name=f"vietnam_chat_{datetime.now().strftime('%Y%m%d_%H%M')}.txt",
            mime="text/plain",
            use_container_width=True
        )
    
    st.markdown("---")
    st.caption("💡 Ask me anything about Vietnam!")

# ============================================================================
# CHAT INTERFACE
# ============================================================================

# Display conversation history
for message in st.session_state.messages:
    with st.chat_message(message["role"]):
        st.markdown(message["content"])

# Chat input
if prompt := st.chat_input("Ask me anything about Vietnam..."):
    
    # Validate input
    if len(prompt.strip()) < 2:
        st.warning("Please enter a question")
        st.stop()
    
    # Add user message
    st.session_state.messages.append({"role": "user", "content": prompt})
    
    # Display user message
    with st.chat_message("user"):
        st.markdown(prompt)
    
    # Generate AI response
    with st.chat_message("assistant"):
        with st.spinner("Thinking..."):
            try:
                # Query knowledge base
                matches = pinecone_query(prompt, top_k=top_k)
                match_ids = [m["id"] for m in matches]
                
                # Get graph relationships
                graph_facts = fetch_graph_context(match_ids) if match_ids else []
                
                # Build prompt and get response
                messages = build_prompt(prompt, matches, graph_facts, conversation_history)
                response = call_chat(messages)
                
                # Update conversation history
                conversation_history.append({"role": "user", "content": prompt})
                conversation_history.append({"role": "assistant", "content": response})
                
            except Exception as e:
                response = f"I apologize, but I encountered an error. Please try again."
        
        # Display response
        st.markdown(response)
        st.session_state.messages.append({"role": "assistant", "content": response})

# ============================================================================
# WELCOME MESSAGE (Only when no conversation)
# ============================================================================
if len(st.session_state.messages) == 0:
    st.info("👋 **Welcome!** Ask me anything about traveling in Vietnam - I'm here to help!")
    
    st.markdown("### 💬 Example questions:")
    
    col1, col2 = st.columns(2)
    
    with col1:
        st.markdown("""
        - What are the best places to visit in Hanoi?
        - Recommend Vietnamese dishes I must try
        - Tell me about Ha Long Bay
        - Best time to visit Vietnam?
        """)
    
    with col2:
        st.markdown("""
        - Budget travel tips for Vietnam
        - Traditional festivals in Vietnam
        - How to get around Ho Chi Minh City?
        - Best beaches in Vietnam
        """)
    
    st.markdown("---")
    st.markdown("**🚀 Just type your question below and press Enter to start!**")

# ============================================================================
# FOOTER
# ============================================================================
st.markdown("<br>", unsafe_allow_html=True)
st.caption("🇻🇳 VietnamGPT | Powered by AI | © 2024")