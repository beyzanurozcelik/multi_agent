import os
import sys
import asyncio

# -------------------------------------------------------------------------
# KURULUM VE IMPORTLAR
# -------------------------------------------------------------------------

# Python'ın modülleri bulabilmesi için proje kök dizinini yola ekliyoruz
current_dir = os.path.dirname(os.path.abspath(__file__))
sys.path.append(current_dir)

try:
    # utils klasörü zaten aynı dizinde olduğu için direkt böyle çağırıyoruz
    from utils.database import get_metadata_by_file_id
except ImportError as e:
    print(f"[HATA] 'utils.database' import edilemedi. Detay: {e}")
    sys.exit(1)

try:
    # Kopru fonksiyonumuzu import ediyoruz (Klasor yapiniza gore ayarlayin)
    # Eger graph.py dogrudan agents/metadata_agent icindeyse:
    from graph import metadata_agent_wrapper
except ImportError as e:
    print("[HATA] Moduller bulunamadi. Lutfen klasor yapisinin dogrulugundan emin olun.")
    print(f"Detay: {e}")
    sys.exit(1)

# -------------------------------------------------------------------------
# TEST SENARYOSU HAZIRLIGI
# -------------------------------------------------------------------------

def create_dummy_metadata_file():
    """Test icin gecici bir dava dosyasi olusturur."""
    os.makedirs("txts", exist_ok=True)
    file_path = "txts/test_metadata_doc.txt"
    
    content = """
    T.C.
    ANKARA 3. ASLIYE HUKUK MAHKEMESI
    GEREKCELI KARAR
    
    ESAS NO      : 2023/154
    KARAR NO     : 2024/88
    KARAR TARIHI : 12.05.2024
    
    DAVACI       : Ahmet Yilmaz
    DAVALI       : XYZ Insaat Anonim Sirketi
    DAVA TURU    : Alacak (Is Kavrami Kapsaminda)
    
    GEREGI DUSUNULDU:
    Davaci tarafin actigi alacak davasinin kisman kabulune karar verilmistir...
    """
    
    if not os.path.exists(file_path):
        with open(file_path, "w", encoding="utf-8") as f:
            f.write(content.strip())
        print(f"[BILGI] Ornek dosya olusturuldu: {file_path}")
    
    return file_path

# -------------------------------------------------------------------------
# ANA TEST BLOGU (ASYNC)
# -------------------------------------------------------------------------

async def run_orchestrator_simulation():
    print("\n" + "="*60)
    print("METADATA AGENT - ORKESTRATOR SIMULASYONU")
    print("="*60)

    # 1. Dosyayi Hazirla
    file_path = "metadata_extractor_agent/test/data/54001900.txt"
    
    # Sistemin asil uretecegi dosya kimligini (ID) simule ediyoruz
    test_file_id = "54001900"

    # 2. Mock Shared State (Orkestratorun Hafizasi) Hazirla
    mock_shared_state = {
        "request_id": "TEST-REQ-002",
        "user_query": "Bu davanin esas numarasi nedir ve hangi tarihte karara baglanmistir?",
        "file_id": test_file_id,    
        "file_path": file_path,     
        "target_side": None,        # Metadata ajani icin taraf onemli degil
        "global_state": {},
        "routing_state": {},
        "agent_states": {} 
    }

    print(f"\n[GIRIS] STATE (Orkestratorden Gelen):")
    print(f"   - Dosya ID: {mock_shared_state['file_id']}")
    print(f"   - Dosya Yolu: {mock_shared_state['file_path']}")
    print(f"   - Kullanici Sorusu: '{mock_shared_state['user_query']}'")

    # 3. AJANI CALISTIR (Wrapper Fonksiyonu Asenkron cagirilir)
    print("\n[ISLEM] Ajan calistiriliyor (Bu islem birkac saniye surebilir)...")
    
    try:
        # Await kullaniyoruz cunku wrapper'imiz artik async
        result_updates = await metadata_agent_wrapper(mock_shared_state)
    except Exception as e:
        print(f"\n[KRITIK HATA] Ajan calisirken hata olustu: {e}")
        import traceback
        traceback.print_exc()
        return

    # 4. SONUCLARI ANALIZ ET
    print("\n" + "="*60)
    print("SONUC RAPORU (Orkestratore Donen Veri)")
    print("="*60)
    
    agent_result = result_updates.get("agent_states", {}).get("agent_1_metadata", {})
    
    success = agent_result.get("success")
    output_text = agent_result.get("output")
    db_pointer = agent_result.get("data_pointer")
    
    if success:
        print("[DURUM] BASARILI")
        print("\n[LLM Ciktisi / Kullaniciya Gosterilecek Mesaj]:")
        print("-" * 40)
        print(output_text)
        print("-" * 40)
        
        print(f"\n[Veritabani Referansi (Pointer)]: {db_pointer}")
        
        # 5. SQL DB KONTROLU
        # 5. SQL DB KONTROLU
        if db_pointer:
            print(f"\n[KONTROL] SQL Veritabani '{db_pointer}' ID'si ile kontrol ediliyor...")
            db_metadata = get_metadata_by_file_id(db_pointer)
            
            if db_metadata:
                print(f"[BASARILI] DB Dogrulandi! Iste veritabanindan okunan ust veriler:")
                
                # YENI: db_metadata zaten o raw_json'un ta kendisi! 
                # Daha şık görünmesi için json kütüphanesiyle formatlayıp ekrana basıyoruz:
                import json
                formatted_json = json.dumps(db_metadata, ensure_ascii=False, indent=4)
                print(f"    Metadata:\n{formatted_json}")
                
            else:
                print(f"[HATA] Veritabaninda '{db_pointer}' file_id'sine ait kayit bulunamadi!")
    else:
        print("[DURUM] BASARISIZ")
        print(f"Hata Mesaji: {output_text}")

if __name__ == "__main__":
    # Asenkron fonksiyonu calistiriyoruz
    asyncio.run(run_orchestrator_simulation())