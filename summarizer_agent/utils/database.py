import sqlite3
import sys
import uuid
import json
import logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    handlers=[logging.StreamHandler(sys.stdout)]
)

logger = logging.getLogger(__name__)

# Veritabanı dosyamızın adı ve yolu
DB_PATH = "database/hukuk_asistani.db"

def get_summary_by_file_id(file_id: str):
    """
    Veritabanindan file_id'ye gore dosyanin ozetini arar.
    Bulursa metin (str) olarak doner, bulamazsa None doner.
    """
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()
    
    cursor.execute("SELECT summary_text FROM summaries WHERE file_id = ?", (file_id,))
    row = cursor.fetchone()
    conn.close()
    
    if row and row["summary_text"]:
        logger.info(f"[Database] '{file_id}' icin ozet veritabaninda bulundu.")
        return row["summary_text"]
        
    return None

def save_summary_to_db(file_id: str, summary_text: str):
    """
    Uretilen dosya ozetini SQL tablosuna kaydeder.
    """
    if not summary_text or not str(summary_text).strip():
        logger.warning(f"[Database] Kaydedilecek ozet metni bos oldugu icin '{file_id}' islenmedi.")
        return
        
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    
    record_id = f"sum_{uuid.uuid4().hex[:8]}"
    
    # Eger ayni file_id ile kayit varsa ustune yazar (UNIQUE kurali geregi)
    cursor.execute('''
        INSERT OR REPLACE INTO summaries (id, file_id, summary_text)
        VALUES (?, ?, ?)
    ''', (
        record_id,
        file_id,
        str(summary_text)
    ))
    
    conn.commit()
    conn.close()
    logger.info(f"[Database] '{file_id}' dosyasina ait ozet SQL'e kaydedildi.")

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