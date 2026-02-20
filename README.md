# AI Doküman Oluşturucu (AI Document Generator)

LangGraph, LangChain ve RAG teknolojileri kullanılarak geliştirilmiş, kurumsal düzeyde doküman üretim sistemi. Bu proje, kullanıcı gereksinimlerine dayalı olarak kapsamlı raporlar, makaleler ve belgeler oluşturmak için çoklu ajan (multi-agent) mimarisini kullanır.

## Özellikler

- **Ajan Tabanlı Yapay Zeka Mimarisi**: LangGraph orkestrasyonu ile yönetilen çoklu ajan sistemi.
- **RAG Destekli**: FAISS vektör veritabanı ile anlamsal arama ve bağlam farkındalığı.
- **Web Araştırması**: Tavily entegrasyonu ile güncel bilgilere erişim ve kaynak toplama.
- **Gerçek Zamanlı İşbirliği**: WebSocket tabanlı canlı güncellemeler ve ilerleme takibi.
- **Profesyonel Dışa Aktarım**: Oluşturulan dokümanları DOCX ve PDF formatlarında indirme imkanı.
- **Dinamik Arayüz**: React ve Tailwind CSS ile geliştirilmiş modern ve duyarlı kullanıcı arayüzü.

## Mimari

Sistem, verimli ve tutarlı doküman üretimi için aşağıdaki ajanları koordine eder:

```
Frontend (React) <-> WebSocket <-> Backend (FastAPI + LangGraph)
                                        ├── Planlayıcı Ajan (Planner Agent)
                                        ├── Araştırmacı Ajan (Research Agent)
                                        ├── Yazar Ajan (Writer Agent)
                                        ├── RAG Servisi (FAISS yedek ChromaDB)
                                        └── LLM Servisi (Groq main: llama-3.3-70b-versatile hizli llama-3.1-8b-instant)
```

### Temel Bileşenler & Ajanlar
- **Planner Agent**: Kullanıcı isteğini analiz eder ve detaylı bir doküman taslağı oluşturur.
- **Research Agent**: Tavily kullanarak her bir bölüm için internetten derinlemesine araştırma yapar.
- **Writer Agent**: Toplanan verileri kullanarak, RAG desteği ile zengin içerikli bölümler yazar.
- **Quality/Editor Agent**: İçeriği dil bilgisi, akıcılık ve tutarlılık açısından denetler.

## Teknoloji Yığını

### Backend
- **Framework**: FastAPI
- **AI/LLM**: LangChain, LangGraph, Groq (Llama 3), OpenAI (Embeddings - Opsiyonel) / HuggingFace (Yerel Embeddings)
- **Veritabanı**: FAISS (Vektör), SQLite/Supabase (Oturumlar)
- **Araştırma**: Tavily API
- **Doküman İşleme**: python-docx, ReportLab

### Frontend
- **Kütüphane**: React 18
- **Stil**: Tailwind CSS
- **Durum Yönetimi**: Zustand
- **Editör**: TipTap (Zengin metin editörü)
- **Bağlantı**: WebSocket, Axios

## Veritabanı Şeması (Supabase)

Oturum verileri Supabase (veya yerel JSON) üzerinde aşağıdaki yapıda saklanır:

| Kolon | Veri Tipi | Açıklama |
| :--- | :--- | :--- |
| `session_id` | `TEXT` | Benzersiz oturum kimliği |
| `topic` | `TEXT` | Döküman başlığı |
| `state` | `TEXT` | Base64 ile serileştirilmiş AgentState |
| `updated_at` | `TIMESTAMPTZ` | Son güncelleme zamanı |


## Kurulum ve Başlangıç

Projeyi yerel ortamınızda çalıştırmak için aşağıdaki adımları izleyin.

### Gereksinimler
- Python 3.10 veya üzeri
- Node.js 18 veya üzeri
- Groq API Anahtarı (groq.com'dan ücretsiz alınabilir)
- Tavily API Anahtarı (tavily.com'dan alınabilir)
- OpenAI API Anahtarı (Embedding işlemleri için - Opsiyonel, girilmezse yerel modeller kullanılır)

### 1. Backend Kurulumu

```bash
cd backend

# Sanal ortam oluşturma
python -m venv venv

# Sanal ortamı aktif etme
# Windows için:
venv\Scripts\activate
# Linux/Mac için:
# source venv/bin/activate

# Bağımlılıkları yükleme
pip install -r requirements.txt

# Sunucuyu başlatma
cd src
python main.py
```
Sunucu `http://localhost:8000` adresinde çalışacaktır.

### 2. Frontend Kurulumu

```bash
cd frontend

# Bağımlılıkları yükleme
npm install

# Geliştirme sunucusunu başlatma
npm run dev
```
Uygulama `http://localhost:5173` adresinde çalışacaktır.

## 📝 Kullanım

1. Tarayıcınızda `http://localhost:5173` adresini açın.
2. Sohbet paneline konu başlığınızı veya isteğinizi yazın (Örn: "Blokzincir teknolojisi hakkında 20 sayfalık bir rapor hazırla").
3. Yapay zeka, gereksinimleri netleştirmek için size sorular sorabilir.
4. Oluşturulan taslağı inceleyin ve onaylayın.
5. Ajanların araştırma ve yazma sürecini canlı olarak izleyin.
6. Tamamlanan dokümanı DOCX veya PDF olarak indirin.
