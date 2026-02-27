import numpy as np
import torch
from sentence_transformers import SentenceTransformer
from numpy.linalg import norm

class vLLMSemanticRouter:
    def __init__(self, threshold=0.55):
        # 1. Donanım kontrolü: Varsa GPU (CUDA veya Apple Silicon MPS), yoksa CPU kullan
        self.device = (
            "cuda" if torch.cuda.is_available() 
            else "cpu"
        )
        print(f"Model {self.device.upper()} üzerinde yükleniyor...")
        
        # 2. Hugging Face'ten vLLM Semantic Router (MoM) modelini çekiyoruz
        # Bu model özellikle ajan yönlendirmeleri ve uzun bağlamlar (32k) için eğitilmiştir.
        self.model = SentenceTransformer(
            'llm-semantic-router/mmbert-embed-32k-2d-matryoshka',
            device=self.device
        )
        self.threshold = threshold
        
        # Agent'larımızın uzmanlık alanlarını temsil eden örnek cümleler
        self.routes = {
            "agent_1_metadata": [
                # Temel kimlik ve numara bilgileri
                "Bu kararın tarihi, esas ve karar numarası nedir?",
                "Bu hukuki belgenin künyesini ve temel bilgilerini çıkar.",
                "Dosyanın Yargıtay veya İstinaf numarası var mı?",
                # Kişi ve kurum bilgileri
                "Dosyadaki tarafların (davacı/davalı) isimlerini ve mahkeme adını bul.",
                "Kararı veren hakimin, savcının veya katiplerin adlarını getir.",
                "Davacı ve davalı tarafın vekilleri (avukatları) kimler?",
                "Tarafların T.C. kimlik numarası veya vergi numarası bilgilerini ayıkla.",
                # Dava türü ve durumu
                "Davanın açılış tarihi ve tebliğ tarihi nedir?",
                "Bu davanın konusu (müddeabih) tam olarak nedir?",
                "Uyuşmazlık türü ve mahkemenin yetki alanı hangi şehir?"
            ],
            
            "agent_2_summarizer": [
                # Klasik özetleme
                "Bu dava dosyasının özetini çıkarır mısın?",
                "Karar metnini kısaltıp bana ana hatlarını ver.",
                "Bu uzun hukuki metni karmaşadan arındırıp kısaca anlat.",
                "Uzun lafın kısası, bu mahkeme kararı ne anlama geliyor?",
                # Argüman ve Gerekçe özetleme
                "Tarafların temel iddialarını ve mahkemenin nihai kararını özetle.",
                "Hakim bu davayı neden reddetmiş/kabul etmiş, gerekçeli kararın özü ne?",
                "Bilirkişi raporunun ulaştığı sonuçları ve kanaati iki paragrafta toparla.",
                "Olayın geçmişini ve maddi vakıaları sırasıyla özet geç."
            ],
            
            "agent_5_task_extractor": [
                # Süreler ve Başvurular
                "Bu karardan sonra yapmamız gereken hukuki işlemler neler?",
                "Müvekkil için itiraz dilekçesini ne zamana kadar vermeliyim?",
                "İstinaf veya temyiz yolu açık mı, kanun yolu süresi kaç gün?",
                "Kararın kesinleşme şerhi alınacak mı, beklemem gereken süre var mı?",
                # Görev dağılımı
                "Dosyada belirtilen görevleri ve son tarihleri (deadline) çıkar.",
                "Bu metindeki avukatın alması gereken aksiyonları listele.",
                "Davacı tarafın yapması gerekenler nelerdir?",
                "Davalı tarafın yapması gerekenler nelerdir?",
                # Finansal Aksiyonlar
                "Yatırılması gereken harç, gider avansı veya vekalet ücreti var mı?",
                "Karar sonrası icraya konulacak bir tazminat veya alacak kalemi çıkmış mı?",
                "Karşı tarafa ödenmesi gereken mahkeme masraflarını hesapla."
            ]
        }
        
        self.route_names = []
        self.route_embeddings = []
        
        # Başlangıçta tüm rotaları gömüyoruz (sadece 1 kez çalışır)
        self._prepare_embeddings()
        print("Router kullanıma hazır!\n")

    def _prepare_embeddings(self):
        for route_name, examples in self.routes.items():
            # Yeni model Matryoshka mimarisi kullandığı için vektörler çok daha yoğun ve zengindir
            embeddings = self.model.encode(examples)
            for emb in embeddings:
                self.route_embeddings.append(emb)
                self.route_names.append(route_name)
                
        self.route_embeddings = np.array(self.route_embeddings)

    def cosine_similarity(self, vec1, vec2):
        return np.dot(vec1, vec2) / (norm(vec1) * norm(vec2))

    def get_route(self, user_query):
        # Kullanıcının sorusunu vLLM modeliyle vektöre çevir
        query_embedding = self.model.encode(user_query)
        
        # RAM'deki hazır niyetlerle (intent) karşılaştır
        similarities = [self.cosine_similarity(query_embedding, doc_emb) 
                       for doc_emb in self.route_embeddings]
        
        best_match_idx = np.argmax(similarities)
        best_score = similarities[best_match_idx]
        best_route = self.route_names[best_match_idx]
        
        if best_score < self.threshold:
            return "genel_sohbet_agent", best_score
            
        return best_route, best_score

# --- KULLANIM TESTİ ---
if __name__ == "__main__":
    # Eşik değerini (threshold) projenin hassasiyetine göre ayarlayabilirsin
    router = vLLMSemanticRouter(threshold=0.55)
    
    test_queries = [
        # --- NET NİYETLER (Kolay Senaryolar) ---
        "Dava dosyasında davalı tarafın adı nedir?", # Beklenen: agent_1_metadata
        "Şu 40 sayfalık gerekçeli kararı oku da bana davanın neden reddedildiğini iki paragrafta özetle.", # Beklenen: agent_2_summarizer
        "Karar tebliğ edildi, istinaf başvuru süremiz kaç gün ve yatırmamız gereken maktu harç ne kadar?", # Beklenen: agent_5_task_extractor
        "Kolay gelsin, bugünkü duruşmalarım neler?", # Beklenen: genel_sohbet_agent (veya eşik altı kalıp fallback)

        # --- SINIRLARI ZORLAYANLAR (Edge Cases) ---
        "Hakim bey davayı reddetmiş, şimdi müvekkil için itiraz dilekçesini ne zamana kadar vermeliyim?", 
        # Beklenen: agent_5_task_extractor (İçinde 'reddetmiş' geçse de asıl niyet 'ne zamana kadar vermeliyim' yani süre/aksiyon)
        
        "Dosyadaki bilirkişi raporunun tarihini ve ulaştığı nihai sonucu kısaca toparlar mısın?", 
        # Beklenen: agent_2_summarizer (Tarih geçiyor ama asıl istenen metnin toparlanması/özetlenmesi)
        
        "Davacı şirketin vergi kimlik numarası ile davanın açıldığı mahkeme adını listele.", 
        # Beklenen: agent_1_metadata (Tamamen spesifik bilgi çekme)

        # --- ÇOKLU NİYET (Multi-Intent / En Zor Senaryo) ---
        "Bana bu kararın bir özetini çıkar, ayrıca temyiz süresinin geçmesine kaç gün kaldığını hesapla."
        # Beklenen: Kararsızlık veya en yüksek skoru verene atanması (Hem özet hem aksiyon isteniyor)
    ]
    
    for query in test_queries:
        hedef_agent, skor = router.get_route(query)
        print(f"Sorgu: '{query}'")
        print(f"Hedef Agent: {hedef_agent} (Güven Skoru: {skor:.3f})\n")
        print("-" * 50)