# 🇻🇳 VietnamGPT — Hybrid AI Travel Assistant

**VietnamGPT** is a fully functional **Hybrid AI Travel Assistant** that answers user queries about traveling in Vietnam.  
This project was developed as a **technical assignment for the AI Engineer Intern position** at **Blue Enigma**.

---

## 🚀 Overview

The application leverages a **hybrid retrieval system** that combines:

- 🧠 **Vector Search (Pinecone):** Finds semantically relevant travel entities based on the meaning or “vibe” of the query.  
- 🔗 **Knowledge Graph (Neo4j):** Fetches contextual facts and relationships about retrieved entities.  
- 🤖 **LLM Reasoning (OpenAI):** Synthesizes the retrieved data into high-quality, conversational responses.

---

## ✨ Features

- **Hybrid RAG Pipeline:** Combines vector and graph search for accurate, context-rich answers.  
- **Conversation Memory:** Maintains context for natural follow-up questions.  
- **Enhanced Prompt Engineering:** Uses structured, multi-part prompts for high-quality output.  
- **Modern UI:** Clean, interactive, and professional interface built with **Streamlit**.

---

## ⚙️ Setup Instructions

1. Create and Activate Virtual Environment

```bash
# Create a virtual environment
python -m venv venv

# Activate it (Windows)
.\venv\Scripts\Activate.ps1

# Activate it (macOS/Linux)
source venv/bin/activate
```
2. Install Dependencies
```bash
pip install -r requirements.txt
```

💡 Note: If you face dependency issues, run: pip install --upgrade openai httpx

3. Configure API Keys 

The project requires API keys for Neo4j, Pinecone, and OpenAI. A template file (`config.py.sample`) is provided.

1.  Make a copy of the `config.py.sample` file and rename it to `config.py`.
2.  Open your new `config.py` file.
3.  Enter your personal API keys and database credentials in the respective variables.

*(Note: The `config.py` file is included in `.gitignore` and will not be uploaded to GitHub for security.)*

4. Load the Data
Before running the application, load the data into Neo4j and Pinecone.

a. Load Graph Database (Neo4j)
Ensure your Neo4j instance is running (locally or via Aura), then run:
```bash
python load_to_neo4j.py
```

b. Load Vector Database (Pinecone)
This script will use your OpenAI key to generate embeddings and upload them to Pinecone.
```bash
python my_pinecone_script.py
```

5. Run the Streamlit Application
Once the data is loaded, start the main app:
```bash
streamlit run app.py
```

⚠️ If that fails, try:
```bash
python -m streamlit run app.py
```
The app will open automatically in your default web browser.

🧩 Tech Stack

| Component           | Technology         |
| ------------------- | ------------------ |
| **Backend**         | Python, OpenAI API |
| **Vector DB**       | Pinecone           |
| **Graph DB**        | Neo4j              |
| **Frontend**        | Streamlit          |
| **Embedding Model** | OpenAI Embeddings  |

📬 Contact

Author: Bhumik Uppal
Position: AI Engineer Intern (Technical Assignment)
Organization: Blue Enigma