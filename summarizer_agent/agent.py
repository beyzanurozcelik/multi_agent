import os
import logging
import asyncio
from langchain_ollama import OllamaLLM
from langchain_core.prompts import PromptTemplate
from typing import Dict, Any
import json

from summarizer_agent.utils.states import SummarizerLocalState

from summarizer_agent.tools.map_reduce_tool import summarize_case_tool

import sys
current_dir = os.path.dirname(os.path.abspath(__file__))
if current_dir not in sys.path:
    sys.path.append(current_dir)

# YENİ: get_metadata_by_file_id fonksiyonunu da içe aktarıyoruz
from summarizer_agent.utils.database import get_summary_by_file_id, save_summary_to_db, get_metadata_by_file_id

import logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    handlers=[logging.StreamHandler(sys.stdout)]
)
# Loglama Ayarlari
logger = logging.getLogger(__name__)

llm = OllamaLLM(model="gemma3:12b", temperature=0, keep_alive="1h")

# ============================================================================
# NODE IMPLEMENTATION (SADECE LOCAL STATE KULLANIR)
# ============================================================================

async def summarizer_agent_node(state: SummarizerLocalState) -> SummarizerLocalState:
    logger.info("[Summarizer Agent] Dugum calismaya basladi...")
    
    file_id = state.get("file_id")
    file_path = state.get("file_path")
    user_query = state.get("user_query")
    
    state["local_status"] = "PROCESSING"
    state["error_msg"] = None
    state["summary_text"] = None
    state["llm_message"] = None
    state["db_record_id"] = None

    if not file_id or not file_path:
        state["local_status"] = "FAILED"
        state["error_msg"] = "Dosya ID veya Dosya Yolu eksik."
        logger.error("[Summarizer Agent] HATA: Dosya ID veya Dosya Yolu eksik.")
        return state

    try:
        final_summary_text = ""
        needs_db_save = False

        # --- ADIM 1: DB KONTROLU (ASYNC THREAD ILE) ---
        logger.info(f"[Summarizer Agent] '{file_id}' icin veritabani kontrol ediliyor...")
        existing_summary = await asyncio.to_thread(get_summary_by_file_id, file_id)

        if existing_summary:
            logger.info("[Summarizer Agent] Ozet veritabanindan hizlica cekildi.")
            final_summary_text = existing_summary
        else:
            # --- ADIM 2: METADATA ÇEKİMİ VE TOOL İLE ÖZETLEME ---
            logger.info("[Summarizer Agent] DB'de kayit yok. Ozetleme Tool'u calistiriliyor (Map-Reduce)...")
            
            # YENİ: Ozetlemeden once Ajan 1'in cikardigi metadatalari DB'den cekiyoruz
            metadata_str = "{}"
            try:
                logger.info(f"[Summarizer Agent] '{file_id}' icin Metadata (Ipucu) araniyor...")
                existing_metadata = await asyncio.to_thread(get_metadata_by_file_id, file_id)
                if existing_metadata:
                    # Eger raw_json veya dogrudan dict olarak donduyse guvenli bir string'e cevir
                    metadata_str = json.dumps(existing_metadata, ensure_ascii=False)
                    logger.info("[Summarizer Agent] BINGO! Metadata bulundu ve Tool'a aktariliyor.")
                else:
                    logger.info("[Summarizer Agent] Metadata bulunamadi. Tool ipucu olmadan calisacak.")
            except Exception as e:
                logger.warning(f"[Summarizer Agent] Metadata cekilirken hata olustu, bos geciliyor: {e}")

            # YENİ: Tool cagirilirken metadata_json parametresi de ekleniyor
            tool_output = await summarize_case_tool.ainvoke({
                "file_path": file_path,
                "metadata_json": metadata_str
            })
            
            # Tool ciktisini metne cevirme ve hata kontrolu
            if isinstance(tool_output, dict):
                if "error" in tool_output:
                    raise ValueError(tool_output["error"])
                final_summary_text = json.dumps(tool_output, ensure_ascii=False)
            else:
                final_summary_text = str(tool_output)

            # --- TAMLIK VE KALITE KONTROLU (COMPLETENESS CHECK) ---
            # Eger donen metin cok kisaysa veya hata iceriyorsa DB'yi kirletme
            if not final_summary_text or len(final_summary_text.strip()) < 50 or "error" in final_summary_text.lower():
                needs_db_save = False
                logger.warning("[Summarizer Agent] UYARI: Cikarilan ozet cok kisa veya hatali. Veritabani kirletilmeyecek.")
            else:
                needs_db_save = True
                logger.info("[Summarizer Agent] Ozet basariyla uretildi. Islem bitince DB'ye kaydedilecek.")

        # Gecici hafizaya (State) cikarilan veriyi yaz
        state["summary_text"] = final_summary_text

        # --- ADIM 3: CEVAP URETIMI ---
        if not user_query:
            logger.info("[Summarizer Agent] Kullanici sorusu yok, sadece ozet cikarimi yapildi.")
            state["llm_message"] = "Dava dosyasinin ozeti basariyla cikarildi."
        else:
            logger.info(f"[Summarizer Agent] Soru Cevaplaniyor: {user_query}")
            
            answer_prompt = PromptTemplate.from_template("""
                Sen uzman bir hukukcusun. Asagida bir dava dosyasinin yapisal ozeti verilmistir.
            Bu ozeti kullanarak, kullanicinin sorusuna net ve profesyonel bir cevap ver.

            DAVA OZETI RAPORU:
            {json_data}
            
            KULLANICI SORUSU: {query}
            
            GOREV:
            1. Eger kullanici genel bir ozet istiyorsa, rapordaki tum basliklari ozetleyerek sun.
            2. Eger spesifik bir detay soruyorsa (Orn: "Davanin sonucu ne?"), sadece o kismi soyle.
            3. Raporda olmayan bir bilgi soruluyorsa "Bu bilgi ozet raporunda yer almiyor" de.
            """)
            
            final_answer = await llm.ainvoke(answer_prompt.format(
                json_data=final_summary_text,
                query=user_query
            ))
            
            state["llm_message"] = final_answer

        # --- ADIM 4: HER SEY BASARILIYSA VE VERI TAMSA DB'YE KAYDET ---
        if needs_db_save:
            await asyncio.to_thread(save_summary_to_db, file_id, final_summary_text)
            logger.info("[Database] Islem basarili. Dava ozeti SQL'e kaydedildi.")

        # --- ISLEM TAMAMLAMA ---
        state["db_record_id"] = file_id if (needs_db_save or existing_summary) else None
        state["local_status"] = "COMPLETED"
        logger.info("[Summarizer Agent] Islem basariyla tamamlandi!")

    except Exception as e:
        logger.error(f"[Summarizer Agent] HATA: {e}")
        state["local_status"] = "FAILED"
        state["error_msg"] = f"Bir hata olustugu icin islem tamamlanamadi. Detay: {str(e)}"

    return state