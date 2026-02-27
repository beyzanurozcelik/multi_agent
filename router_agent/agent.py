import logging
# json, asyncio, OllamaLLM ve PromptTemplate kütüphanelerini sildik.
# Artık LLM beklemediğimiz için bu düğümde asenkron (async) bekleme yükümüz kalmadı.

# Kendi states dosyamızdan import
from router_agent.utils.states import RouterLocalState

# Yeni yazdığımız semantic router'ı import ediyoruz
# (Dosya yolunu kendi klasör yapına göre düzeltmeyi unutma)
from router_agent.utils.semantic_router import vLLMSemanticRouter

logger = logging.getLogger(__name__)

# --- KRİTİK ADIM ---
# Router'ı UYGULAMA BAŞLADIĞINDA 1 KEZ hafızaya alıyoruz.
logger.info("[Router Agent] Semantic Router modeli RAM'e/GPU'ya yükleniyor...")
semantic_router = vLLMSemanticRouter(threshold=0.55)
logger.info("[Router Agent] Model başarıyla yüklendi ve hazır!")

async def router_agent_node(state: RouterLocalState) -> RouterLocalState:
    logger.info("[Router Agent] Düğüm çalışmaya başladı (Semantic Router ile)...")
    
    user_query = state.get("user_query", "").strip()
    
    state["local_status"] = "PROCESSING"
    state["error_msg"] = None
    state["next_agent"] = None
    state["reason"] = None

    # 1. Boş sorgu kontrolü (Eski mantığını koruyoruz)
    if not user_query:
        logger.info("[Router Agent] Soru bulunamadı. Varsayılan: agent_2_summarizer")
        state["next_agent"] = "agent_2_summarizer"
        state["reason"] = "Kullanıcı sorusu boş, varsayılan ajan seçildi."
        state["local_status"] = "COMPLETED"
        return state

    # 2. Semantic Routing İşlemi
    try:
        # LLM API'sine gitmek yerine lokal RAM'den anında rotayı alıyoruz
        best_route, score = semantic_router.get_route(user_query)
        
        # Eğer sistemde bir "genel_sohbet_agent" kullanmaktan vazgeçersen ve 
        # eşik altı kalan (anlaşılmayan) her şey "agent_2"ye gitsin istersen
        # router class'ındaki fallback değerini "agent_2_summarizer" yapabilirsin.
        state["next_agent"] = best_route
        
        # LLM eskiden uzun uzun gerekçe (reason) yazıyordu. 
        # Artık gerekçemiz, modelin matematiksel güven skoru oldu. Loglarda harika durur.
        state["reason"] = f"Semantic eşleşme ile yönlendirildi (Güven Skoru: {score:.3f})"
        state["local_status"] = "COMPLETED"
        
        logger.info(f"[Router Agent] Karar: {best_route} | Skor: {score:.3f}")
        
    except Exception as e:
        logger.error(f"[Router Agent] HATA: {e}")
        # Hata durumunda sistemin çökmemesi için yine varsayılan ajana atıyoruz
        state["next_agent"] = "agent_2_summarizer"
        state["reason"] = f"Semantic arama sırasında hata oluştu, varsayılana dönüldü. Detay: {str(e)}"
        state["local_status"] = "FAILED"
        state["error_msg"] = str(e)

    return state