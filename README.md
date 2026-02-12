# AI Document Generator

Enterprise-grade document generation system using LangGraph, LangChain, and RAG.

## 🌟 Features

- **Agentic AI Architecture**: Multi-agent system with LangGraph orchestration
- **RAG-Powered**: FAISS vector store with semantic search
- **Web Research**: Tavily integration for current information
- **Real-time Collaboration**: WebSocket-based live updates
- **Professional Exports**: DOCX and PDF generation
- **Responsive UI**: React + Tailwind CSS

## 🏗️ Architecture

```
Frontend (React) <-> WebSocket <-> Backend (FastAPI + LangGraph)
                                        ├── Planner Agent
                                        ├── Research Agent
                                        ├── Writer Agent
                                        ├── RAG Service (FAISS)
                                        └── LLM Service (Groq)
```

## 🚀 Quick Start

### Prerequisites

- Python 3.10+
- Node.js 18+
- Groq API Key (free at groq.com)
- Tavily API Key (free tier available)
- OpenAI API Key (for embeddings)

### Backend Setup

```bash
cd backend

# Create virtual environment
python -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate

# Install dependencies
pip install -r requirements.txt

# Setup environment
cp .env.example .env
# Edit .env and add your API keys

# Run server
cd src
python main.py
```

Server will start on http://localhost:8000

### Frontend Setup

```bash
cd frontend

# Install dependencies
npm install

# Run development server
npm run dev
```

Frontend will start on http://localhost:5173

## 📝 Usage

1. Open http://localhost:5173
2. Start a conversation: "I need a 30-page report on blockchain technology"
3. Answer AI's questions to refine requirements
4. Review and approve the outline
5. AI writes sections one by one
6. Review each section and approve or request revisions
7. Export final document as DOCX or PDF

## 🔑 Environment Variables

```env
# LLM
GROQ_API_KEY=your_key_here
OPENAI_API_KEY=your_key_here

# Research
TAVILY_API_KEY=your_key_here

# Vector DB
VECTOR_DB=faiss  # or chromadb, pinecone

# Models
PRIMARY_MODEL=llama-3.1-70b-versatile
FAST_MODEL=llama-3.1-8b-instant
EMBEDDING_MODEL=text-embedding-3-small
```

## 📊 Project Structure

```
backend/
├── src/
│   ├── agents/           # LangChain agents
│   ├── services/         # LLM, Tavily, RAG, Export
│   ├── orchestrator/     # LangGraph workflow
│   └── main.py          # FastAPI app

frontend/
├── src/
│   ├── components/      # React components
│   ├── hooks/           # Custom hooks
│   ├── store/           # Zustand state
│   └── App.jsx         # Main app
```

## 🛠️ Tech Stack

**Backend:**
- FastAPI - Web framework
- LangChain - LLM framework
- LangGraph - Agentic workflows
- Groq - LLM provider (Llama 3.1)
- Tavily - Web research
- FAISS - Vector database
- python-docx - DOCX generation
- ReportLab - PDF generation

**Frontend:**
- React 18
- Tailwind CSS
- Zustand - State management
- TipTap - Rich text editor
- WebSocket - Real-time communication

## 🎯 Key Components

### Agents
- **PlannerAgent**: Creates document outline
- **ResearchAgent**: Conducts web research via Tavily
- **WriterAgent**: Generates content with RAG
- **EditorAgent**: Quality control and revisions
- **QualityAgent**: Assesses content quality

### Services
- **LLMService**: Groq + OpenAI with fallback
- **RAGService**: FAISS vector store + retrieval
- **TavilyService**: Web research
- **ExportService**: DOCX/PDF generation

### LangGraph Workflow
Stateful multi-agent orchestration with:
- Requirements gathering
- Research phase
- Planning/outline
- Section-by-section writing
- User approvals at each step
- Final document assembly

## 📈 Monitoring

- Logging: Loguru
- Metrics: MLflow (optional)
- WebSocket status in UI

## 🔒 Security

- API keys in environment variables
- CORS configuration
- Input validation
- Rate limiting (production)

## 📄 License

MIT

## 🤝 Contributing

Pull requests welcome!

## 📧 Support

For issues, please open a GitHub issue.
