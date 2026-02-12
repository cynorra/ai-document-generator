"""
FastAPI Main Application
"""
import os
import sys

# Windows DLL hell fix: import faiss/numpy first
try:
    import numpy
    import faiss
    print("Pre-imported FAISS and NumPy successfully")
except ImportError as e:
    print(f"Failed to pre-import FAISS/NumPy: {e}")

from fastapi import FastAPI, WebSocket, WebSocketDisconnect, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from pydantic import BaseModel
from typing import Dict, Optional, List

from config import settings
from loguru import logger

from orchestrator.graph_builder import get_orchestrator
from orchestrator.state import AgentState, create_initial_state
import asyncio
import json
from datetime import datetime


# Pydantic models
class StartDocumentRequest(BaseModel):
    topic: str
    document_type: Optional[str] = None
    target_audience: Optional[str] = None
    technical_level: Optional[str] = None
    target_pages: Optional[int] = 30


class UserMessage(BaseModel):
    message: str
    session_id: str


# Create app
app = FastAPI(
    title="AI Document Generator",
    description="Enterprise-grade document generation with LangGraph",
    version="1.0.0"
)

# CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

@app.on_event("startup")
async def startup_event():
    logger.info("Starting up...")
    logger.info(f"Groq API Key Present: {bool(settings.groq_api_key)}")
    logger.info(f"Tavily API Key Present: {bool(settings.tavily_api_key)}")
    logger.info(f"OpenAI API Key Present: {bool(settings.openai_api_key) and 'your_key' not in settings.openai_api_key}")

from services.db_service import get_db_service
from services.llm_service import get_llm_service

# Session storage
# We use a memory cache (active_sessions) backed by SQLite (DatabaseService)
active_sessions: Dict[str, AgentState] = {}
active_websockets: Dict[str, WebSocket] = {}

def get_session(session_id: str) -> Optional[AgentState]:
    """Get session from cache or DB"""
    if session_id in active_sessions:
        return active_sessions[session_id]
    
    # Try loading from DB
    state = get_db_service().load_session(session_id)
    if state:
        active_sessions[session_id] = state
        return state
    return None

def save_session(session_id: str, state: AgentState):
    """Save session to cache and DB"""
    active_sessions[session_id] = state
    # Fire and forget save (could be async in real prod, but SQLite is fast enough for single user)
    get_db_service().save_session(session_id, state)



@app.get("/")
async def root():
    return {
        "message": "AI Document Generator API",
        "version": "1.0.0",
        "status": "running"
    }


@app.get("/health")
async def health():
    return {"status": "healthy", "timestamp": datetime.now().isoformat()}


@app.websocket("/ws/{session_id}")
async def websocket_endpoint(websocket: WebSocket, session_id: str):
    """WebSocket for real-time communication"""
    logger.info(f"WebSocket Connect Attempt: {session_id}")
    await websocket.accept()
    active_websockets[session_id] = websocket
    logger.info(f"WebSocket connected: {session_id}")
    
    try:
        while True:
            # Receive message
            data = await websocket.receive_text()
            message_data = json.loads(data)
            
            # Process message
            await handle_user_message(session_id, message_data, websocket)
            
    except WebSocketDisconnect:
        logger.info(f"WebSocket disconnected: {session_id}")
        if session_id in active_websockets:
            del active_websockets[session_id]


async def handle_user_message(
    session_id: str,
    message_data: Dict,
    websocket: WebSocket
):
    """Handle incoming user message"""
    message_type = message_data.get("type")
    content = message_data.get("content")
    
    logger.info(f"Message from {session_id}: {message_type}")
    
    # Get or create session state
    state = get_session(session_id)
    
    if not state:
        if message_type == "start":
            # Create new document session
            topic = content.get("topic")
            state = create_initial_state(topic)
            
            # Update requirements
            state["user_requirements"].update({
                "document_type": content.get("document_type"),
                "target_audience": content.get("target_audience"),
                "technical_level": content.get("technical_level"),
                "target_pages": content.get("target_pages", 30)
            })
            
            save_session(session_id, state)
            
            # Send acknowledgment
            await websocket.send_json({
                "type": "session_started",
                "session_id": session_id,
                "topic": topic
            })
            
            # Start workflow
            asyncio.create_task(run_workflow(session_id, websocket))
        elif message_type == "get_state":
            # Just ignore if no session exists, frontend treats as new
            return
        elif message_type == "user_message":
            # Implicit new session (Chat Mode)
            state = create_initial_state(topic=None)
            save_session(session_id, state)
            # Proceed to process message
        else:
            await websocket.send_json({
                "type": "error",
                "message": "Session not found. Send 'start' message or just start chatting."
            })
            return
    
    state = active_sessions[session_id]
    
    # Handle different message types
    if message_type == "get_state":
        await send_state_update(session_id, websocket)
        return

    if message_type == "update_title":
        new_title = content.get("title")
        if new_title:
            state["user_requirements"]["topic"] = new_title
            save_session(session_id, state)
            await send_state_update(session_id, websocket)
        return

    if message_type == "update_section":
        section_id = content.get("section_id")
        new_content = content.get("content")
        new_title = content.get("title")
        
        for section in state.get("completed_sections", []):
            if section["section_id"] == section_id:
                if new_content:
                    section["content"] = new_content
                if new_title:
                    section["title"] = new_title
                # Recalculate word count if content changed
                if new_content:
                     section["word_count"] = len(new_content.split())
                break
        
        save_session(session_id, state)
        await send_state_update(session_id, websocket)
        return

    if message_type == "delete_section":
         section_id = content.get("section_id")
         state["completed_sections"] = [
             s for s in state.get("completed_sections", []) 
             if s["section_id"] != section_id
         ]
         # Also remove from outline if present
         state["outline"] = [
             s for s in state.get("outline", [])
             if s["section_id"] != section_id
         ]
         save_session(session_id, state)
         await send_state_update(session_id, websocket)
         return

    if message_type == "reorder_section":
        section_id = content.get("section_id")
        direction = content.get("direction")  # "up" or "down"
        
        sections = state.get("completed_sections", [])
        idx = next((i for i, s in enumerate(sections) if s["section_id"] == section_id), -1)
        
        if idx != -1:
            new_idx = idx - 1 if direction == "up" else idx + 1
            if 0 <= new_idx < len(sections):
                # Swap in completed_sections
                sections[idx], sections[new_idx] = sections[new_idx], sections[idx]
                state["completed_sections"] = sections
                
                # Swap in outline (if applicable)
                outline = state.get("outline", [])
                o_idx = next((i for i, s in enumerate(outline) if s["section_id"] == section_id), -1)
                # Note: Outline might not match completed_sections 1:1 if some are not done, 
                # but usually they are consistent. We'll try to swap in outline too.
                if o_idx != -1:
                    # Find the neighbor in outline processing
                    # This is tricky if outline has more items than completed. 
                    # Simplified assumption: if reordering completed sections, user expects them reordered.
                    # We will just reorder the outline based on the new completed_sections order 
                    # OR we try to find the specific neighbor in outline.
                    
                    # Better approach: Reorder outline to match completed_sections order for those that exist
                    # But simpler for now: just swap likely neighbor in outline if it exists
                    o_new_idx = o_idx - 1 if direction == "up" else o_idx + 1
                    if 0 <= o_new_idx < len(outline):
                         outline[idx], outline[new_idx] = outline[new_idx], outline[idx]
                         state["outline"] = outline
                
                # Save and Update
                save_session(session_id, state)
                await send_state_update(session_id, websocket)
        return

    if message_type == "user_message":
        # User chat message
        state["conversation_history"].append({
            "role": "user",
            "content": content,
            "timestamp": datetime.now().isoformat()
        })
        
        # Check for approvals
        if state["current_phase"] == "chat":
            await process_chat_turn(session_id, state, websocket)
            return

        # Check for approvals (Only if NOT in chat phase)
        if "approve" in content.lower() or "yes" in content.lower():
            if state["pending_user_approval"] == "outline":
                state["outline_approved"] = True
                state["pending_user_approval"] = None
                asyncio.create_task(run_workflow(session_id, websocket))
            elif "section" in state.get("pending_user_approval", ""):
                # Approve current section
                section_id = state["pending_user_approval"].replace("section_", "")
                for section in state["completed_sections"]:
                    if section["section_id"] == section_id:
                        section["approved"] = True
                state["pending_user_approval"] = None
                asyncio.create_task(run_workflow(session_id, websocket))
        
        # Also continue workflow if we provided missing requirements
        # Also continue workflow if we provided missing requirements
        elif state["pending_user_approval"] == "requirements":
             asyncio.create_task(run_workflow(session_id, websocket))
        
        else:
             # User is chatting during workflow (e.g. asking a question, not approving yet)
             await process_workflow_side_chat(session_id, state, websocket)
        
        # Send state update
        await send_state_update(session_id, websocket)






async def analyze_intent(message: str, history: List[Dict]) -> Optional[str]:
    """Analyze if user wants to create a document. Returns topic if yes, else None."""
    llm = get_llm_service()
    
    prompt = f"""Analyze the user's intent. 
    Does the user explicitly want to CREATE, WRITE, or GENERATE a document, report, or article?
    
    Current Message: {message}
    
    If YES, return a JSON with {{"topic": "the topic"}}.
    If NO, return a JSON with {{"topic": null}}.
    
    Only return JSON.
    """
    
    try:
        response = await llm.chat(
            messages=history[-10:] + [{"role": "user", "content": prompt}], # Limit history
            use_fast_model=True,
            temperature=0.0
        )
        
        start = response.find("{")
        end = response.rfind("}") + 1
        if start >= 0 and end > start:
            data = json.loads(response[start:end])
            return data.get("topic")
    except Exception as e:
        logger.error(f"Intent analysis failed: {e}")
    
    return None


async def process_workflow_side_chat(session_id: str, state: AgentState, websocket: WebSocket):
    """Handle chat messages that occur DURING a workflow phase (side conversation)"""
    llm = get_llm_service()
    
    current_phase = state.get("current_phase", "unknown")
    pending = state.get("pending_user_approval")
    
    # System prompt to be helpful but remind user of the current task
    system_prompt = f"""You are an intelligent AI writing assistant working on a document.
    Current Phase: {current_phase}
    Pending Action: {pending if pending else "None"}
    
    The user has sent a message that is NOT a direct approval or command for the workflow.
    Answer their question or chat with them helpfully.
    
    IMPORTANT:
    - If they asked a question about the document, answer it.
    - If they are just chatting, chat back.
    - GENTLY remind them what you are waiting for if there is a pending action (e.g. "I'm still waiting for your approval on the outline...").
    - Do NOT hallucinate that the workflow has advanced. You are just chatting on the side.
    """
    
    full_response = ""
    try:
        async for chunk in llm.chat_stream(
            messages=state["conversation_history"][-10:],  # Limit context to avoid 413
            system_prompt=system_prompt,
            use_fast_model=True
        ):
            await websocket.send_json({"type": "thought_stream", "content": chunk})
            full_response += chunk
            
        await websocket.send_json({"type": "thought_stream_end"})
        
        # Add to history
        state["conversation_history"].append({
            "role": "assistant",
            "content": full_response,
            "timestamp": datetime.now().isoformat()
        })
        save_session(session_id, state)
        
    except Exception as e:
        logger.error(f"Side chat stream failed: {e}")
        await websocket.send_json({
            "type": "error",
            "message": "Failed to generate response."
        })


async def process_chat_turn(session_id: str, state: AgentState, websocket: WebSocket):
    """Handle normal chat interaction"""
    llm = get_llm_service()
    
    last_message = state["conversation_history"][-1]["content"]
    
    # 1. Analyze Intent
    topic = await analyze_intent(last_message, state["conversation_history"][:-1])
    
    if topic:
        # Transition to document generation
        state["user_requirements"]["topic"] = topic
        state["current_phase"] = "gathering_requirements"
        save_session(session_id, state)
        
        # Notify user (streaming a thought)
        initial_msg = f"I see you'd like to create a document about '{topic}'. Let's get started!"
        await websocket.send_json({"type": "thought_stream", "content": initial_msg})
        await websocket.send_json({"type": "thought_stream_end"})
        
        state["conversation_history"].append({
            "role": "assistant", 
            "content": initial_msg,
            "timestamp": datetime.now().isoformat()
        })
        
        # Trigger workflow
        await send_state_update(session_id, websocket)
        await asyncio.create_task(run_workflow(session_id, websocket))
        return

    # 2. Normal Chat Response (Streamed)
    full_response = ""
    
    # System prompt for chat personality
    system_prompt = """You are an intelligent AI writing assistant.
    You can help users by chatting, answering questions, or creating documents.
    If the user just wants to chat, be helpful, witty, and concise.
    If the user asks to write/create/generate something, acknowledging it is enough (the system handles the rest).
    Current Phase: General Chat.
    """
    
    try:
        async for chunk in llm.chat_stream(
            messages=state["conversation_history"][-10:], # Limit context
            system_prompt=system_prompt,
            use_fast_model=True
        ):
            await websocket.send_json({"type": "thought_stream", "content": chunk})
            full_response += chunk
            
        await websocket.send_json({"type": "thought_stream_end"})
        
        # Add to history
        state["conversation_history"].append({
            "role": "assistant",
            "content": full_response,
            "timestamp": datetime.now().isoformat()
        })
        save_session(session_id, state)
        await send_state_update(session_id, websocket)
        
    except Exception as e:
        logger.error(f"Chat stream failed: {e}")
        await websocket.send_json({
            "type": "error",
            "message": "Failed to generate response."
        })


async def run_workflow(session_id: str, websocket: WebSocket):
    """Run the LangGraph workflow"""
    orchestrator = get_orchestrator()
    state = get_session(session_id)
    if not state:
        logger.error(f"Cannot run workflow: Session {session_id} not found")
        return
    
    try:
        logger.info(f"STARTING workflow for {session_id}")
        logger.info(f"Current State: {state.keys()}")
        
        # Stream the graph execution
        # We use astream to get updates from each node
        step_count = 0
        async for event in orchestrator.compiled_graph.astream_events(state, version="v2"):
            # Stream partial updates (thoughts)
            if event["event"] == "on_chat_model_stream":
                if "data" in event and "chunk" in event["data"] and hasattr(event["data"]["chunk"], "content"):
                     content = event["data"]["chunk"].content
                     if content:
                        try:
                            await websocket.send_json({
                                "type": "thought_stream", 
                                "content": content
                            })
                        except Exception:
                            pass # WebSocket might be closed

            # Handle state updates (when nodes finish)
            if event["event"] == "on_chain_end":
                 # Check if it's a node finishing
                 if "data" in event and "output" in event["data"]:
                     output = event["data"]["output"]
                     
                     # Validate if it's a state update (AgentState has user_requirements)
                     if isinstance(output, dict) and "user_requirements" in output:
                        step_count += 1
                        logger.info(f"Graph Node Finished: {event.get('name')}")
                        
                        # Valid state update
                        save_session(session_id, output)
                        state = output
                        
                        # Signal end of thought stream
                        await websocket.send_json({"type": "thought_stream_end"})
                        
                        await send_state_update(session_id, websocket)
                        
                        # Check specific node completions for control flow
                        node_name = event.get("name")
                        if node_name == "wait_for_approval":
                            logger.info(f"Workflow paused for approval: {state.get('pending_user_approval')}")
                            return
                        
                        if state.get("current_phase") in ["completed", "error"]:
                            logger.info("Workflow completed or errored")
                            return

    except Exception as e:
        logger.error(f"Workflow error TRACEBACK: {e}")
        import traceback
        logger.error(traceback.format_exc())
        await websocket.send_json({
            "type": "error",
            "message": str(e)
        })


from orchestrator.state import format_state_for_display

async def send_state_update(session_id: str, websocket: WebSocket):
    """Send state update to client"""
    state = get_session(session_id)
    if not state:
        return
    
    frontend_state = format_state_for_display(state)
    frontend_state["conversation"] = state["conversation_history"][-50:] # Increase msg limit
    
    await websocket.send_json({
        "type": "state_update",
        "data": frontend_state
    })


@app.get("/export/{session_id}/{format}")
async def export_document(session_id: str, format: str):
    """Export document in specified format"""
    # Import locally to avoid circular dependencies if any
    from services.export_service import get_export_service
    
    state = get_session(session_id)
    if not state:
        raise HTTPException(status_code=404, detail="Session not found")
    
    exporter = get_export_service()
    filename = f"document_{session_id}.{format}"
    
    if format == "docx":
        # Generate on demand
        filepath = exporter.export_to_docx(
            state.get("completed_sections", []),
            state.get("user_requirements", {}),
            filename=filename
        )
        return FileResponse(filepath, filename=f"Document_{session_id}.docx", media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document")
    elif format == "pdf":
        # Generate on demand
        filepath = exporter.export_to_pdf(
            state.get("completed_sections", []),
            state.get("user_requirements", {}),
            filename=filename
        )
        return FileResponse(filepath, filename=f"Document_{session_id}.pdf", media_type="application/pdf")
    else:
        raise HTTPException(status_code=400, detail="Invalid format")


# --- Session Management Endpoints ---

@app.get("/sessions")
async def list_sessions():
    """List all available sessions"""
    sessions = get_db_service().list_sessions()
    return {"sessions": sessions}

@app.delete("/sessions/{session_id}")
async def delete_session(session_id: str):
    """Delete a session"""
    if session_id in active_sessions:
        del active_sessions[session_id]
        
    # Also disconnect websocket if active
    if session_id in active_websockets:
        await active_websockets[session_id].close()
        del active_websockets[session_id]
        
    get_db_service().delete_session(session_id)
    return {"status": "deleted", "session_id": session_id}

class CreateSessionRequest(BaseModel):
    topic: Optional[str] = None

@app.post("/sessions/new")
async def create_new_session_endpoint(req: CreateSessionRequest):
    """Create a new session explicitly"""
    new_id = f"session_{int(datetime.now().timestamp() * 1000)}"
    topic = req.topic or "New Document"
    
    state = create_initial_state(topic)
    save_session(new_id, state)
    
    return {
        "session_id": new_id,
        "topic": topic,
        "status": "created"
    }


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(
        "main:app",
        host=settings.host,
        port=settings.port,
        reload=settings.debug
    )
