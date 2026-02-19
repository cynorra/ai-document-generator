import os
import sys

# Windows DLL hell fix: import faiss/numpy first - burada hata verdi faiss ve numpy importlayamiyordu.
try:
    import numpy
    import faiss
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

class StartDocumentRequest(BaseModel):
    topic: str
    document_type: Optional[str] = None
    target_audience: Optional[str] = None
    technical_level: Optional[str] = None
    target_pages: Optional[int] = 30


class UserMessage(BaseModel):
    message: str
    session_id: str

app = FastAPI(
    title="AI Document Generator",
    description="Enterprise seviyesinde AI dokuman olusturma uygulaması - LangGraph ile",
    version="1.0.0"
)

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

# sessionlar
# Ramde once eger ramde yok DB'den bakiyoruz
active_sessions: Dict[str, AgentState] = {}
active_websockets: Dict[str, WebSocket] = {}

def get_session(session_id: str) -> Optional[AgentState]:
    """DB ya da cache(RAM) sesison alma"""
    if session_id in active_sessions:
        return active_sessions[session_id]
    
    # DB den
    state = get_db_service().load_session(session_id)
    if state:
        active_sessions[session_id] = state
        return state
    return None

def save_session(session_id: str, state: AgentState):
    """sessionlari kaydet DB veya RAM"""
    active_sessions[session_id] = state
    # DB kaydet - async yapilabilir ama su anlik boyle kalsin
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
    logger.info(f"WebSocket Connect Attempt: {session_id}")
    await websocket.accept()
    active_websockets[session_id] = websocket
    logger.info(f"WebSocket connected: {session_id}")
    
    try:
        while True:
            # Mesaj al
            data = await websocket.receive_text()
            message_data = json.loads(data)
            
            # Mesajı işle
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
    """Gelen mesajı işler"""
    message_type = message_data.get("type")
    content = message_data.get("content")
    
    logger.info(f"Message from {session_id}: {message_type}")
    
    # Session state varsa al yoksa create
    state = get_session(session_id)
    
    if not state:
        if message_type == "start":
            # yeni dokuman icin session
            topic = content.get("topic")
            state = create_initial_state(topic)
            
            # Dokumanin gereksinimlerini updatele
            state["user_requirements"].update({
                "document_type": content.get("document_type"),
                "target_audience": content.get("target_audience"),
                "technical_level": content.get("technical_level"),
                "target_pages": content.get("target_pages", 30)
            })
            
            save_session(session_id, state)
            
            # bilgi onay gonder
            await websocket.send_json({
                "type": "session_started",
                "session_id": session_id,
                "topic": topic
            })
            
            # workflow baslat
            asyncio.create_task(run_workflow(session_id, websocket))
        elif message_type == "get_state":
            # session yoksa ignorela
            return
        elif message_type == "user_message":
            # Yeni session chat modu  
            state = create_initial_state(topic=None)
            save_session(session_id, state)
            # mesaji isle
        else:
            await websocket.send_json({
                "type": "error",
                "message": "Session not found. Send 'start' message or just start chatting."
            })
            return
    
    state = active_sessions[session_id]
    
    # baska mesaj tiplerini isle
    if message_type == "get_state":
        await send_state_update(session_id, websocket)
        return

    if message_type == "update_title":
        new_title = content.get("title")
        if new_title:
            logger.info(f"Renaming session {session_id} to '{new_title}' via WebSocket")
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
                # content degistiyse word countu tekrar hesapla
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
         # outline icindende sil
         state["outline"] = [
             s for s in state.get("outline", []) # def [] donuyor
             if s["section_id"] != section_id
         ]
         save_session(session_id, state)
         await send_state_update(session_id, websocket)
         return

    if message_type == "reorder_section":
        section_id = content.get("section_id")
        direction = content.get("direction")  # "up" veya "down"
        
        sections = state.get("completed_sections", [])
        # next le iterator (enumerate) ile index dondururse seciyoruz da secemiyorsak def -1 dondurmeye yariyor
        idx = next((i for i, s in enumerate(sections) if s["section_id"] == section_id), -1)
        
        if idx != -1:
            new_idx = idx - 1 if direction == "up" else idx + 1
            if 0 <= new_idx < len(sections):
                # completed_sections icinde yer degistir
                sections[idx], sections[new_idx] = sections[new_idx], sections[idx]
                state["completed_sections"] = sections
                
                # outline icindede yer degistir (varsa)
                outline = state.get("outline", [])
                o_idx = next((i for i, s in enumerate(outline) if s["section_id"] == section_id), -1)
                # Not: Bazı bölümler tamamlanmamışsa, ana hatlar completed_sections ile birebir eşleşmeyebilir burası onun icin.
                # Ama genellikle tutarlılar. Anahatlarda da değişiklik yapmayı deneyeceğiz.
                if o_idx != -1:
                    # bu kisim benzer icerik uretmemesi icin
                    # outline icinde komsu bulmaya calis
                    # bu kisim biraz karisik ama genelde tutarlilar 
                    # basitleştirilmiş varsayım: tamamlanan bölümleri yeniden sıralarsak, kullanıcı sıralı olmasını bekler.
                    # biz sadece outline icinde komsu bulmaya calisiyoruz
                    
                    # en iyi yontem: bu kismi duzeltmek icin 
                    # Şimdilik daha basit bir çözüm: Eğer varsa, ana hat üzerindeki muhtemel komşuyu değiştirmeniz yeterli.

                    o_new_idx = o_idx - 1 if direction == "up" else o_idx + 1
                    if 0 <= o_new_idx < len(outline):
                         outline[idx], outline[new_idx] = outline[new_idx], outline[idx]
                         state["outline"] = outline
            
                save_session(session_id, state)
                await send_state_update(session_id, websocket)
        return

    if message_type == "approve_section":
        section_id = content.get("section_id")
        print(f"DEBUG: Received manual approval for section: {section_id}")
        logger.info(f"Received manual approval for section: {section_id}")
        
        # Section'i approvele
        completed_sections = state.get("completed_sections", [])
        
        for i, section in enumerate(completed_sections):
            # dict ve object tiplerini handle et
            s_id = section.get("section_id") if isinstance(section, dict) else getattr(section, "section_id", None)
            
            logger.info(f"Checking section {i}: {s_id} against {section_id}")
            
            if str(s_id) == str(section_id): # string karsilastirma
                if isinstance(section, dict):
                    completed_sections[i]["approved"] = True
                else:
                    setattr(completed_sections[i], "approved", True)
                
                section_found = True
                logger.info(f"Section {section_id} marked as approved at index {i}.")
                break
        
        if not section_found:
             logger.warning(f"Section {section_id} not found in completed_sections: {[s.get('section_id') for s in completed_sections]}")

        # 2. Bunun beklediğimiz section olup olmadığını kontrol etmek icin - user reqe gore yani, karsiliyor mu
        current_pending = state.get("pending_user_approval")
        if current_pending == f"section_{section_id}":
            state["pending_user_approval"] = None
            logger.info("Resuming workflow from manual approval...")
            asyncio.create_task(run_workflow(session_id, websocket))
            
        save_session(session_id, state)
        await send_state_update(session_id, websocket)
        return

    if message_type == "user_message":
        state["conversation_history"].append({
            "role": "user",
            "content": content,
            "timestamp": datetime.now().isoformat()
        })
        
        # approvals icin check
        if state["current_phase"] == "chat":
            await process_chat_turn(session_id, state, websocket)
            return

        # Onayların kontrolü (sohbet aşamasında değilse)
        pending = state.get("pending_user_approval")
        
        if pending:
            # Kullanıcıdan bir cevap geldi, bunu isleyelim
            # Once geri bildirim
            await websocket.send_json({"type": "thought_stream", "content": "Processing your input..."})
            await websocket.send_json({"type": "thought_stream_end"})
            
            # 1. Onay kelimeleri kontrolü
            if "approve" in content.lower() or "yes" in content.lower():
                if pending == "outline":
                    state["outline_approved"] = True
                    state["pending_user_approval"] = None
                    save_session(session_id, state)
                    await send_state_update(session_id, websocket)
                    asyncio.create_task(run_workflow(session_id, websocket))
                    return
                elif pending.startswith("section_"):
                    section_id = pending.replace("section_", "")
                    completed_sections = state.get("completed_sections", [])
                    for section in completed_sections:
                        # Handle dict vs object
                        s_id = section.get("section_id") if isinstance(section, dict) else getattr(section, "section_id", None)
                        if str(s_id) == str(section_id):
                            if isinstance(section, dict):
                                section["approved"] = True
                            else:
                                setattr(section, "approved", True)
                            break
                    
                    state["pending_user_approval"] = None
                    save_session(session_id, state)
                    await send_state_update(session_id, websocket)
                    asyncio.create_task(run_workflow(session_id, websocket))
                    return
            
            # 2. Onay degilse bile (örn: gereksinim detayi, revizyon istegi) Workflow'a gonder
            # Workflow (Agentlar) bu mesaji son user_message'dan alip yorumlayacaktir.
            logger.info(f"Received input during pending '{pending}'. Triggering workflow to handle it.")
            asyncio.create_task(run_workflow(session_id, websocket))
        
        else:
             # Bekleyen bir onay yok. Side chat (sohbet)
             await process_workflow_side_chat(session_id, state, websocket)
        
        # state i guncelle
        await send_state_update(session_id, websocket)






async def analyze_intent(message: str, history: List[Dict]) -> Optional[str]:
    """Kullanıcının belge oluşturmak isteyip istemediğini analiz edin. Eğer istiyorsa konu başlığını, aksi takdirde boş değer döndürür"""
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
            messages=history[-5:] + [{"role": "user", "content": prompt}], # Limit history further to 5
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
    """İş akışı aşaması SIRASINDA gerçekleşen sohbet mesajlarını (side chat, chatleşme değil) ele alın."""
    llm = get_llm_service()
    
    current_phase = state.get("current_phase", "unknown")
    pending = state.get("pending_user_approval")
    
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
            messages=state["conversation_history"][-5:],  # Limit context to avoid 413 / Token limits
            system_prompt=system_prompt,
            use_fast_model=True
        ):
            await websocket.send_json({"type": "thought_stream", "content": chunk})
            full_response += chunk
            
        await websocket.send_json({"type": "thought_stream_end"})
        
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
    """Normal sohbet etkileşimini ele alir."""
    llm = get_llm_service()
    
    last_message = state["conversation_history"][-1]["content"]
    
    # 1. Intent analizi
    topic = await analyze_intent(last_message, state["conversation_history"][:-1])
    
    if topic:
        # Belge olusturma asamasina gec
        state["user_requirements"]["topic"] = topic
        state["current_phase"] = "gathering_requirements"
        save_session(session_id, state)
        
        # Kullaniciyi bilgilendirme 
        initial_msg = f"I see you'd like to create a document about '{topic}'. Let's get started!"
        await websocket.send_json({"type": "thought_stream", "content": initial_msg})
        await websocket.send_json({"type": "thought_stream_end"})
        
        state["conversation_history"].append({
            "role": "assistant", 
            "content": initial_msg,
            "timestamp": datetime.now().isoformat()
        })
        
        # workflow triggerla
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
            messages=state["conversation_history"][-5:], # Limit context
            system_prompt=system_prompt,
            use_fast_model=True
        ):
            await websocket.send_json({"type": "thought_stream", "content": chunk})
            full_response += chunk
            
        await websocket.send_json({"type": "thought_stream_end"})
        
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
    """LangGraph workflow calistir"""
    orchestrator = get_orchestrator()
    state = get_session(session_id)
    if not state:
        logger.error(f"Cannot run workflow: Session {session_id} not found")
        return
    
    try:
        logger.info(f"STARTING workflow for {session_id}")
        logger.info(f"Current State: {state.keys()}")
        
        # Her düğümden gelen güncellemeleri almak için astream kullanıyoruz.
        # Grafı event'lerle çalıştırıyoruz.
        step_count = 0
        async for event in orchestrator.compiled_graph.astream_events(state, version="v2"):
            # TİP 1: LLM token üretiyor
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
                            pass # WebSocket kapanir Her token'ı gerçek zamanlı frontend'e ilet

            # TİP 1.5: Node başladı (Status update)
            if event["event"] == "on_chain_start":
                name = event.get("name")
                if name and name in ["gather_requirements", "research", "plan", "write_sections", "finalize"]:
                     node_messages = {
                        "gather_requirements": "🤔 Analyzing requirements...",
                        "research": "🌐 Starting comprehensive research...",
                        "plan": "📝 Designing document structure...",
                        "write_sections": "✍️ Writing content...",
                        "finalize": "� Finalizing document..."
                    }
                     msg = node_messages.get(name, f"Processing: {name}...")
                     
                     # Thought stream olarak gonder
                     await websocket.send_json({"type": "thought_stream", "content": f"\n> *{msg}*\n"})
                     await websocket.send_json({"type": "thought_stream_end"})

            # TİP 1.8: Tool kullanımı (Özellikle Research için kritik)
            if event["event"] == "on_tool_start":
                tool_name = event.get("name")
                if tool_name and "tavily" in tool_name.lower():
                     # Tavily aramasi basladi
                     await websocket.send_json({"type": "thought_stream", "content": "   - 🔍 Searching web sources...\n"})
            
            if event["event"] == "on_tool_end":
                tool_name = event.get("name")
                if tool_name and "tavily" in tool_name.lower():
                     await websocket.send_json({"type": "thought_stream", "content": "   - ✅ Source found.\n"})


            # TİP 2: Bir node tamamlandı
            if event["event"] == "on_chain_end":
                 if "data" in event and "output" in event["data"]:
                     output = event["data"]["output"]
                     
                     # Bu gerçek bir state güncellemesi mi?
                     if isinstance(output, dict) and "user_requirements" in output:
                        step_count += 1
                        logger.info(f"Graph Node Finished: {event.get('name')}")
                        
                        # state updateyse kaydet
                        save_session(session_id, output)
                        state = output
                        
                        # though stream sonunda
                        await websocket.send_json({"type": "thought_stream_end"})
                        
                        await send_state_update(session_id, websocket)
                        
                        # wait_for_approval node'una ulaştıysa dur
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
    """Frontend'e state gönder"""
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
    """Export islemleri"""
    # Olası döngüsel bağımlılıkları önlemek için importu fonk icinde local aldim. burada hata veriyordu importta onun cozumu icin
    from services.export_service import get_export_service
    
    state = get_session(session_id)
    if not state:
        raise HTTPException(status_code=404, detail="Session not found")
    
    exporter = get_export_service()
    filename = f"document_{session_id}.{format}"
    
    if format == "docx":
        filepath = exporter.export_to_docx(
            state.get("completed_sections", []),
            state.get("user_requirements", {}),
            filename=filename
        )
        return FileResponse(filepath, filename=f"Document_{session_id}.docx", media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document")
    elif format == "pdf":
        filepath = exporter.export_to_pdf(
            state.get("completed_sections", []),
            state.get("user_requirements", {}),
            filename=filename
        )
        return FileResponse(filepath, filename=f"Document_{session_id}.pdf", media_type="application/pdf")
    else:
        raise HTTPException(status_code=400, detail="Invalid format")


# SESSION ENDPOINTLERI

@app.get("/sessions")
async def list_sessions():
    """List all available sessions"""
    sessions = get_db_service().list_sessions()
    return {"sessions": sessions}

@app.delete("/sessions/{session_id}")
# Oturumu siler (RAM + DB + WebSocket)
async def delete_session(session_id: str):
    if session_id in active_sessions:
        del active_sessions[session_id]
        
    # acik baglanti varsa websocket baglantisini da kapat delete ederken
    if session_id in active_websockets:
        await active_websockets[session_id].close()
        del active_websockets[session_id]
        
    get_db_service().delete_session(session_id)
    return {"status": "deleted", "session_id": session_id}

class RenameSessionRequest(BaseModel):
    topic: str

@app.put("/sessions/{session_id}/rename")
async def rename_session(session_id: str, req: RenameSessionRequest):
    state = get_session(session_id)
    if not state:
        raise HTTPException(status_code=404, detail="Session not found")
    
    state["user_requirements"]["topic"] = req.topic
    save_session(session_id, state)
    
    # Oturum aktifse state update
    if session_id in active_websockets:
        await send_state_update(session_id, active_websockets[session_id])
    
    return {"status": "updated", "session_id": session_id, "topic": req.topic}

class CreateSessionRequest(BaseModel):
    topic: Optional[str] = None

@app.post("/sessions/new")
async def create_new_session_endpoint(req: CreateSessionRequest):
    """yeni oturum"""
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
