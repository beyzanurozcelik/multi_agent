from typing import TypedDict, List, Dict, Optional, Any

# =====================================================================
# 1. SHARED STATE (ORTAK HAFIZA / ORKESTRATOR STATE'I)
# Tum sistemin kullandigi, standartlastirilmis ana obje.
# =====================================================================

class GlobalState(TypedDict):
    status: str
    current_stage: str
    error_log: Optional[str]

class RoutingState(TypedDict):
    selected_path: List[str]
    next_agent: Optional[str]

# Tum ajanlar icin standart cikti formati
class AgentExecutionStatus(TypedDict):
    is_executed: bool
    success: bool
    output: Optional[str]        # LLM'den donen son cevap (Kullaniciya gosterilecek)
    data_pointer: Optional[str]  # DB'deki verinin referansi (Genellikle file_id)

class AgentStates(TypedDict):
    agent_1_metadata: AgentExecutionStatus
    agent_2_summarizer: AgentExecutionStatus
    agent_3_person: AgentExecutionStatus
    agent_4_multicase: AgentExecutionStatus
    agent_5_task_extractor: AgentExecutionStatus

class SharedState(TypedDict):
    request_id: str
    user_query: str              # Kullanicinin sorusu (Orn: "Davanin konusu ne?")
    file_id: str                 # DB kayitlari icin ana kimlik (Orn: "DOC-123")
    file_path: str               # Fiziksel dosya okuma yolu
    target_side: Optional[str]   # (Ajan 5 haric digerlerinde bos kalabilir)
    
    global_state: GlobalState
    routing_state: RoutingState
    agent_states: AgentStates


# =====================================================================
# 2. LOCAL STATE (AJAN 2 - SUMMARIZER'IN KENDI OZEL HAFIZASI)
# =====================================================================

class SummarizerLocalState(TypedDict):
    # --- GIRDILER (Inputs) ---
    file_id: str
    file_path: str
    user_query: str # Ajan 2 bu soruyu cevaplamak icin ozeti kullanacak
    
    # --- ISLEM DURUMU (Execution Status) ---
    local_status: str # "PROCESSING", "COMPLETED", "FAILED"
    error_msg: Optional[str]
    
    # --- CIKTILAR (Outputs) ---
    # DB'ye yazilacak veya DB'den okunacak ham ozet metni (Kisa sureli hafiza)
    summary_text: Optional[str] 
    
    # Kopruden gecip Shared State'e (output ve data_pointer olarak) yazilacaklar
    llm_message: Optional[str]   # Orn: "Davanin konusu isci alacagidir..."
    db_record_id: Optional[str]  # Orn: "DOC-123"