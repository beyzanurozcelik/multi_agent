import logging
import uuid
import uvicorn
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

# Orkestratörümüzü içeri alıyoruz!
from orchestrator import master_app

# Log ayarları (Terminalde ne olup bittiğini görmek için)
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s"
)
logger = logging.getLogger(__name__)

# FastAPI Uygulamasını Başlatıyoruz
app = FastAPI(
    title="Hukuk Yapay Zeka Orkestratörü API",
    description="Multi-Agent mimarisine sahip zeki hukuk asistanı",
    version="1.0.0"
)

# Frontend'den gelecek isteklere izin vermek için CORS ayarları
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"], # Canlıda burayı sadece kendi frontend domainin yaparsın
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ==========================================================
# 1. VERİ ŞEMALARI (Gelen İstek Formatı)
# ==========================================================
class ChatRequest(BaseModel):
    user_query: str
    file_id: str
    file_path: str
    target_side: str = None # Opsiyonel: Eğer "Davacı" veya "Davalı" olarak soruyorsa (Ajan 5 için)

# ==========================================================
# 2. ENDPOINT: /chat
# ==========================================================
@app.post("/chat")
async def chat_endpoint(request: ChatRequest):
    logger.info(f"Yeni istek geldi! Dosya: {request.file_id} | Soru: {request.user_query}")
    
    # 1. Orkestratör için boş ve temiz bir "SharedState" tepsisi hazırlıyoruz
    request_id = str(uuid.uuid4())
    initial_state = {
        "request_id": request_id,
        "user_query": request.user_query,
        "file_id": request.file_id,
        "file_path": request.file_path,
        "target_side": request.target_side,
        
        "global_state": {
            "status": "PENDING",
            "current_stage": "INITIALIZED",
            "error_log": None
        },
        "routing_state": {
            "selected_path": [],
            "next_agent": None
        },
        "agent_states": {}
    }

    try:
        # 2. ŞEFİ ÇAĞIR: Orkestratörü asenkron olarak çalıştır ve bitmesini bekle
        logger.info("[FastAPI] Orkestratör tetiklendi, ajanların işlemi bekleniyor...")
        final_state = await master_app.ainvoke(initial_state)
        
        # 3. SONUÇLARI TOPLA: İşlemin sonunda hedef hangi ajandı?
        target_agent = final_state.get("routing_state", {}).get("next_agent")
        
        # Hedef ajanın ürettiği son çıktıyı (output) al
        agent_result = final_state.get("agent_states", {}).get(target_agent, {})
        final_answer = agent_result.get("output", "Üzgünüm, bu soruya bir cevap üretilemedi.")
        
        # Hangi yollardan geçtiğini (Örn: router -> agent_1 -> agent_2) görelim
        path_taken = final_state.get("routing_state", {}).get("selected_path", [])

        logger.info(f"[FastAPI] İşlem tamamlandı. Cevaplayan: {target_agent}")

        # 4. MÜŞTERİYE CEVABI DÖN
        return {
            "status": "success",
            "request_id": request_id,
            "handled_by": target_agent,
            "path_taken": path_taken,
            "answer": final_answer
        }

    except Exception as e:
        logger.error(f"[FastAPI] Kritik bir hata oluştu: {e}")
        raise HTTPException(status_code=500, detail=f"Sistem hatası: {str(e)}")

# ==========================================================
# 3. SUNUCUYU BAŞLATMA
# ==========================================================
if __name__ == "__main__":
    logger.info("Sunucu başlatılıyor... (http://localhost:8000)")
    uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=True)