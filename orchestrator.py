import logging
from langgraph.graph import StateGraph, END

from utils.states import SharedState
from database.create_db import get_metadata_by_file_id

# Bütün ajanlarımızın köprülerini (wrapper) ithal ediyoruz
from router_agent.graph import router_agent_wrapper
from metadata_extractor_agent.graph import metadata_agent_wrapper
from summarizer_agent.graph import summarizer_agent_wrapper

# NOT: Ajan 5 (Legal Task) veya diğer ajanların wrapper'ları hazır oldukça 
# aşağıya ekleyip grafiğe node olarak bağlayabilirsin.
try:
    from legal_task_agent.graph import legal_task_agent_wrapper
    HAS_AGENT_5 = True
except ImportError:
    HAS_AGENT_5 = False

logger = logging.getLogger(__name__)

# ==========================================================
# 1. MAKAS: Router'dan Çıkış (DB Kontrollü Akıllı Makas)
# ==========================================================
def route_after_router(state: SharedState) -> str:
    final_target = state.get("routing_state", {}).get("next_agent", "agent_2_summarizer")
    file_id = state.get("file_id")
    
    # Eger asıl hedef Ajan 1 DEGILSE, arka planda metadata lazim mi diye kontrol et!
    if final_target != "agent_1_metadata":
        try:
            existing_metadata = get_metadata_by_file_id(file_id)
            if existing_metadata:
                # DB'de metadata var! Ajan 1'i (Metadata) tamamen atla.
                logger.info(f"[Orkestrator] '{file_id}' metadata'si DB'de bulundu. Ajan 1 atlanarak hedefe ({final_target}) gidiliyor.")
                return final_target
            else:
                # DB'de metadata YOK. Önce Ajan 1 sessizce çalışıp veriyi çıkarmalı.
                logger.info(f"[Orkestrator] '{file_id}' metadata'si EKSIK. Önce Ajan 1 sessiz modda calisacak.")
                return "agent_1_metadata"
        except Exception as e:
            logger.error(f"[Orkestrator] DB kontrolu sirasinda hata: {e}. Guvenlik amaciyla Ajan 1'e yonlendiriliyor.")
            return "agent_1_metadata"
    
    # Eger asil hedef zaten Ajan 1 ise (Soru spesifik olarak "Hakim kim?" falan ise)
    logger.info(f"[Orkestrator] Kullanici dogrudan metadata sordu. Hedef: agent_1_metadata")
    return "agent_1_metadata"

# ==========================================================
# 2. MAKAS: Metadata Ajanı'ndan Çıkış 
# ==========================================================
def route_after_metadata(state: SharedState) -> str:
    final_target = state.get("routing_state", {}).get("next_agent", "agent_1_metadata")
    
    # Eger kullanici aslinda Ozet (veya Task) sorduysa ama biz Metadata eksik diye buraya geldiysek...
    if final_target != "agent_1_metadata":
        logger.info(f"[Orkestrator] Ajan 1 eksik metadatayi tamamladi. Simdi asil hedefe ({final_target}) gidiliyor.")
        return final_target 
    else:
        # Asil hedef zaten Metadata idi. İşlem basariyla bitti, musterinin cevamini ver!
        logger.info(f"[Orkestrator] Ajan 1 isini bitirdi. Cikisa (END) yonlendiriliyor.")
        return END 

# ==========================================================
# 3. ANA GRAFIK KURULUMU (STATEGRAPH)
# ==========================================================
workflow = StateGraph(SharedState)

# Düğümleri (Ajanları) Ekliyoruz
workflow.add_node("router", router_agent_wrapper)
workflow.add_node("agent_1_metadata", metadata_agent_wrapper)
workflow.add_node("agent_2_summarizer", summarizer_agent_wrapper)

if HAS_AGENT_5:
    workflow.add_node("agent_5_task_extractor", legal_task_agent_wrapper)

# 1. Giris Kapisi
workflow.set_entry_point("router")

# 2. İlk Makas: Router bitince nereye gidilecek?
workflow.add_conditional_edges(
    "router", 
    route_after_router,
)

# 3. İkinci Makas: Metadata bitince nereye gidilecek?
workflow.add_conditional_edges(
    "agent_1_metadata",
    route_after_metadata,
)

# 4. Çıkış Yolları: Diğer ajanlar işini bitirince direkt çıkışa (END) gider.
workflow.add_edge("agent_2_summarizer", END)

if HAS_AGENT_5:
    workflow.add_edge("agent_5_task_extractor", END)

# ==========================================================
# 4. ORKESTRATORU DERLEME
# ==========================================================
master_app = workflow.compile()
logger.info("[Orkestrator] Hukuk Asistani Ana Grafikleri Basariyla Derlendi!")