import os
import json
import sys
import asyncio
import random
import logging

# Dosya yollarını görebilmesi için
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

# 1. IMPORTLAR
try:
    from agent import metadata_agent_node # Agent dosyan (Async)
    from utils.states import SharedState 
except ImportError as e:
    print(f"[ERROR] Import yapilamadi. Hata: {e}")
    exit()

# Loglama
logging.basicConfig(level=logging.INFO, format="%(message)s")
logger = logging.getLogger(__name__)

# ============================================================================
# METADATA İÇİN RASTGELE SORU LİSTESİ
# ============================================================================
QUERY_LIST = [
    "Davada taraflar kimler?",
    "Bu davanın esas numarası ve karar tarihi nedir?",
    "Davacı ve davalı isimlerini listele.",
    "Mahkeme hangi tarihte karar vermiştir?",
    "Davanın türü nedir (Hukuk, Ceza, İdari)?",
    "Karar numarasını ve mahkeme adını getir.",
    "Taraflar (Davacı/Davalı) hakkında bilgi ver.",
    "Dosyadaki tarih bilgileri nelerdir?",
    "Kim kime dava açmış?"
]

# ============================================================================
# ASYNC TEST FONKSİYONU
# ============================================================================

async def run_test():
    # 1. Klasör ve Çıktı Yolları
    base_dir = os.path.dirname(os.path.abspath(__file__))
    input_folder = os.path.join(base_dir, "test/data") 
    output_jsonl_path = os.path.join(base_dir, "test/test_results_metadata.jsonl")

    # Klasör Kontrolü
    if not os.path.exists(input_folder):
        logger.error(f"[ERROR] Veri klasoru bulunamadi: {input_folder}")
        return

    dosyalar = [f for f in os.listdir(input_folder) if f.endswith(".txt")]
    
    if not dosyalar:
        logger.warning("[UYARI] Klasörde hiç .txt dosyası yok.")
        return

    logger.info(f"\n[INFO] Toplam {len(dosyalar)} adet dosya bulundu. Test basliyor...")
    logger.info("=" * 60)

    # Dosyayı temizle
    if os.path.exists(output_jsonl_path): 
        os.remove(output_jsonl_path)

    basarili_sayisi = 0
    hatali_sayisi = 0

    # 2. DÖNGÜ BAŞLIYOR (HER DOSYA İÇİN)
    for i, dosya_adi in enumerate(dosyalar, 1):
        full_file_path = os.path.join(input_folder, dosya_adi)
        
        # --- RASTGELE SORU SEÇİMİ ---
        current_query = random.choice(QUERY_LIST)

        logger.info(f"\nProcessing [{i}/{len(dosyalar)}]: {dosya_adi}")
        logger.info(f"[SORU] {current_query}") # Hangi sorunun sorulduğunu gör

        # Fake State Oluştur
        fake_state: SharedState = {
            "request_id": f"TEST-{i:03d}",
            "user_query": current_query, # <--- RASTGELE SEÇİLEN SORU
            "file_path": full_file_path,
            "global_state": {
                "status": "PROCESSING",
                "current_stage": "METADATA",
                "error_log": None
            },
            "routing_state": {},
            "agent_states": {
                "agent_1_metadata": {"is_executed": False, "success": False, "data": None, "result": None, "error": None},
                "agent_2_summarizer": {},
                "agent_3_person": {},
                "agent_4_multicase": {}
            }
        }

        try:
            # --- NODE FONKSİYONUNU ÇAĞIR (ASYNC/AWAIT) ---
            # Agent fonksiyonumuz 'async def' olduğu için await şart!
            result_state = await metadata_agent_node(fake_state)
            
            # Sonuçları Al
            metadata_result = result_state["agent_states"]["agent_1_metadata"]
            
            if metadata_result["success"]:
                logger.info("   [DURUM] BASARILI")
                
                # Çıktı Kaydı Oluştur
                record = {
                    "dosya_adi": dosya_adi,
                    "sorulan_soru": current_query, # Kayıtta da görünsün
                    "dosya_yolu": full_file_path,
                    "cikarilan_veri": metadata_result["data"],
                    "llm_cevabi": metadata_result["result"]
                }
                
                # JSONL Dosyasına Ekle
                with open(output_jsonl_path, "a", encoding="utf-8") as f_out:
                    json.dump(record, f_out, ensure_ascii=False)
                    f_out.write("\n")
                
                basarili_sayisi += 1
            else:
                logger.info("   [DURUM] BASARISIZ")
                logger.error(f"   [HATA] {metadata_result['error']}")
                hatali_sayisi += 1

        except Exception as e:
            logger.error(f"   [CRITICAL ERROR] Dosya islenirken kod patladi: {e}")
            hatali_sayisi += 1

    # 3. ÖZET RAPOR
    logger.info("\n" + "=" * 60)
    logger.info(f"TEST TAMAMLANDI")
    logger.info(f"Basarili: {basarili_sayisi}")
    logger.info(f"Hatali  : {hatali_sayisi}")
    logger.info(f"Sonuclar suraya yazildi: {output_jsonl_path}")
    logger.info("=" * 60)

if __name__ == "__main__":
    # Async fonksiyonu çalıştırmak için
    asyncio.run(run_test())