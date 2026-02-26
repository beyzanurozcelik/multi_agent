import logging
import sys
from typing import Dict, Any
from langgraph.graph import StateGraph, END

# Kendi dosyalarimizdan importlarimizi yapiyoruz
from summarizer_agent.utils.states import SummarizerLocalState, SharedState
from summarizer_agent.agent import summarizer_agent_node
import logging

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    handlers=[logging.StreamHandler(sys.stdout)]
)

logger = logging.getLogger(__name__)

# ==========================================================
# 1. KOPRU: GIRIS (Shared State -> Local State)
# ==========================================================
def map_shared_to_local(shared_state: SharedState) -> SummarizerLocalState:
    logger.info("[Kopru: Giris] Orkestrator verisi Summarizer Local State'e cevriliyor...")
    
    return {
        "file_id": shared_state.get("file_id", ""),
        "file_path": shared_state.get("file_path", ""),
        "user_query": shared_state.get("user_query", ""),
        "local_status": "PENDING",
        "error_msg": None,
        "summary_text": None,
        "llm_message": None,
        "db_record_id": None
    }

# ==========================================================
# 2. KOPRU: CIKIS (Local State -> Shared State)
# ==========================================================
def map_local_to_shared(local_state: SummarizerLocalState) -> Dict[str, Any]:
    logger.info("[Kopru: Cikis] Summarizer Local State, Shared State'e uygun hale getiriliyor...")
    
    is_success = local_state.get("local_status") == "COMPLETED"
    
    final_output_text = local_state.get("llm_message", "Islem tamamlandi.")
            
    if not is_success:
        final_output_text = f"Hata olustu: {local_state.get('error_msg')}"

    # SADECE SharedState'te guncellenmesini istedigimiz alanlari donuyoruz!
    return {
        "agent_states": {
            "agent_2_summarizer": {
                "is_executed": True,
                "success": is_success,
                "output": final_output_text,
                "data_pointer": local_state.get("db_record_id") if is_success else None 
            }
        }
    }

# ==========================================================
# 3. WORKFLOW (ALT-GRAFIK) KURULUMU
# ==========================================================
workflow = StateGraph(SummarizerLocalState)
workflow.add_node("extract_and_summarize", summarizer_agent_node)

workflow.set_entry_point("extract_and_summarize")
workflow.add_edge("extract_and_summarize", END)

local_app = workflow.compile()

# ==========================================================
# 4. ORKESTRATORE SUNULACAK ANA DUGUM (WRAPPER) - ASYNC
# ==========================================================
async def summarizer_agent_wrapper(shared_state: SharedState) -> Dict[str, Any]:
    """
    Sistemin ana giris kapisi. Orkestratorden veriyi alir, 
    ajanda isler, sonucu Orkestratore uygun formata cevirip iade eder.
    Ajan asenkron calistigi icin bu wrapper da asenkrondur.
    """
    local_input = map_shared_to_local(shared_state)
    local_output = await local_app.ainvoke(local_input)
    shared_updates = map_local_to_shared(local_output)
    
    return shared_updates