import json
import sqlite3
import uuid
import logging
import os

logger = logging.getLogger(__name__)

# Veritabanı dosyamızın adı ve yolu
DB_PATH = "database/hukuk_asistani.db"

def init_db(reset=False):
    """
    Sistem ilk ayağa kalktığında çalıştırılacak fonksiyon.
    Veritabanını ve gerekli tabloları (eğer yoksa) oluşturur.
    reset=True parametresi verilirse mevcut tabloları silip veritabanını sıfırlar.
    """
    # Klasörün var olduğundan emin olalım
    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
    
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    
    if reset:
        cursor.execute("DROP TABLE IF EXISTS tasks")
        cursor.execute("DROP TABLE IF EXISTS metadatas")
        cursor.execute("DROP TABLE IF EXISTS summaries")
        logger.info("[Database] Eski tablolar silindi. Veritabanı baştan oluşturuluyor.")
    
    # 1. GÖREVLER (Tasks) TABLOSU
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS tasks (
            id TEXT PRIMARY KEY,
            file_id TEXT,
            role TEXT,
            description TEXT,
            deadline TEXT,
            amount TEXT
        )
    ''')
    
    # 2. ÜST VERİLER (Metadatas) TABLOSU
    # Her dosyanın sadece 1 tane metadata'sı olacağı için file_id UNIQUE yapıldı.
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS metadatas (
            id TEXT PRIMARY KEY,
            file_id TEXT UNIQUE,
            mahkeme_adi TEXT,
            dosya_no TEXT,
            dava_tarihi TEXT,
            belge_turu TEXT,
            taraflar TEXT,
            raw_json TEXT
        )
    ''')

    # 3. ÖZETLER (Summaries) TABLOSU
    # Her dosyanın 1 tane genel özeti olacağı için file_id UNIQUE yapıldı.
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS summaries (
            id TEXT PRIMARY KEY,
            file_id TEXT UNIQUE,
            summary_text TEXT
        )
    ''')
    
    conn.commit()
    conn.close()
    logger.info("[Database] Tablolar başarıyla kontrol edildi/oluşturuldu (tasks, metadatas, summaries).")

def get_metadata_by_file_id(file_id: str) -> dict:
    """
    Veritabanından file_id'ye göre metadata arar.
    Bulursa dict olarak döner, bulamazsa None döner.
    """
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()
    
    cursor.execute("SELECT * FROM metadatas WHERE file_id = ?", (file_id,))
    row = cursor.fetchone()
    conn.close()
    
    if row:
        logger.info(f"[Database] '{file_id}' icin metadata veritabaninda bulundu.")
        # Her seyi raw_json icinde tutacagimiz icin direkt onu parse ediyoruz
        if row["raw_json"]:
            try:
                return json.loads(row["raw_json"])
            except json.JSONDecodeError:
                pass
        return dict(row)
        
    return None

# Bu dosya doğrudan çalıştırıldığında veritabanını baştan kurar
if __name__ == "__main__":
    print("Veritabanı başlatılıyor...")
    # Sadece bu dosyayı manuel çalıştırdığımızda reset atması için True veriyoruz
    init_db(reset=True)
    print("Veritabanı hazır! 'database/hukuk_asistani.db' dosyası oluşturuldu ve 3 tablo hazırlandı.")