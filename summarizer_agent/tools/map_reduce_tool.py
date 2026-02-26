# region Imports
import json
import logging
import re
import os
import asyncio
import sys
import aiofiles
from langchain_ollama import OllamaLLM
from langchain_text_splitters import RecursiveCharacterTextSplitter
from langchain_core.prompts import PromptTemplate
from langchain_core.tools import tool
from pydantic import BaseModel, Field
from summarizer_agent.utils.clean_data import clean_legal_html, clean_markdown_json
# Logger ayarı (Main dosyasından konfigüre edildiği varsayılır)
import logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    handlers=[logging.StreamHandler(sys.stdout)]
)
logger = logging.getLogger(__name__)

# LLM Tanımı (Global tutulabilir veya fonksiyon içinde)
llm_summarizer = OllamaLLM(
    model="gemma3:12b", 
    temperature=0,            
    format="json",             
    keep_alive="1h",           
    num_gpu=-1 
)

# endregion

# region Helper Functions
async def process_chunk_async(llm, prompt_template, chunk, index, total, metadata_str):
    """
    Tek bir metin parcasini (chunk) ozetler.
    Artik metadata bilgisini de prompt'a dahil ediyor.
    """
    logger.info(f"Parca {index+1}/{total} isleniyor...")
    try:
        # ASYNC LLM CAGRISI (metadata ve text degiskenleri ile)
        ozet = await llm.ainvoke(prompt_template.format(text=chunk.page_content, metadata=metadata_str))
        logger.info(f"Parca {index+1} bitti. (Uzunluk: {len(ozet)})")
        return ozet
    except Exception as e:
        logger.error(f"Parca {index+1} hatasi: {e}")
        return "" # Hata durumunda bos don ki akis bozulmasin
# endregion

# region Tool Definition
class SummarizeToolInput(BaseModel):
    file_path: str = Field(..., description="Ozetlenecek dava dosyasinin tam yolu.")
    metadata_json: str = Field("{}", description="Daha onceden cikarilmis kesin metadata verisi (JSON string).")

@tool(args_schema=SummarizeToolInput)
async def summarize_case_tool(file_path: str, metadata_json: str = "{}") -> str:
    """
    Verilen hukuk dosyasını okur, Map-Reduce yöntemiyle analiz eder ve 
    yapısal bir özet (JSON) çıkarır. Ayrıca sonucu veri setine ekler.
    """
    logger.info(f"Özetleme Başlıyor: {file_path}")

    if not os.path.exists(file_path):
        return json.dumps({"error": f"Dosya bulunamadı: {file_path}"})
    
    metadata_text = "Bilinen metadata yok."
    try:
        meta_dict = json.loads(metadata_json)
        if meta_dict and isinstance(meta_dict, dict):
            # Sözlükteki verileri alt alta "Anahtar: Değer" şeklinde yazdır
            satirlar = [f"- {k.replace('_', ' ').upper()}: {v}" for k, v in meta_dict.items() if v]
            if satirlar:
                metadata_text = "\n".join(satirlar)
    except Exception as e:
        logger.warning(f"Metadata JSON parse edilemedi, bos geciliyor. Hata: {e}")

    logger.info(f"Kullanilacak Metadata Bilgisi:\n{metadata_text}")

    try:
        # 1. DOSYA OKUMA (ASYNC)
        raw_text = ""
        try:
            async with aiofiles.open(file_path, "r", encoding="utf-8") as f:
                raw_text = await f.read()
        except UnicodeDecodeError:
            async with aiofiles.open(file_path, "r", encoding="cp1254") as f:
                raw_text = await f.read()
        
        if not raw_text:
             return json.dumps({"error": "Dosya içeriği boş."})
        
        clean_text = clean_legal_html(raw_text)

        # 2. METNİ PARÇALAMA (SPLIT)
        splitter = RecursiveCharacterTextSplitter(chunk_size=4000, chunk_overlap=200)
        docs = splitter.create_documents([clean_text])
        logger.info(f"Metin {len(docs)} parçaya bölündü. Paralel işlenecek...")

        # 3. MAP AŞAMASI (PARALEL ÖZETLEME)
        map_prompt = PromptTemplate.from_template(""" 
            Sen hukuki belgelerde bilgi madenciliği konusunda uzman bir asistanısın.
            GÖREV: Aşağıdaki metinden önemli bilgileri not al. Sadece elindeki veriyi kullan, kısa ve öz bilgiler ver.

            AŞAĞIDAKİ ETİKETLERİ KULLANARAK BULDUKLARINI LİSTELE:
            (Sadece bu parçada bilgi varsa yaz)
                                                
            **DİKKAT - MUHALEFET ŞERHİ TUZAĞI:** Metnin sonunda "KARŞI OY", "AYRIŞIK OY" veya "(X)" işareti görürsen, bu bölümü **YOK SAY**. Bu bölüm mahkemenin kararı değil, itiraz eden hakimin görüşüdür. Daima "OYÇOKLUĞUYLA" veya "OYBİRLİĞİYLE" yazan "HÜKÜM" kısmını esas al.

            [MAHKEME BİLGİLERİ]: (Mahkeme adı, dosya numarası, tarih vb.)
            [USUL VE TARAFLAR]: (Kimler var? Hangi mahkeme? Davanın türü ne?)
            [OLAY VE İDDİALAR]: (Ne yaşanmış? Taraflar neyi savunuyor?)
            [HUKUKİ MEVZUAT]: (Hangi kanun, madde veya tebliğe atıf yapılıyor?) (Karşı Oy veya (X) kısmında geçen gerekçeleri YOK SAY!)
            [MAHKEME GÖRÜŞÜ/ARA KARAR]: (Mahkeme bu parçada bir yorum veya tespit yapıyor mu?) (Karşı Oy veya (X) kısmında geçen gerekçeleri YOK SAY!)

            VERİ:
            {text}

            ÇIKARILAN BİLGİLER:""")

        # Tüm parçalar için görevleri oluştur
        tasks = [
            process_chunk_async(llm_summarizer, map_prompt, doc, i, len(docs), metadata_text) 
            for i, doc in enumerate(docs)
        ]
        
        # Hepsini aynı anda ateşle! (Gather)
        ara_ozetler = await asyncio.gather(*tasks)
        
        # Boş sonuçları temizle
        ara_ozetler = [o for o in ara_ozetler if o.strip()]

        # 4. REDUCE AŞAMASI (BİRLEŞTİRME)
        logger.info("Reduce (Birleştirme) ve JSON Üretimi yapılıyor...")
        birlestirilmis_metin = "\n\n".join(ara_ozetler)

        reduce_template = """
        Aşağıdaki hukuki metin notlarını sentezleyerek, JSON formatında profesyonel TEK BİR TANE "Dava Özeti Raporu" oluştur.

        **DİKKAT - MUHALEFET ŞERHİ TUZAĞI:** Metnin sonunda "KARŞI OY", "AYRIŞIK OY" veya "(X)" işareti görürsen, bu bölümü **YOK SAY**. Bu bölüm mahkemenin kararı değil, itiraz eden hakimin görüşüdür. Daima "OYÇOKLUĞUYLA" veya "OYBİRLİĞİYLE" yazan "HÜKÜM" kısmını esas al.

        Asagidaki bilgiler dosyadan daha once kesin olarak cikarilmistir. Özetlerken taraflari veya mahkeme adini karistirmamak icin daima bu bilgileri referans al:
        {metadata}
        
        ÖNEMLİ KURALLAR:
        1. Sadece ve sadece saf JSON verisi döndür. Markdown (```json) veya ek açıklama kullanma.
        2. "taraflarin_iddialari" alanında; kimin "Davacı", kimin "Davalı" veya "Temyiz Eden" olduğunu karıştırma.
        3. "hukuki_gerekce" alanında; mahkemenin dayandığı Kanun numaralarını (Örn: 213 s. VUK) ve madde numaralarını mutlaka belirt.
        4.  Mahkeme adı notlar içinde geçiyorsa kullan!!!

        İSTENEN FORMAT:
        {{
            "davanin_konusu": "Dava konusu olan işlem, ceza veya uyuşmazlığın anlaşılır tanımı.",
            "taraflarin_iddialari": "Dava açan tarafın (veya Davacı'nın) temel argümanları ile Karşı tarafın veya Temyiz eden tarafın (veya Davalı'nın') savunması.",
            "hukuki_gerekce": "Mahkemenin karara varırken dayandığı kanun maddeleri, tebliğler ve kurduğu hukuki mantık.", (Karşı Oy veya (X) kısmında geçen gerekçeleri YOK SAY!)
            "sonuc_ve_hukum": "Mahkemenin nihai kararı ve davanın sonucu. SONUCU NET BİR ŞEKİLDE BELİRT!!"
        }}

        ÖZET NOTLAR:
        {text}
        """
        
        reduce_prompt = PromptTemplate.from_template(reduce_template)
        
        # ASYNC LLM CALL
        raw_output = await llm_summarizer.ainvoke(reduce_prompt.format(text=birlestirilmis_metin, metadata=metadata_text))
        
        cleaned_json_string = clean_markdown_json(raw_output)
        
        # JSON Parse
        json_output = {}
        try:
            json_output = json.loads(cleaned_json_string)
        except json.JSONDecodeError as e:
            logger.warning(f"Model bozuk JSON üretti, string olarak kaydediliyor. Hata: {e}")
            json_output = {"raw_text": cleaned_json_string, "error": "JSON Parse Hatası"}

        # Tool Sonucu Dön
        return json.dumps(json_output, ensure_ascii=False)

    except Exception as e:
        logger.error(f"Genel Tool Hatası: {e}")
        return json.dumps({"error": str(e)})

# endregion