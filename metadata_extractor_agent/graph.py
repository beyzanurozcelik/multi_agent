import logging
from typing import Dict, Any
from langgraph.graph import StateGraph, END

# Kendi dosyalarımızdan importlarımızı yapıyoruz
from metadata_extractor_agent.utils.states import MetadataLocalState, SharedState
from metadata_extractor_agent.agent import metadata_agent_node

logger = logging.getLogger(__name__)

# ==========================================================
# 1. KÖPRÜ: GİRİŞ (Shared State -> Local State)
# ==========================================================
def map_shared_to_local(shared_state: SharedState) -> MetadataLocalState:
    logger.info("[Köprü: Giriş] Orkestratör verisi Metadata Local State'e çevriliyor...")
    
    # YENI: Asil hedefin kim olduguna bakiyoruz
    target_agent = shared_state.get("routing_state", {}).get("next_agent")
    is_silent = target_agent != "agent_1_metadata"
    
    return {
        "file_id": shared_state.get("file_id", ""),
        "file_path": shared_state.get("file_path", ""),
        "user_query": shared_state.get("user_query", ""),
        "local_status": "PENDING",
        "error_msg": None,
        "extracted_metadata": None,
        "llm_message": None,
        "db_record_id": None,
        "is_silent_mode": is_silent # Şalteri ajana veriyoruz
    }

# ==========================================================
# 2. KÖPRÜ: ÇIKIŞ (Local State -> Shared State)
# ==========================================================
def map_local_to_shared(local_state: MetadataLocalState) -> Dict[str, Any]:
    logger.info("[Köprü: Çıkış] Metadata Local State, Shared State'e uygun hale getiriliyor...")
    
    is_success = local_state.get("local_status") == "COMPLETED"
    
    # Kullanıcıya gidecek olan o şık metni (output) hazırlıyoruz
    final_output_text = local_state.get("llm_message", "İşlem tamamlandı.")
            
    # Eğer hata varsa mesaja hatayı basalım
    if not is_success:
        final_output_text = f"Hata oluştu: {local_state.get('error_msg')}"

    # SADECE SharedState'te güncellenmesini istediğimiz alanları dönüyoruz!
    return {
        "agent_states": {
            "agent_1_metadata": {
                "is_executed": True,
                "success": is_success,
                "output": final_output_text,                    # LLM'in soruya verdiği cevap
                "data_pointer": local_state.get("db_record_id") # DB'deki o JSON'un ID'si
            }
        }
    }

# ==========================================================
# 3. WORKFLOW (ALT-GRAFİK) KURULUMU
# ==========================================================
workflow = StateGraph(MetadataLocalState)
workflow.add_node("extract_and_answer", metadata_agent_node)

workflow.set_entry_point("extract_and_answer")
workflow.add_edge("extract_and_answer", END)

local_app = workflow.compile()

# ==========================================================
# 4. ORKESTRATÖRE SUNULACAK ANA DÜĞÜM (WRAPPER) - ASYNC
# ==========================================================
async def metadata_agent_wrapper(shared_state: SharedState) -> Dict[str, Any]:
    """
    Sistemin ana giriş kapısı. Orkestratörden veriyi alır, 
    ajanda işler, sonucu Orkestratöre uygun formata çevirip iade eder.
    Ajan asenkron çalıştığı için bu wrapper da asenkrondur.
    """
    # 1. İçeri girerken çevir (Shared -> Local)
    local_input = map_shared_to_local(shared_state)
    
    # 2. Ajanı (Sub-graph) çalıştır (ASYNC)
    local_output = await local_app.ainvoke(local_input)
    
    # 3. Dışarı çıkarken Shared State güncellemelerini hazırla (Local -> Shared)
    shared_updates = map_local_to_shared(local_output)
    
    return shared_updates