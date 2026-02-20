from supabase import create_client, Client
import pickle
import base64
import os
from datetime import datetime
from typing import Optional, Dict, List
from config import settings
from loguru import logger
import json

# Oturumları (sessions) kalıcı olarak saklar.
# hem DB hem local'de save (duruma gore) islemleri yapiyorum
# State karmaşık bir Python nesnesi (datetime, dict, list iç içe)
# JSON bunu direkt saklayamaz
# Çözüm: pickle → base64

class DatabaseService:
    """
    Supabase REST API kullanarak kalıcı oturum saklama servisi.
    """
    
    def __init__(self):
        self.use_supabase = bool(settings.supabase_url and settings.supabase_key)
        
        if self.use_supabase:
            try:
                self.supabase: Client = create_client(settings.supabase_url, settings.supabase_key)
                logger.info("Initialized Supabase Client")
            except Exception as e:
                logger.error(f"Failed to init Supabase client: {e}")
                self.use_supabase = False
        
        # Supabase yapılandırılmamışsa veya hata verirse yerel dosyayı kullan
        self.local_file = os.path.join(os.path.dirname(settings.vector_store_path), "sessions.json")
        os.makedirs(os.path.dirname(self.local_file), exist_ok=True)
        
        if not self.use_supabase:
            logger.warning("Using local file storage (sessions.json) instead of Supabase")

    def save_session(self, session_id: str, state: Dict):
        """Oturumu kaydeder"""
        try:
            # State'i base64 string'e serialize eder çünkü JSON byte'ları saklayamaz
            # AgentState karmaşık nesneler içerdiğinden pickle gerekli
            # base64.b64encode -> Binary → string (sadece ASCII karakterler)
            # picke.dumps -> Python nesnesi → Binary
            # .decode('utf-8') -> string → string (UTF-8)
            serialized = base64.b64encode(pickle.dumps(state)).decode('utf-8')
            
            # metadatadan topic (konu) cikarma
            topic = state.get("user_requirements", {}).get("topic", "Untitled Document")

            data = {
                "session_id": session_id,
                "state": serialized, # Uzun bir base64 string
                "updated_at": datetime.utcnow().isoformat(),
                "topic": topic
            }
            
            if self.use_supabase:
                # Supabase 'sessions' tablosuna ekler veya günceller
                try:
                    self.supabase.table("sessions").upsert(data).execute()
                except Exception as e:
                    logger.warning(f"Supabase save with topic failed (likely missing column), trying fallback: {e}")
                    # topic sütunu eksikse topic'i sil ve tekrar dene
                    fallback_data = data.copy()
                    if "topic" in fallback_data:
                        del fallback_data["topic"]
                    self.supabase.table("sessions").upsert(fallback_data).execute()
            else:
                self._save_local(session_id, data)
                
        except Exception as e:
            logger.error(f"Failed to save session {session_id}: {e}")
            # Supabase tamamen başarısız olursa yerel yedeklemeyi dene
            if self.use_supabase:
                 logger.warning("Supabase save failed completely, trying local fallback")
                 self._save_local(session_id, data)

    def load_session(self, session_id: str) -> Optional[Dict]:
        """Oturum verilerini yükler"""
        try:
            if self.use_supabase:
                response = self.supabase.table("sessions").select("*").eq("session_id", session_id).execute()
                if response.data and len(response.data) > 0:
                    record = response.data[0]
                    serialized = record["state"]
                    return pickle.loads(base64.b64decode(serialized))
            else:
                return self._load_local(session_id)
                
        except Exception as e:
            logger.error(f"Failed to load session {session_id}: {e}")
            # Supabase tamamen başarısız olursa yerel yedeklemeyi dene
            if self.use_supabase:
                 return self._load_local(session_id)
            return None
    
    def list_sessions(self) -> List[Dict]:
        """Tum oturumlari metadatayla gosterir"""
        sessions_list = []
        try:
            if self.use_supabase:
                try:
                    # topic sütunuyla çek
                    response = self.supabase.table("sessions").select("session_id, updated_at, topic").execute()
                    if response.data:
                        sessions_list = response.data
                except Exception as e:
                    # topic sütunu yoksa
                    logger.warning(f"Failed to list with topic, attempting fallback: {e}")
                    try:
                        # topic sütunu olmadan çek
                        response = self.supabase.table("sessions").select("session_id, updated_at, state").execute()
                        if response.data:
                            for record in response.data:
                                topic = "Untitled Document"
                                if "state" in record and record["state"]:
                                    try:
                                        state = pickle.loads(base64.b64decode(record["state"]))
                                        topic = state.get("user_requirements", {}).get("topic", topic)
                                    except:
                                        pass
                                
                                sessions_list.append({
                                    "session_id": record["session_id"],
                                    "updated_at": record["updated_at"],
                                    "topic": topic
                                })
                    except Exception as e2:
                        logger.error(f"Supabase list sessions completely failed: {e2}")
                        
            else:
                # Yerel dosya mantığı (değişmedi)
                if os.path.exists(self.local_file):
                    with open(self.local_file, 'r') as f:
                        data = json.load(f)
                        
                        modified = False
                        for sid, sdata in data.items():
                            topic = sdata.get("topic")
                            
                            if not topic or topic == "Untitled":
                                try:
                                    serialized = sdata.get("state")
                                    if serialized:
                                        state = pickle.loads(base64.b64decode(serialized))
                                        extracted_topic = state.get("user_requirements", {}).get("topic")
                                        if extracted_topic:
                                            topic = extracted_topic
                                            sdata["topic"] = topic
                                            modified = True
                                except Exception:
                                    pass
                            
                            sessions_list.append({
                                "session_id": sid,
                                "updated_at": sdata.get("updated_at"),
                                "topic": topic or "Untitled Document"
                            })
                        
                        # Lazy save islemi - dosya degisti ise kaydet
                        if modified:
                             with open(self.local_file, 'w') as f:
                                json.dump(data, f)

        except Exception as e:
            logger.error(f"Failed to list sessions: {e}")
         
        sessions_list.sort(key=lambda x: x.get("updated_at", ""), reverse=True)
        return sessions_list

    def delete_session(self, session_id: str):
        if self.use_supabase:
            try:
                self.supabase.table("sessions").delete().eq("session_id", session_id).execute()
            except Exception as e:
                logger.error(f"Supabase delete failed (continuing to local delete): {e}")
    
        try:
             self._delete_local(session_id)
        except Exception as e:
             logger.error(f"Local delete failed: {e}")

    def _save_local(self, session_id: str, data: Dict):
        sessions = {}
        if os.path.exists(self.local_file):
            try:
                with open(self.local_file, 'r') as f:
                    sessions = json.load(f)
            except:
                pass
        
        sessions[session_id] = data
        
        with open(self.local_file, 'w') as f:
            json.dump(sessions, f)

    def _load_local(self, session_id: str) -> Optional[Dict]:
        if not os.path.exists(self.local_file):
            return None
            
        try:
            with open(self.local_file, 'r') as f:
                sessions = json.load(f)
                if session_id in sessions:
                    record = sessions[session_id]
                    serialized = record["state"]
                    return pickle.loads(base64.b64decode(serialized))
        except Exception as e:
            logger.error(f"Local load error: {e}")
        return None

    def _delete_local(self, session_id: str):
        """delete from local storage"""
        if not os.path.exists(self.local_file):
            return
            
        try:
            with open(self.local_file, 'r') as f:
                sessions = json.load(f)
            
            if session_id in sessions:
                del sessions[session_id]
                with open(self.local_file, 'w') as f:
                    json.dump(sessions, f)
        except Exception as e:
            logger.error(f"Local delete error: {e}")

_db_service = None

def get_db_service() -> DatabaseService:
    global _db_service
    if _db_service is None:
        _db_service = DatabaseService()
    return _db_service
