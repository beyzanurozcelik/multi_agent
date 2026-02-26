import os
import sys
import asyncio
import logging

# -------------------------------------------------------------------------
# KURULUM VE IMPORTLAR
# -------------------------------------------------------------------------

# Loglari ekranda gorebilmek icin
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    handlers=[logging.StreamHandler(sys.stdout)]
)

# Python'in modulleri bulabilmesi icin proje kok dizinini yola ekliyoruz
project_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if project_root not in sys.path:
    sys.path.append(project_root)

try:
    from router_agent.graph import router_agent_wrapper
except ImportError as e:
    print(f"[HATA] 'graph.py' import edilemedi. Lutfen klasor yapisini kontrol edin. Detay: {e}")
    sys.exit(1)

# -------------------------------------------------------------------------
# ANA TEST BLOGU (ASYNC)
# -------------------------------------------------------------------------

async def run_router_simulation():
    print("\n" + "="*60)
    print("ROUTER AGENT - TRAFIK POLISI SIMULASYONU")
    print("="*60)

    # Test edecegimiz 3 farkli senaryo
    test_queries = [
        "Bu davanin esas numarasi ve karari veren mahkemenin adi nedir?", 
        "Davanin konusu tam olarak ne ve mahkeme nasil bir sonuc verdi?",
        "Ben davali tarafim, yatirmam gereken bir bilirkisi ucreti veya yetistirmem gereken bir dilekce suresi var mi?"
    ]

    for i, query in enumerate(test_queries, 1):
        print(f"\n\n{'='*40}")
        print(f"TEST SENARYOSU {i}")
        print(f"{'='*40}")
        
        # Sifirdan temiz bir mock state olusturuyoruz
        mock_shared_state = {
            "request_id": f"TEST-ROUTER-00{i}",
            "user_query": query,
            "file_id": "DOC-ROUTER-TEST",
            "file_path": "dummy/path.txt",
            "target_side": None,
            "global_state": {
                "status": "PENDING",
                "current_stage": "INITIALIZED",
                "error_log": None
            },
            "routing_state": {
                "selected_path": [],
                "next_agent": None
            },
            "agent_states": {}
        }

        print(f"[SORU]: '{query}'\n")

        try:
            # Ajani calistir
            result_updates = await router_agent_wrapper(mock_shared_state)
            
            # Sonuclari cek
            routing_result = result_updates.get("routing_state", {})
            global_result = result_updates.get("global_state", {})
            
            next_agent = routing_result.get("next_agent")
            path = routing_result.get("selected_path")
            new_stage = global_result.get("current_stage")
            
            print("\n[SONUC]")
            print(f"  -> Secilen Ajan : {next_agent}")
            print(f"  -> Guncel Rota  : {path}")
            print(f"  -> Yeni Asama   : {new_stage}")
            
        except Exception as e:
            print(f"\n[HATA] Test {i} sirasinda bir seyler patladi: {e}")

if __name__ == "__main__":
    asyncio.run(run_router_simulation())