import sqlite3

def init_db():
    conn = sqlite3.connect('isletme.db')
    cursor = conn.cursor()
    
    # Randevular tablosu (Esnek yapı)
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS randevular (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            musteri_ad TEXT NOT NULL,
            telefon TEXT,
            islem TEXT,
            tarih TEXT,
            saat TEXT,
            durum TEXT DEFAULT 'Beklemede'
        )
    ''')
    
    conn.commit()
    conn.close()

if __name__ == "__main__":
    init_db()
    print("Veritabanı ve tablolar başarıyla oluşturuldu!")