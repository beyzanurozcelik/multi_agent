# region Imports
import json
import logging
import re
import sys
import os
import asyncio
import aiofiles 
from langchain_ollama import OllamaLLM
from langchain_core.prompts import PromptTemplate
from langchain_core.tools import tool
from pydantic import BaseModel, Field

try:
    from metadata_extractor_agent.utils.clean_data import clean_legal_html, clean_and_parse_json, normalize_date, normalize_party_data
except ImportError:
    # Eğer bu dosyalar yoksa kod patlamasın diye dummy fonksiyonlar (Test için)
    logging.warning("Yardımcı modüller (map_reduce, clean_data) bulunamadı, dummy fonksiyonlar kullanılıyor.")
    def clean_markdown_json(text): return text.replace("```json", "").replace("```", "").strip()
    def clean_legal_html(text): return text
#endregion

#region Logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    handlers=[
        logging.StreamHandler(sys.stdout) 
    ]
)
logger = logging.getLogger(__name__)
#endregion

#region LLM
llm_ner = OllamaLLM(
    model="gemma3:12b", 
    temperature=0,            
    format="json",             
    keep_alive="1h",           
    num_gpu=-1                 
)
#endregion

#region DATE EXTRACTION
def extract_decision_date(text):
    logger.info("Karar tarihi (Bitişik Kelime Korumalı) taranıyor...")

    anchor_regex = re.compile(r'karar\s+verildi\b', re.IGNORECASE)
    
    matches = list(anchor_regex.finditer(text))

    if not matches:
        logger.warning("Metinde net 'karar verildi' hükmü bulunamadı.")
        return None

    last_match = matches[-1]
    end_index = last_match.end()
    
    start_index = max(0, end_index - 400)
    
    sentence_chunk = text[start_index:end_index]
    sentence_chunk_clean = sentence_chunk.replace("\n", " ")

    date_regex = re.compile(r'(\d{1,2}[./]\d{1,2}[./]\d{4})')
    found_dates = date_regex.findall(sentence_chunk_clean)

    if found_dates:
        final_date = found_dates[-1]
        logger.info(f"Karar Tarihi Bulundu: {final_date}")
        return final_date

    logger.warning("Hüküm cümlesi bulundu ama içinde tarih yok.")
    return None
#endregion

#region HEADER DETAILS EXTRACTION
def extract_header_details(text):
    """
    HAM METİN üzerinden Esas, Karar ve Mahkeme bilgilerini çeker.
    """
    logger.info("[REGEX] Temiz metin analizi baslatiliyor...")
    text = clean_legal_html(text)
    
    text = text.replace('\xa0', ' ').strip() # Non-breaking space temizliği

    result = {
        "esas_no": None,
        "karar_no": None
    }

    # Kalıp: "2009/17126 E." (Sayı + Boşluk + E.)
    esas_match = re.search(r'(\d{4}/\d+)\s*(?:E\.|Esas)', text, re.IGNORECASE)
    if esas_match:
        result["esas_no"] = esas_match.group(1)
        logger.info(f" -> Esas No bulundu: {result['esas_no']}")
    else:
        # Alternatif: "Esas No: 2009/17126"
        esas_match_alt = re.search(r'(?:Esas\s*No|E)\s*[:.]?\s*(\d{4}/\d+)', text, re.IGNORECASE)
        if esas_match_alt:
            result["esas_no"] = esas_match_alt.group(1)
            logger.info(f" -> Esas No (Alternatif) bulundu: {result['esas_no']}")

    # Kalıp: "2010/4283 K." (Sayı + Boşluk + K.)
    karar_match = re.search(r'(\d{4}/\d+)\s*(?:K\.|Karar)', text, re.IGNORECASE)
    if karar_match:
        result["karar_no"] = karar_match.group(1)
        logger.info(f" -> Karar No bulundu: {result['karar_no']}")

    return result
#endregion

#region PARTIES EXTRACTION
async def extract_parties_with_llm(text): #6-8 sn sürüyor
    text = clean_legal_html(text)
    
    header_chunk = text[:3000]

    ner_prompt = PromptTemplate.from_template("""
    Sen uzman bir hukuk asistanısın. Aşağıdaki mahkeme kararını analiz et.
    
    METİN:
    {text}
    
    ### ADIM 1: DAVA TÜRÜNÜ BELİRLE
    Metnin girişinde veya başlığında geçen mahkeme türü ifadesine bakarak karar ver:
    1. Eğer metinde **"Danıştay İdaresi"**, "Vergi Mahkemesi", "Bölge İdare Mahkemesi" geçiyorsa -> **"İDARİ"**
    2. Eğer metinde **"Ceza Mahkemesi"**, "Ağır Ceza", "Asliye Ceza" geçiyorsa -> **"CEZA"**
    3. Eğer metinde **"Hukuk Mahkemesi"**, "Asliye Hukuk", "Sulh Hukuk" geçiyorsa -> **"HUKUK"**

    ### ADIM 2: TARAFLARI ÇIKAR (Entity Extraction)
    Belirlediğin dava türüne özgü terminolojiyi kullanarak tarafları bul:

    **A) Dava Türü İDARİ ise:**
    - **Davacı:** İptal veya tam yargı davasını açan kişi/kurum.
    - **Davalı:** kendisine dava açılan iki/kurum.
    - **Temyiz Eden (Varsa):** Kararı üst mahkemeye taşıyan taraf.
    - **Karşı Taraf (Varsa):** Temyiz istemine cevap veren taraf.
    - Eğer taraflarla ilgili bilgi yoksa BİLİNMİYOR yaz.

    **B) Dava Türü CEZA ise:**
    - **Sanık:** Yargılanan kişi. (Davalı yerine bu terimi ara).
    - **Müşteki / Katılan:** Suçtan zarar gören veya şikayetçi olan.
    - **Davacı:** Özel bir isim yoksa boş bırakılabilir.
    - Eğer taraflarla ilgili bilgi yoksa BİLİNMİYOR yaz.
                                    

    **C) Dava Türü HUKUK ise:**
    - Standart "Davacı" ve "Davalı" kalıplarını kullan.
    - Eğer taraflarla ilgili bilgi yoksa BİLİNMİYOR yaz.
                                    
    ### ADIM 3: MAHKEME ADINI ÇIKAR
    Kararı veren yargı merciinin tam adını tespit et. Aşağıdaki alanlara öncelikle bak:
    1. **Başlık:** Metnin en üstünde "T.C." altında yazan isim.
    2. **Daire Bilgisi:** Metin "X. Ceza Dairesi" veya "Yargıtay X. Hukuk Dairesi" gibi bir ibareyle başlıyorsa bunu al.
                                    
                                    
    ÇIKTI FORMATI (SADECE JSON):
    {{
        "dava_turu": "İDARİ / CEZA / HUKUK",
        "taraflar": {{
            "davaci_veya_katilan": "Eğer net değilse BİLİNMİYOR yaz",
            "davali_veya_sanik": "Eğer net değilse BİLİNMİYOR yaz",
            "temyiz_eden": "Metinden birebir al (Yoksa null)",
            "karsi_taraf": "Metinden birebir al (Yoksa null)"
        }}
        "mahkeme_adi": "Tespit edilen mahkeme adı (Yoksa BİLİNMİYOR)"
    }}
    """)

    try:
        raw_output = await llm_ner.ainvoke(ner_prompt.format(text=header_chunk))
        return clean_and_parse_json(raw_output)

    except Exception as e:
        print(f"LLM İşleme Hatası: {e}")
        return None
#endregion

#region TOOL

class MetadataToolInput(BaseModel):
    file_path: str = Field(..., description="İşlenecek dava dosyasının tam dosya yolu.")

@tool(args_schema=MetadataToolInput)
async def extract_metadata_tool(file_path: str) -> str:
    """
    Belirtilen dosya yolundaki hukuk belgesini okur, tarafları, dava türünü 
    ve karar tarihini çıkarır.
    
    Dönüş Formatı (JSON String):
    {
      "dava_turu": "...",
      "karar_tarihi": "DD.MM.YYYY",
      "taraflar": { ... }
    }
    """
    if not os.path.exists(file_path):
        return json.dumps({"error": f"Dosya bulunamadı: {file_path}"})

    try:
        # A) Dosya Okuma (Async ve Encoding handle ederek)
        content = ""
        try:
            async with aiofiles.open(file_path, "r", encoding="utf-8") as f:
                content = await f.read()
        except UnicodeDecodeError:
            async with aiofiles.open(file_path, "r", encoding="cp1254") as f:
                content = await f.read()
            
        if not content:
            return json.dumps({"error": "Dosya boş"})

        # B) Metadata Extract
        parties_data = await extract_parties_with_llm(content) or {}
        
        header_data = extract_header_details(content)
        decision_date = extract_decision_date(content)

        decision_date = normalize_date(decision_date)

        # C) Sonuçları Birleştir
        final_result = {
            "dosya_yolu": file_path,
            "dava_turu": parties_data.get("dava_turu", "Bulunamadı"),
            "mahkeme": parties_data.get("mahkeme_adi", "Bulunamadı"),
            "esas_no": header_data.get("esas_no", ""),
            "karar_no": header_data.get("karar_no", ""),
            "karar_tarihi": decision_date if decision_date else "Bulunamadı",
            "taraflar": normalize_party_data(parties_data.get("taraflar", {}))
        }
        
        return json.dumps(final_result, ensure_ascii=False)

    except Exception as e:
        return json.dumps({"error": str(e)})

#endregion