import os
import json
import logging
import asyncio
from langchain_ollama import OllamaLLM
from langchain_core.prompts import PromptTemplate
from typing import Dict, Any

# 1. Kendi Local State'imizi ice aktariyoruz
from metadata_extractor_agent.utils.states import MetadataLocalState
from metadata_extractor_agent.tools.extract_metadata_tool import extract_metadata_tool

# 2. Veritabani fonksiyonlarimizi ice aktariyoruz
import sys
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from metadata_extractor_agent.utils.database import get_metadata_by_file_id, save_metadata_to_db

# Loglama Ayarlari
logger = logging.getLogger(__name__)

llm = OllamaLLM(model="gemma3:12b", temperature=0, keep_alive="1h")

# ============================================================================
# NODE IMPLEMENTATION (SADECE LOCAL STATE KULLANIR)
# ============================================================================

async def metadata_agent_node(state: MetadataLocalState) -> MetadataLocalState:
    """
    Metadata Ajani (ASYNC):
    1. Once DB'ye bakar (Cache Check).
    2. Yoksa Tool calistirip cikarir ve DB'ye yazar.
    3. Sonucla soruyu cevaplar.
    Sadece Local State dondurur, Orkestrator ile iletisimi graph.py kurar.
    """
    logger.info("[Metadata Agent] Dugum calismaya basladi...")
    
    # State'den girdileri al
    file_id = state.get("file_id")
    file_path = state.get("file_path")
    user_query = state.get("user_query")
    
    # Islem baslangici sinyalleri
    state["local_status"] = "PROCESSING"
    state["error_msg"] = None
    state["extracted_metadata"] = None
    state["llm_message"] = None
    state["db_record_id"] = None

    if not file_id or not file_path:
        state["local_status"] = "FAILED"
        state["error_msg"] = "Dosya ID veya Dosya Yolu eksik."
        logger.error("[Metadata Agent] HATA: Dosya ID veya Dosya Yolu eksik.")
        return state

    try:
        metadata_data = {}

        # --- ADIM 1: DB KONTROLU (ASYNC THREAD ILE) ---
        logger.info(f"[Metadata Agent] '{file_id}' icin veritabani kontrol ediliyor...")
        existing_data = await asyncio.to_thread(get_metadata_by_file_id, file_id)

        if existing_data:
            logger.info("[Metadata Agent] BINGO! Metadata veritabanindan hizlica cekildi.")
            metadata_data = existing_data
        else:
            # --- ADIM 2: TOOL ILE CIKARMA ---
            logger.info("[Metadata Agent] DB'de kayit yok. Ilk kez analiz edilecek. Tool calistiriliyor...")
            
            # Async Tool Cagrisi (ainvoke)
            tool_output_json = await extract_metadata_tool.ainvoke({"file_path": file_path})
            
            # JSON Parse (Guvenlik katmani)
            if isinstance(tool_output_json, str):
                try:
                    metadata_data = json.loads(tool_output_json)
                except json.JSONDecodeError:
                     if "error" in tool_output_json:
                         metadata_data = {"error": tool_output_json}
                     else:
                         metadata_data = {"raw_text": tool_output_json}
            else:
                metadata_data = tool_output_json
            
            if metadata_data and "error" in metadata_data:
                raise ValueError(metadata_data["error"])

            # --- ADIM 3: DB KAYIT (ASYNC THREAD ILE) ---
            await asyncio.to_thread(save_metadata_to_db, file_id, metadata_data)

        # Gecici hafizaya (State) cikarilan veriyi yaz
        state["extracted_metadata"] = metadata_data

        # --- ADIM 4: CEVAP URETIMI ---
        # Eger kullanici bu ajana ozel bir soru sormamissa, sadece cikarim yapip birakabiliriz.
        
        # --- ADIM 3: CEVAP URETIMI ---
        is_silent = state.get("is_silent_mode", False)
        
        if is_silent:
            logger.info("[Metadata Agent] SESSİZ MOD AKTİF: Asıl hedef başka bir ajan. Sadece veri çıkarıldı, LLM cevabı üretilmiyor.")
            state["llm_message"] = "Arka plan metadata çıkarımı başarıyla tamamlandı."
            
        elif not user_query:
            logger.info("[Metadata Agent] Kullanıcı sorusu yok, sadece veri çıkarımı yapıldı.")
            state["llm_message"] = "Dosya üst verileri (metadata) hazırlandı."
            
        else:
            logger.info(f"[Metadata Agent] Soru Cevaplanıyor: {user_query}")
            
            answer_prompt = PromptTemplate.from_template("""
                Sen, hukuki dava dosyalarından çıkarılmış metadata verilerini analiz eden profesyonel bir asistansın.
                Görevin, aşağıda JSON formatında verilen yapısal veriyi kullanarak kullanıcının sorusunu yanıtlamaktır.

                ### KURALLAR:
                1. **SADECE VERİYE ODAKLAN:** Cevabını *yalnızca* aşağıdaki "METADATA VERİSİ" bölümündeki bilgilere dayandır. Dışarıdan bilgi ekleme veya tahmin yürütme.
                2. **NET VE ÖZ OL:** Cevabı uzatma, doğrudan sorunun karşılığını ver.
                3. **VERİ YOKSA:** Eğer sorulan bilgi JSON içinde ("..." veya "Bilinmiyor" gibi) geçiyorsa veya hiç yoksa, net bir şekilde "Dosyada (hangi bilgi bulunamadıysa) bilgisi bulunamadı." yaz. Asla bilgi uydurma.
                4. **DİL:** Cevabı her zaman Türkçe ver.

                ### METADATA VERİSİ:
                {json_data}

                ### KULLANICI SORUSU:
                {query}

                ### CEVAP:
            """)
            
            # Async LLM Cagrisi
            final_answer = await llm.ainvoke(answer_prompt.format(
                json_data=json.dumps(metadata_data, ensure_ascii=False),
                query=user_query
            ))
            
            state["llm_message"] = final_answer

        # --- ISLEM TAMAMLAMA ---
        state["db_record_id"] = file_id
        state["local_status"] = "COMPLETED"
        logger.info("[Metadata Agent] Islem basariyla tamamlandi!")

    except Exception as e:
        logger.error(f"[Metadata Agent] HATA: {e}")
        state["local_status"] = "FAILED"
        state["error_msg"] = f"Bir hata olustugu icin islem tamamlanamadi. Detay: {str(e)}"

    return state