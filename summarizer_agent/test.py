import os
import sys
import asyncio

# -------------------------------------------------------------------------
# KURULUM VE IMPORTLAR
# -------------------------------------------------------------------------

# Python'in modulleri bulabilmesi icin proje kok dizinini yola ekliyoruz
project_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if project_root not in sys.path:
    sys.path.append(project_root)

# Veritabani modulumuzu import ediyoruz
try:
    from utils.database import get_summary_by_file_id
except ImportError as e:
    print(f"[HATA] 'utils.database' import edilemedi. Detay: {e}")
    sys.exit(1)

try:
    # Kopru fonksiyonumuzu import ediyoruz
    from graph import summarizer_agent_wrapper
except ImportError as e:
    print(f"[HATA] 'graph.py' import edilemedi. Lutfen klasor yapisini kontrol edin. Detay: {e}")
    sys.exit(1)

# -------------------------------------------------------------------------
# TEST SENARYOSU HAZIRLIGI
# -------------------------------------------------------------------------

def create_dummy_case_file():
    """Test icin gecici bir dava dosyasi olusturur."""
    os.makedirs("txts", exist_ok=True)
    file_path = "txts/test_summary_doc.txt"
    
    content = """
    T.C. YARGITAY 9. HUKUK DAIRESİ
    ESAS NO: 2021/1234
    KARAR NO: 2021/5678
    INCELENEN KARARIN MAHKEMESİ: Is Mahkemesi
    DAVACI: Isci Ahmet
    DAVALI: XYZ Insaat A.S.
    DAVA TURU: Alacak (Kidem, Ihbar Tazminati, Fazla Mesai)
    
    OZET VE GEREKCE: 
    Davaci isci, is sozlesmesinin isveren tarafindan haksiz ve bildirimsiz olarak feshedildigini iddia ederek kidem ve ihbar tazminati ile odenmeyen fazla mesai ucretlerinin tahsilini talep etmistir. Davali isveren ise iscinin aralikli olarak mazeretsiz devamsizlik yaptigini, is akdinin hakli nedenle feshedildigini savunarak davanin reddini istemistir. 
    Yerel mahkeme tarafindan toplanan deliller ve bilirkisi raporu dogrultusunda davanin kismen kabulune karar verilmistir. Taraf vekillerince hukum temyiz edilmistir. 
    Yargitay incelemesinde; fazla mesai hesaplamasinda hakkaniyet indirimi yapilmamasi ve iscinin devamsizlik tutanaklarinin yeterince incelenmemesi hatali bulunarak yerel mahkeme karari bozulmustur.
    """
    
    if not os.path.exists(file_path):
        with open(file_path, "w", encoding="utf-8") as f:
            f.write(content.strip())
        print(f"[BILGI] Ornek dava dosyasi olusturuldu: {file_path}")
    
    return file_path

# -------------------------------------------------------------------------
# ANA TEST BLOGU (ASYNC)
# -------------------------------------------------------------------------

async def run_orchestrator_simulation():
    print("\n" + "="*60)
    print("SUMMARIZER AGENT - ORKESTRATOR SIMULASYONU")
    print("="*60)

    # 1. Dosyayi Hazirla
    file_path = "summarizer_agent/test/data/54001900.txt"
    
    # Sistemin asil uretecegi dosya kimligini (ID) simule ediyoruz
    test_file_id = "54001900"

    # 2. Mock Shared State (Orkestratorun Hafizasi) Hazirla
    mock_shared_state = {
        "request_id": "TEST-REQ-003",
        "user_query": "Bu davanin konusu ve Sayıştay'ın verdigi sonuc nedir kisaca aciklar misin?",
        "file_id": test_file_id,    
        "file_path": file_path,     
        "target_side": None,        # Ozet ajani icin taraf onemli degil
        "global_state": {},
        "routing_state": {},
        "agent_states": {} 
    }

    print(f"\n[GIRIS] STATE (Orkestratorden Gelen):")
    print(f"   - Dosya ID: {mock_shared_state['file_id']}")
    print(f"   - Dosya Yolu: {mock_shared_state['file_path']}")
    print(f"   - Kullanici Sorusu: '{mock_shared_state['user_query']}'")

    # 3. AJANI CALISTIR (Wrapper Fonksiyonu Asenkron cagirilir)
    print("\n[ISLEM] Ajan calistiriliyor (LLM okumasi yapacagi icin biraz surebilir)...")
    
    try:
        result_updates = await summarizer_agent_wrapper(mock_shared_state)
    except Exception as e:
        print(f"\n[KRITIK HATA] Ajan calisirken hata olustu: {e}")
        import traceback
        traceback.print_exc()
        return

    # 4. SONUCLARI ANALIZ ET
    print("\n" + "="*60)
    print("SONUC RAPORU (Orkestratore Donen Veri)")
    print("="*60)
    
    agent_result = result_updates.get("agent_states", {}).get("agent_2_summarizer", {})
    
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
        if db_pointer:
            print(f"\n[KONTROL] SQL Veritabani '{db_pointer}' ID'si ile kontrol ediliyor...")
            db_summary = get_summary_by_file_id(db_pointer)
            
            if db_summary:
                print(f"[BASARILI] DB Dogrulandi! Iste veritabanindan okunan kayitli ozet:")
                # Cok uzun olmamasi icin ilk 300 karakterini basiyoruz
                print(f"   Ozet (Ilk 300 karakter): {db_summary[:300]}...")
            else:
                print(f"[HATA] Veritabaninda '{db_pointer}' file_id'sine ait kayit bulunamadi!")
    else:
        print("[DURUM] BASARISIZ")
        print(f"Hata Mesaji: {output_text}")

if __name__ == "__main__":  
    # Asenkron fonksiyonu calistiriyoruz
    asyncio.run(run_orchestrator_simulation())