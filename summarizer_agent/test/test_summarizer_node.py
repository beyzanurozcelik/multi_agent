import os
import json
import sys
import asyncio
import time
import logging
import random

# Dosya yollarını görebilmesi için ana dizini ekliyoruz
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

try:
    # Test edilecek Ajanı import ediyoruz
    from agent import summarizer_agent_node 
    from utils.states import SharedState 
except ImportError as e:
    print(f"[ERROR] Import hatasi: {e}")
    exit()

# Loglama Ayarları
logging.basicConfig(
    level=logging.INFO,
    format="[%(asctime)s] %(message)s",  
    datefmt="%H:%M:%S"                   
)
logger = logging.getLogger(__name__)

QUERY_LIST = [
    "Bu davanın genel özeti nedir?",
    "Mahkeme davanın sonucunda ne karar vermiştir?",
    "Davacı tarafın temel iddiaları nelerdir?",
    "Davalı taraf kendisini nasıl savunmuştur?",
    "Mahkeme kararını hangi hukuki gerekçelere dayandırmıştır?",
    "Davanın konusu olan olay tam olarak nedir?",
    "Bu davada temyiz süreci yaşanmış mı, sonuç ne olmuş?",
    "Mahkeme hangi kanun maddelerine atıfta bulunmuştur?",
    "Dava kabul mü edildi yoksa reddedildi mi?",
    "Bu kararın en kritik noktası nedir, kısaca açıkla."
]

async def run_sequential_test():
    # 1. Klasör Yolları
    base_dir = os.path.dirname(os.path.abspath(__file__))
    
    # Okunacak .txt dosyalarının olduğu klasör
    input_folder = os.path.join(base_dir, "test/data") 
    
    # Sonuçların yazılacağı dosya
    output_jsonl_path = os.path.join(base_dir, "test_results_summarizer_seq.jsonl")

    # Klasör Kontrolü
    if not os.path.exists(input_folder):
        logger.error(f"[HATA] Klasor bulunamadi: {input_folder}")
        return

    dosyalar = [f for f in os.listdir(input_folder) if f.endswith(".txt")]
    if not dosyalar:
        logger.warning("[UYARI] Klasorde .txt dosyasi yok.")
        return

    logger.info(f"\n[BASLANGIC] SIRALI (SEQUENTIAL) OZET TESTI BASLIYOR")
    logger.info(f"[BILGI] Klasor: {input_folder}")
    logger.info(f"[BILGI] Toplam Dosya: {len(dosyalar)}")
    logger.info("-" * 60)

    # Çıktı dosyasını temizle (Sıfırdan başlasın)
    if os.path.exists(output_jsonl_path): 
        os.remove(output_jsonl_path)

    basarili_sayisi = 0
    total_start = time.time()

    # 2. DÖNGÜ: HER DOSYAYI TEK TEK İŞLE
    for i, dosya_adi in enumerate(dosyalar, 1):
        full_path = os.path.join(input_folder, dosya_adi)
        
        # --- RASTGELE SORU SEÇİMİ ---
        current_query = random.choice(QUERY_LIST)
        
        logger.info(f"\n[{i}/{len(dosyalar)}] ISLENIYOR: {dosya_adi}")
        logger.info(f"[SORU] {current_query}") # Hangi sorunun seçildiğini logla
        
        file_start = time.time()

        # FAKE STATE OLUŞTURMA
        fake_state: SharedState = {
            "request_id": f"TEST-SEQ-{i}",
            "user_query": current_query, # <--- RASTGELE SEÇİLEN SORU
            "file_path": full_path,
            "global_state": {
                "status": "PROCESSING", 
                "current_stage": "SUMMARIZER", 
                "error_log": None
            },
            "routing_state": {},
            "agent_states": {
                "agent_1_metadata": {}, 
                "agent_2_summarizer": {"is_executed": False, "success": False, "data": None, "result": None, "error": None},
                "agent_3_person": {},
                "agent_4_multicase": {}
            }
        }

        try:
            # --- AJANI ÇALIŞTIR ---
            result_state = await summarizer_agent_node(fake_state)
            
            # Sonucu Çek
            agent_res = result_state["agent_states"]["agent_2_summarizer"]
            
            elapsed = time.time() - file_start
            
            if agent_res["success"]:
                logger.info(f"   [BASARILI] ({elapsed:.1f} sn)")
                basarili_sayisi += 1
            else:
                logger.info(f"   [BASARISIZ] ({elapsed:.1f} sn)")
                logger.error(f"   [HATA DETAYI] {agent_res['error']}")

            # Kayıt Verisini Hazırla
            record = {
                "dosya": dosya_adi,
                "sorulan_soru": current_query, # <--- Hangi sorunun sorulduğunu kaydetmek önemli
                "sure_sn": round(elapsed, 2),
                "basarili": agent_res["success"],
                "ozet_verisi": agent_res["data"],
                "llm_cevabi": agent_res["result"],
                "hata": agent_res["error"]
            }

            # JSONL Dosyasına Hemen Yaz
            with open(output_jsonl_path, "a", encoding="utf-8") as f:
                json.dump(record, f, ensure_ascii=False)
                f.write("\n")
            
        except Exception as e:
            logger.error(f"   [KRITIK HATA] {e}")

    # BİTİŞ RAPORU
    total_time = time.time() - total_start
    logger.info("\n" + "-" * 60)
    logger.info(f"[SONUC] TEST TAMAMLANDI")
    logger.info(f"[SURE] Toplam Sure: {total_time:.2f} saniye")
    logger.info(f"[ISTATISTIK] Basari Orani: {basarili_sayisi}/{len(dosyalar)}")
    logger.info(f"[KAYIT] Dosya Yolu: {output_jsonl_path}")
    logger.info("-" * 60)


async def run_single_test():
    # Dosya yolu kontrolü
    base_dir = os.path.dirname(os.path.abspath(__file__))
    full_path = os.path.join(base_dir, "test/data/18502300.txt")

    if not os.path.exists(full_path):
        logger.error(f"[HATA] Dosya bulunamadi: {full_path}")
        logger.info("Lutfen TARGET_FILE degiskenini kontrol edin.")
        return

    logger.info("-" * 60)
    logger.info("[BASLANGIC] TEK DOSYA OZET TESTI")
    logger.info(f"[DOSYA] {full_path}")
    logger.info("-" * 60)

    # FAKE STATE OLUŞTURMA
    # Sanki sistemden gelmiş gibi bir State hazırlıyoruz
    fake_state: SharedState = {
        "request_id": "TEST-SINGLE-001",
        "user_query": "Bu dava hangi kanun maddelerini içerir",
        "file_path": full_path,
        
        "global_state": {
            "status": "PROCESSING", 
            "current_stage": "SUMMARIZER", 
            "error_log": None
        },
        "routing_state": {},
        
        # Diğer ajanlar boş, sadece Summarizer için yer açıyoruz
        "agent_states": {
            "agent_1_metadata": {}, 
            "agent_2_summarizer": {
                "is_executed": False, 
                "success": False, 
                "data": None, 
                "result": None, 
                "error": None
            },
            "agent_3_person": {},
            "agent_4_multicase": {}
        }
    }

    try:
        logger.info("[ISLEM] Ajan calistiriliyor (Lutfen bekleyin)...")
        
        # --- AJANI ÇALIŞTIR ---
        result_state = await summarizer_agent_node(fake_state)
        
        # Sonucu Çek
        agent_res = result_state["agent_states"]["agent_2_summarizer"]
        
        logger.info("-" * 60)
        
        if agent_res["success"]:
            logger.info("[SONUC] BASARILI")
            
            logger.info("\n--- [1] CIKARILAN OZET VERISI (JSON) ---")
            # JSON verisini okunaklı yazdır
            print(json.dumps(agent_res["data"], indent=2, ensure_ascii=False))
            
            logger.info("\n--- [2] LLM CEVABI (METIN) ---")
            print(agent_res["result"])
            
        else:
            logger.info("[SONUC] BASARISIZ")
            logger.error(f"[HATA DETAYI] {agent_res['error']}")

    except Exception as e:
        logger.error(f"[KRITIK HATA] Kod calisirken patladi: {e}")

    logger.info("-" * 60)

if __name__ == "__main__":
    try:
        asyncio.run(run_sequential_test())
    except KeyboardInterrupt:
        print("\n[BILGI] Test kullanici tarafindan durduruldu.") 