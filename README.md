# AI Doküman Oluşturucu (AI Document Generator)

LangGraph, LangChain ve RAG teknolojileri kullanılarak geliştirilmiş, kurumsal düzeyde doküman üretim sistemi. Bu proje, kullanıcı gereksinimlerine dayalı olarak kapsamlı raporlar, makaleler ve belgeler oluşturmak için çoklu ajan (multi-agent) mimarisini kullanır.

## 🌟 Özellikler

- **Ajan Tabanlı Yapay Zeka Mimarisi**: LangGraph orkestrasyonu ile yönetilen çoklu ajan sistemi.
- **RAG Destekli**: FAISS vektör veritabanı ile anlamsal arama ve bağlam farkındalığı.
- **Web Araştırması**: Tavily entegrasyonu ile güncel bilgilere erişim ve kaynak toplama.
- **Gerçek Zamanlı İşbirliği**: WebSocket tabanlı canlı güncellemeler ve ilerleme takibi.
- **Profesyonel Dışa Aktarım**: Oluşturulan dokümanları DOCX ve PDF formatlarında indirme imkanı.
- **Dinamik Arayüz**: React ve Tailwind CSS ile geliştirilmiş modern ve duyarlı kullanıcı arayüzü.

## 🏗️ Mimari

Sistem, verimli ve tutarlı doküman üretimi için aşağıdaki ajanları koordine eder:

```
Frontend (React) <-> WebSocket <-> Backend (FastAPI + LangGraph)
                                        ├── Planlayıcı Ajan (Planner Agent)
                                        ├── Araştırmacı Ajan (Research Agent)
                                        ├── Yazar Ajan (Writer Agent)
                                        ├── RAG Servisi (FAISS/ChromaDB)
                                        └── LLM Servisi (Groq/OpenAI)
```

### Temel Bileşenler & Ajanlar
- **Planner Agent**: Kullanıcı isteğini analiz eder ve detaylı bir doküman taslağı oluşturur.
- **Research Agent**: Tavily kullanarak her bir bölüm için internetten derinlemesine araştırma yapar.
- **Writer Agent**: Toplanan verileri kullanarak, RAG desteği ile zengin içerikli bölümler yazar.
- **Quality/Editor Agent**: İçeriği dil bilgisi, akıcılık ve tutarlılık açısından denetler.

## 🛠️ Teknoloji Yığını

### Backend
- **Framework**: FastAPI
- **AI/LLM**: LangChain, LangGraph, Groq (Llama 3), OpenAI (Embeddings)
- **Veritabanı**: FAISS (Vektör), SQLite/Supabase (Oturumlar)
- **Araştırma**: Tavily API
- **Doküman İşleme**: python-docx, ReportLab

### Frontend
- **Kütüphane**: React 18
- **Stil**: Tailwind CSS
- **Durum Yönetimi**: Zustand
- **Editör**: TipTap (Zengin metin editörü)
- **Bağlantı**: WebSocket, Axios

## 🚀 Kurulum ve Başlangıç

Projeyi yerel ortamınızda çalıştırmak için aşağıdaki adımları izleyin.

### Gereksinimler
- Python 3.10 veya üzeri
- Node.js 18 veya üzeri
- Groq API Anahtarı (groq.com'dan ücretsiz alınabilir)
- Tavily API Anahtarı (tavily.com'dan alınabilir)
- OpenAI API Anahtarı (Embedding işlemleri için)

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

# Çevre değişkenlerini ayarlama
cp .env.example .env
# .env dosyasını açın ve API anahtarlarınızı girin (GROQ_API_KEY, TAVILY_API_KEY vb.)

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

## 🔑 Çevre Değişkenleri (.env)

Backend için `.env` dosyanız şu formatta olmalıdır:

```env
# LLM Sağlayıcıları
GROQ_API_KEY=gsk_...
OPENAI_API_KEY=sk-...

# Web Araştırma
TAVILY_API_KEY=tvly-...

# Veritabanı & RAG
VECTOR_DB=faiss  # veya chromadb
DATABASE_URL=sqlite:///./data/sessions.db

# Opsiyonel (Supabase & Redis)
SUPABASE_URL=...
SUPABASE_KEY=...
# REDIS_URL=redis://localhost:6379/0

# Model Yapılandırması
PRIMARY_MODEL=llama-3.3-70b-versatile
FAST_MODEL=llama-3.1-8b-instant
EMBEDDING_MODEL=text-embedding-3-small
```

## 📄 Lisans

Bu proje MIT Lisansı altında lisanslanmıştır. Detaylar için `LICENSE` dosyasına bakabilirsiniz.

## 🤝 Katkıda Bulunma

Katkılarınızı bekliyoruz! Lütfen bir "Pull Request" göndermeden önce mevcut sorunları (issues) kontrol edin veya yeni bir özellik önerisi için bir tartışma başlatın.
