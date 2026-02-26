import logging
import json
import asyncio
from langchain_ollama import OllamaLLM
from langchain_core.prompts import PromptTemplate

# Kendi states dosyamızdan import
from router_agent.utils.states import RouterLocalState

logger = logging.getLogger(__name__)

llm_router = OllamaLLM(
    model="gemma3:12b",
    temperature=0,
    format="json",
    keep_alive="1h"
)

async def router_agent_node(state: RouterLocalState) -> RouterLocalState:
    logger.info("[Router Agent] Dugum calismaya basladi...")
    
    user_query = state.get("user_query", "").strip()
    
    state["local_status"] = "PROCESSING"
    state["error_msg"] = None
    state["next_agent"] = None
    state["reason"] = None

    if not user_query:
        logger.info("[Router Agent] Soru bulunamadi. Varsayilan: agent_2_summarizer")
        state["next_agent"] = "agent_2_summarizer"
        state["reason"] = "Kullanici sorusu bos, varsayilan ajan secildi."
        state["local_status"] = "COMPLETED"
        return state

    router_prompt = PromptTemplate.from_template("""
        Sen profesyonel bir yonlendirici (router) asistansin. 
        Kullanicinin hukuki dava dosyasi ile ilgili sordugu soruyu analiz edip, 
        en uygun ajana yonlendirmekle gorevlisin.

        Sistemde su an 3 aktif ajan bulunmaktadir:
        1. "agent_1_metadata": Soru mahkeme adi, dosya numarasi, esas/karar numarasi, dava tarihi, karar tarihi veya taraflarin kim oldugu (davaci/davali isimleri) ile ilgiliyse bu ajani sec.
        2. "agent_2_summarizer": Soru davanin konusu, davanin ozeti, taraflarin iddialari, hukuki gerekceler, davanin nasil sonuclandigi veya yargitay karari ile ilgiliyse bu ajani sec.
        3. "agent_5_task_extractor": Soru kullanicinin (davaci veya davali olarak) yapmasi gereken isler, yatirmasi gereken ucretler/avanslar, cevap dilekcesi sureleri veya yetismesi gereken son tarihler (deadline) ile ilgiliyse bu ajani sec.

        KULLANICI SORUSU:
        {query}

        KURALLAR:
        - Sadece JSON formatinda yanit ver.
        - JSON icerisinde sadece "next_agent" ve "reason" anahtarlari olsun.
        - "next_agent" degeri SADECE "agent_1_metadata", "agent_2_summarizer" veya "agent_5_task_extractor" olabilir.
    """)

    try:
        response = await llm_router.ainvoke(router_prompt.format(query=user_query))
        parsed_response = json.loads(response)
        
        next_agent = parsed_response.get("next_agent")
        reason = parsed_response.get("reason", "Belirtilmedi")
        
        valid_agents = ["agent_1_metadata", "agent_2_summarizer", "agent_5_task_extractor"]
        if next_agent not in valid_agents:
            logger.warning(f"[Router Agent] Gecersiz ajan: {next_agent}. Varsayilan ataniyor.")
            next_agent = "agent_2_summarizer"
            reason = "LLM gecersiz ajan uretti, varsayilana donuldu."

        state["next_agent"] = next_agent
        state["reason"] = reason
        state["local_status"] = "COMPLETED"
        logger.info(f"[Router Agent] Karar: {next_agent} | Gerekce: {reason}")
        
    except Exception as e:
        logger.error(f"[Router Agent] HATA: {e}")
        state["next_agent"] = "agent_2_summarizer"
        state["reason"] = f"Hata olustu, varsayilana donuldu. Detay: {str(e)}"
        state["local_status"] = "FAILED"
        state["error_msg"] = str(e)

    return state