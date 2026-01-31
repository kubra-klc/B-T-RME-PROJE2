import sqlite3
from datetime import datetime, timedelta

def add_sample_data():
    """Örnek randevular ekle"""
    conn = sqlite3.connect('isletme.db')
    cursor = conn.cursor()
    
    # Örnek randevular
    sample_data = [
        ('Ayşe Yılmaz', '05551234567', 'Lazer Epilasyon', '2026-02-01', '10:00', 'Onaylandı'),
        ('Zeynep Demir', '05559876543', 'Protez Tırnak', '2026-02-01', '14:00', 'Beklemede'),
        ('Fatma Kaya', '05557654321', 'Cilt Bakımı', '2026-02-02', '11:00', 'Onaylandı'),
        ('Merve Çelik', '05553456789', 'Lazer Epilasyon', '2026-02-02', '15:00', 'Beklemede'),
    ]
    
    for data in sample_data:
        try:
            cursor.execute('''
                INSERT INTO randevular (musteri_ad, telefon, islem, tarih, saat, durum)
                VALUES (?, ?, ?, ?, ?, ?)
            ''', data)
        except:
            pass  # Zaten varsa geç
    
    conn.commit()
    conn.close()
    print("✅ Örnek veriler eklendi!")

if __name__ == "__main__":
    add_sample_data()
