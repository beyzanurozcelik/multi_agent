from typing import TypedDict, List, Dict, Optional, Any

# =====================================================================
# 1. SHARED STATE (ORTAK HAFIZA / ORKESTRATÖR STATE'İ)
# Tüm sistemin kullandığı, standartlaştırılmış ana obje.
# =====================================================================

class GlobalState(TypedDict):
    status: str
    current_stage: str
    error_log: Optional[str]

class RoutingState(TypedDict):
    selected_path: List[str]
    next_agent: Optional[str]

# GÜNCELLENDİ: Tüm ajanlar için standart çıktı formatı
class AgentExecutionStatus(TypedDict):
    is_executed: bool
    success: bool
    output: Optional[str]        # LLM'den dönen son cevap (Kullanıcıya gösterilecek)
    data_pointer: Optional[str]  # DB'deki verinin referansı (Genellikle file_id)

class AgentStates(TypedDict):
    agent_1_metadata: AgentExecutionStatus
    agent_2_summarizer: AgentExecutionStatus
    agent_3_person: AgentExecutionStatus
    agent_4_multicase: AgentExecutionStatus
    agent_5_task_extractor: AgentExecutionStatus

class SharedState(TypedDict):
    request_id: str
    user_query: str              # Kullanıcının sorusu (Örn: "Dava tarihi ne zaman?")
    file_id: str                 # GÜNCELLENDİ: DB kayıtları için ana kimlik
    file_path: str               # Fiziksel dosya okuma yolu
    target_side: Optional[str]   # (Ajan 5 için lazım, diğerlerinde boş kalabilir)
    
    global_state: GlobalState
    routing_state: RoutingState
    agent_states: AgentStates


# =====================================================================
# 2. LOCAL STATE (AJAN 1 - METADATA EXTRACTOR'IN KENDİ ÖZEL HAFIZASI)
# =====================================================================

class MetadataLocalState(TypedDict):
    file_id: str
    file_path: str
    user_query: str 
    local_status: str 
    error_msg: Optional[str]
    extracted_metadata: Optional[Dict[str, Any]] 
    llm_message: Optional[str]   
    db_record_id: Optional[str]  
    is_silent_mode: bool # YENI: Ajan arka planda mi calisiyor?