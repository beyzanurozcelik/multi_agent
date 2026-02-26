import logging
from typing import Dict, Any
from langgraph.graph import StateGraph, END

# Ortak states dosyasından SharedState ve kendi local statemiz
from router_agent.utils.states import SharedState, RouterLocalState
from router_agent.agent import router_agent_node

logger = logging.getLogger(__name__)

# ==========================================================
# 1. KOPRU: GIRIS
# ==========================================================
def map_shared_to_local(shared_state: SharedState) -> RouterLocalState:
    logger.info("[Kopru: Giris] Orkestrator verisi Router Local State'e cevriliyor...")
    return {
        "user_query": shared_state.get("user_query", ""),
        "local_status": "PENDING",
        "error_msg": None,
        "next_agent": None,
        "reason": None
    }

# ==========================================================
# 2. KOPRU: CIKIS
# ==========================================================
def map_local_to_shared(local_state: RouterLocalState, shared_state: SharedState) -> Dict[str, Any]:
    logger.info("[Kopru: Cikis] Router karari Shared State'e isleniyor...")
    
    # Mevcut listeyi alip uzerine yeni karari ekliyoruz
    current_routing_state = shared_state.get("routing_state", {})
    current_path = current_routing_state.get("selected_path", [])
    
    next_agent = local_state.get("next_agent", "agent_2_summarizer")
    
    # Yeni bir liste olusturup ekliyoruz ki LangGraph append isleminde referans hatasi vermesin
    new_path = list(current_path)
    new_path.append(next_agent)

    return {
        "routing_state": {
            **current_routing_state,
            "selected_path": new_path,
            "next_agent": next_agent
        },
        "global_state": {
            **shared_state.get("global_state", {}),
            "status": "SUCCESS" if local_state.get("local_status") == "COMPLETED" else "FAILED",
            "current_stage": "ROUTER_COMPLETED"
        }
    }

# ==========================================================
# 3. WORKFLOW (ALT-GRAFIK)
# ==========================================================
workflow = StateGraph(RouterLocalState)
workflow.add_node("route_query", router_agent_node)
workflow.set_entry_point("route_query")
workflow.add_edge("route_query", END)

local_app = workflow.compile()

# ==========================================================
# 4. WRAPPER (ASYNC)
# ==========================================================
async def router_agent_wrapper(shared_state: SharedState) -> Dict[str, Any]:
    """
    Orkestratorun Router'i cagirdigi ana fonksiyon.
    """
    local_input = map_shared_to_local(shared_state)
    local_output = await local_app.ainvoke(local_input)
    
    # Cikis yaparken shared_state'i de veriyoruz ki eski 'selected_path' verilerini kaybetmeyelim
    shared_updates = map_local_to_shared(local_output, shared_state)
    
    return shared_updates