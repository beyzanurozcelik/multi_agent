import re
import os
from bs4 import BeautifulSoup
import json

def read_text_file(file_path):
    """Verilen yoldaki .txt dosyasını okur."""
    if not os.path.exists(file_path):
        print(f"HATA: Dosya bulunamadı -> {file_path}")
        return None
    
    with open(file_path, "r", encoding="utf-8") as f:
        return f.read()

def clean_legal_html(raw_html):
    """
    HTML etiketlerini temizler, gereksiz boşlukları atar.
    LLM'e girecek temiz metni hazırlar.
    """
    if not raw_html or not isinstance(raw_html, str): 
        return ""

    soup = BeautifulSoup(raw_html, "html.parser")
    text = soup.get_text(separator="\n")

    text = re.sub(r'\n{3,}', '\n\n', text)

    lines = [line.strip() for line in text.split('\n') if line.strip()]
    
    return "\n".join(lines)

def clean_and_parse_json(text):
    """
    LLM çıktısını temizler ve Python sözlüğüne (dict) çevirir.
    Markdown taglerini, baştaki/sondaki konuşma metinlerini atar.
    Sadece { ... } arasını alır.
    """
    if not text:
        return None

    text = text.replace("```json", "").replace("```", "")
    
    text = text.strip()

    try:
        start_idx = text.find('{')
        end_idx = text.rfind('}')
        
        if start_idx == -1 or end_idx == -1:
            return None
            
        json_str = text[start_idx : end_idx + 1]
        
        return json.loads(json_str)

    except json.JSONDecodeError as e:
        print(f"JSON Parse Hatası: {e}")
        return None
    except Exception as e:
        print(f"Genel Hata (JSON Temizleme): {e}")
        return None
    
import unicodedata 

def normalize_party_data(taraflar_dict):
    """
    LLM çıktısındaki 'Davacı', 'Bilinmiyor' gibi jenerik değerleri temizler.
    Türkçe karakter (İ/I) ve veri tipi hatalarını yönetir.
    """
    if not taraflar_dict or not isinstance(taraflar_dict, dict):
        return {}

    # Yasaklı kelimeler (Karşılaştırma için İngilizce karakterlerle)
    INVALID_VALUES = {
        # Standart Tekil
        "davaci", "davali", "sanik", "katilan", "temyiz eden", "temyiz",
        "karsi taraf", "bilinmiyor", "belirsiz", "yok", "belirtilmemis",
        "isim yok", "bulunamadi", "?", "-", "tanimsiz", "null", "none", "nan",
        "alacakli", "borclu", "vekili",
        
        # Çoğul Versiyonlar (-lar/-ler)
        "davacilar", "davalilar", "saniklar", "katilanlar", 
        "alacaklilar", "borclular", "vekiller", "taraflar"
    }

    # DÜZELTİLDİ: Türkçe -> İngilizce dönüşüm tablosu
    tr_map = str.maketrans("İıŞşĞğÜüÖöÇç", "iissgguuoocc")
    
    cleaned_dict = {}

    for key, value in taraflar_dict.items():
        # 1. Tip Kontrolü: Boş veya dict gelirse '...' yap
        if value is None or isinstance(value, dict):
            cleaned_dict[key] = "..."
            continue
            
        # Liste gelirse birleştir
        if isinstance(value, list):
            value = ", ".join([str(v) for v in value])

        # 2. Hazırlık: Orijinal veriyi al
        val_real = str(value).strip()
        if not val_real:
            cleaned_dict[key] = "..."
            continue

        # Karşılaştırma için: Küçült + Türkçe karakterleri at + ASCII yap
        val_check = val_real.translate(tr_map).lower()
        # Ekstra Unicode temizliği (Garantilemek için)
        val_check = unicodedata.normalize('NFKD', val_check).encode('ASCII', 'ignore').decode('utf-8')

        # 3. Filtreleme
        # Yasaklı listede mi veya değer anahtar kelimenin aynısı mı? (Örn: 'Davacı')
        key_check = key.split("_")[0].translate(tr_map).lower()
        
        if val_check in INVALID_VALUES:
            cleaned_dict[key] = "..."
        elif key_check in val_check and len(val_real) < 15:
            cleaned_dict[key] = "..."
        else:
            cleaned_dict[key] = val_real

    return cleaned_dict

def normalize_date(date_str):
    """
    Farklı formatlardaki tarihleri (22.5.2009, 22/05/2009, 22-5-2009)
    standart DD.MM.YYYY formatına çevirir (22.05.2009).
    """
    if not date_str or date_str in ["...", "Bulunamadı", "Bilinmiyor", None]:
        return "..."

    try:
        # Regex Açıklaması:
        # (\d{1,2})  -> 1 veya 2 haneli gün
        # [./-]      -> Nokta, taksim veya tire ayracı
        # (\d{1,2})  -> 1 veya 2 haneli ay
        # [./-]      -> Ayraç
        # (\d{4})    -> 4 haneli yıl
        match = re.search(r'(\d{1,2})[./-](\d{1,2})[./-](\d{4})', str(date_str))
        
        if match:
            day, month, year = match.groups()
            
            # zfill(2): Tek haneyse başına 0 ekle (5 -> 05)
            return f"{day.zfill(2)}.{month.zfill(2)}.{year}"
            
        return date_str # Format uymuyorsa olduğu gibi bırak (Örn: "2023 yılı")
        
    except Exception:
        return date_str