import json
import sqlite3
import uuid
import logging

logger = logging.getLogger(__name__)

DB_PATH = "database/hukuk_asistani.db"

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

def save_metadata_to_db(file_id: str, data: dict):
    """
    Çıkarılan metadatayı SQL tablosuna kaydeder.
    """
    if not data:
        return
        
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    
    record_id = f"meta_{uuid.uuid4().hex[:8]}"
    raw_json_str = json.dumps(data, ensure_ascii=False)
    
    # Taraflar listesini string'e cevirerek kaydedelim (SQL'de hata almamak icin)
    taraflar_str = str(data.get("taraflar", ""))
    
    cursor.execute('''
        INSERT OR REPLACE INTO metadatas (id, file_id, mahkeme_adi, dosya_no, dava_tarihi, belge_turu, taraflar, raw_json)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
    ''', (
        record_id,
        file_id,
        str(data.get("mahkeme_adi", "")),
        str(data.get("dosya_no", "")),
        str(data.get("dava_tarihi", "")),
        str(data.get("belge_turu", "")),
        taraflar_str,
        raw_json_str
    ))
    
    conn.commit()
    conn.close()
    logger.info(f"[Database] '{file_id}' dosyasina ait metadata SQL'e kaydedildi.")