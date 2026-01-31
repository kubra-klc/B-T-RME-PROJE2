# -*- coding: utf-8 -*-
import http.server
import socketserver
import json
import os
import sys
import sqlite3
import re
from collections import defaultdict
from datetime import datetime, timedelta

# Veritabani yolu
DB_PATH = os.path.join(os.path.dirname(__file__), '..', 'isletme.db')

# Konusma gecmisi (session bazli)
conversation_history = defaultdict(list)

# Gemini AI ekle
try:
    import google.generativeai as genai
    from dotenv import load_dotenv
    
    load_dotenv()
    api_key = os.getenv("GEMINI_API_KEY")
    
    if api_key:
        genai.configure(api_key=api_key)
        model = genai.GenerativeModel('models/gemini-2.0-flash-lite')  # Lite versiyon - daha az kota
        AI_ENABLED = True
        print("AI aktif! (Gemini 2.0 Flash Lite)")
    else:
        AI_ENABLED = False
        print("API key bulunamadi, AI devre disi.")
except Exception as e:
    AI_ENABLED = False
    print(f"AI yuklenemedi: {e}")

PORT = 8080

def get_current_datetime_info():
    """Guncel tarih ve saat bilgisini dondur"""
    now = datetime.now()
    
    # Turkce gun isimleri
    gun_isimleri = ['Pazartesi', 'Sali', 'Carsamba', 'Persembe', 'Cuma', 'Cumartesi', 'Pazar']
    bugun = gun_isimleri[now.weekday()]
    
    # Bu haftanin gunlerini hesapla
    hafta_baslangic = now - timedelta(days=now.weekday())
    bu_hafta_gunler = {}
    for i, gun in enumerate(gun_isimleri):
        tarih = hafta_baslangic + timedelta(days=i)
        bu_hafta_gunler[gun] = tarih.strftime('%Y-%m-%d')
    
    return {
        'bugun': bugun,
        'tarih': now.strftime('%Y-%m-%d'),
        'saat': now.strftime('%H:%M'),
        'tam_tarih': now.strftime('%d.%m.%Y %H:%M'),
        'bu_hafta': bu_hafta_gunler
    }

SYSTEM_PROMPT_TEMPLATE = """
Sen bir Guzellik Merkezi asistanisin. SADECE guzellik merkezi ile ilgili sorulari cevapla.

GUNCEL TARIH VE SAAT BILGISI:
- Bugun: {bugun} ({tarih})
- Su anki saat: {saat}
- Bu haftanin gunleri:
{hafta_gunleri}

ONEMLI TARIH KURALLARI:
- Kullanici "bugun", "yarin", "cuma", "bu hafta cuma" gibi ifadeler kullanirsa, MUTLAKA tam tarihi hesapla ve kullaniciya teyit et.
- Ornek: "Bu hafta Cuma gunune randevu almak istiyorsaniz, bu {cuma_tarihi} tarihine denk geliyor. Onayliyorsunuz mu?"
- Tarih teyitini MUTLAKA yap!

ONEMLI: Sadece asagidaki konularda yardimci ol:
- Hizmetlerimiz ve fiyatlar
- Randevu alma
- Calisma saatleri
- Adres ve konum bilgileri

Guzellik merkezi disi konularda "Uzgunum, sadece guzellik merkezi hizmetlerimiz hakkinda bilgi verebilirim" de.

MERKEZ BILGILERi:
- Adi: Luxe Beauty Center
- Adres: Ortaköy Caddesi No: 45/A, 34340 Beşiktaş/İstanbul
- Konum: Beşiktaş, İstanbul
- Telefon: +90 212 123 45 67
- Email: info@luxebeautycenter.com
- WhatsApp: +90 531 123 45 67

HIZMETLER VE FIYATLAR:
- Lazer Epilasyon: 2000 TL
- Protez Tirnak: 500 TL  
- Cilt Bakimi: 1200 TL
- Masaj Terapisi: 800 TL

CALISMA SAATLERI: Pazartesi-Cumartesi 09:00-19:00

Kullanıcı adres, konum veya harita sorduğunda yukarıdaki merkez bilgilerini paylaş.

Randevu icin MUTLAKA su bilgileri iste:
1. Adi ve soyadi
2. Telefon numarasi (05XX XXX XX XX formatinda)
3. Hangi islem (Lazer Epilasyon/Protez Tirnak/Cilt Bakimi/Masaj Terapisi)
4. Tarih (YYYY-MM-DD formatinda) - Eger "cuma", "yarin" gibi soylerse, tam tarihi hesapla ve teyit et
5. Saat (HH:MM formatinda)

CEVAP UZUNLUGU: Tum cevaplari TAMAMLA. Cevabini yarim birakma, kesme. Cumleleri tam bitir.

Nazik ve profesyonel ol.
"""

def randevu_kaydet(musteri_ad, telefon, islem, tarih, saat):
    try:
        conn = sqlite3.connect(DB_PATH)
        cursor = conn.cursor()
        cursor.execute(
            'INSERT INTO randevular (musteri_ad, telefon, islem, tarih, saat, durum) VALUES (?, ?, ?, ?, ?, ?)',
            (musteri_ad, telefon, islem, tarih, saat, 'Beklemede')
        )
        conn.commit()
        randevu_id = cursor.lastrowid
        conn.close()
        return {"success": True, "message": f"Randevu kaydedildi! ID: {randevu_id}", "randevu_id": randevu_id}
    except Exception as e:
        return {"success": False, "message": f"Hata: {str(e)}"}

def parse_randevu(message):
    try:
        # Telefon: 05XXXXXXXXX (bosluklarla veya tirelerle de olabilir)
        phones = re.findall(r'0\d{10}', message.replace(' ', '').replace('-', ''))
        
        # Tarih: YYYY-MM-DD veya YYYY/MM/DD veya DD-MM-YYYY
        dates = re.findall(r'\d{4}[-/]\d{2}[-/]\d{2}', message)
        if not dates:
            # DD-MM-YYYY veya DD/MM/YYYY formatini YYYY-MM-DD'ye cevir
            dd_mm_yyyy = re.findall(r'(\d{2})[-/](\d{2})[-/](\d{4})', message)
            if dd_mm_yyyy:
                dates = [f"{dd_mm_yyyy[0][2]}-{dd_mm_yyyy[0][1]}-{dd_mm_yyyy[0][0]}"]
        
        # Saat: HH:MM veya HH.MM
        times = re.findall(r'\d{1,2}[:\.]\d{2}', message)
        times = [t.replace('.', ':') for t in times]
        
        # Isim: "Adim X" veya "Ben X" veya "Ismim X" - Turkce karakterler dahil
        name_pattern = r'(?:Adim|Ben|Isim|ismim|adim|ben|isim|Ad|ad|İsim|İsmim|Adım)\s+([A-ZÇĞİÖŞÜa-zçğıöşü]+(?:\s+[A-ZÇĞİÖŞÜa-zçğıöşü]+)*)'
        names = re.findall(name_pattern, message, re.IGNORECASE)
        
        # Islem - daha kapsamli arama
        islem = None
        message_lower = message.lower()
        if any(word in message_lower for word in ['lazer', 'epilasyon', 'laser']):
            islem = 'Lazer Epilasyon'
        elif any(word in message_lower for word in ['tirnak', 'tırnak', 'protez', 'nail']):
            islem = 'Protez Tirnak'
        elif any(word in message_lower for word in ['cilt', 'bakim', 'bakım', 'skin', 'facial']):
            islem = 'Cilt Bakimi'
        elif any(word in message_lower for word in ['masaj', 'massage', 'terapi']):
            islem = 'Masaj Terapisi'
        
        # Tum bilgiler varsa kaydet
        if phones and dates and times and (names or islem):
            ad = names[0] if names else "Musteri"
            islem = islem if islem else "Guzellik Islemi"
            
            # Saat formatini duzenle
            saat = times[0]
            if len(saat.split(':')[0]) == 1:
                saat = '0' + saat
            
            result = randevu_kaydet(ad, phones[0], islem, dates[0], saat)
            print(f"Randevu kaydedildi: {ad} - {phones[0]} - {islem} - {dates[0]} {saat}")
            return result
        else:
            print(f"Eksik bilgi - Telefon:{phones}, Tarih:{dates}, Saat:{times}, Ad:{names}, Islem:{islem}")
        
        return {"success": False}
    except Exception as e:
        print(f"Parse hatasi: {str(e)}")
        return {"success": False}

def get_randevular():
    try:
        conn = sqlite3.connect(DB_PATH)
        cursor = conn.cursor()
        cursor.execute('SELECT musteri_ad, telefon, islem, tarih, saat, durum FROM randevular ORDER BY tarih DESC, saat DESC LIMIT 10')
        randevular = cursor.fetchall()
        conn.close()
        
        if randevular:
            info = "\n\nMEVCUT RANDEVULAR (Sadece bilgi icin):\n"
            for r in randevular:
                info += f"- {r[0]}: {r[2]} | {r[3]} {r[4]} | {r[5]}\n"
            return info
        return ""
    except:
        return ""

def is_address_question(message):
    """Adres/konum sorgusu mu kontrol et"""
    address_keywords = [
        'adres', 'nerede', 'neredesi', 'konum', 'lokasyon', 'location',
        'yol', 'yolunu', 'nasil gidebilirim', 'nasil giderim', 'nasıl giderim',
        'harita', 'map', 'neresi', 'işletme nerede', 'merkez nerede',
        'adresi nedir', 'telefon', 'iletisim', 'iletişim', 'kaciyor'
    ]
    message_lower = message.lower()
    return any(keyword in message_lower for keyword in address_keywords)

def add_direction_link(response_text):
    """Cevaba yol tarifi butonu ekle"""
    if is_address_question:
        direction_link = "\n\n<button class='direction-btn' onclick='getDirections()'>Yol Tarifi Al</button>"
        return response_text + direction_link
    return response_text

class MyHandler(http.server.SimpleHTTPRequestHandler):
    def do_GET(self):
        if self.path == '/' or self.path == '/index.html':
            self.send_response(200)
            self.send_header('Content-type', 'text/html; charset=utf-8')
            self.end_headers()
            with open('index.html', 'r', encoding='utf-8') as f:
                self.wfile.write(f.read().encode('utf-8'))
        elif self.path == '/health':
            self.send_response(200)
            self.send_header('Content-type', 'application/json')
            self.send_header('Access-Control-Allow-Origin', '*')
            self.end_headers()
            self.wfile.write(json.dumps({"status": "healthy"}).encode('utf-8'))
        else:
            super().do_GET()
    
    def do_POST(self):
        if self.path == '/chat':
            content_length = int(self.headers['Content-Length'])
            post_data = self.rfile.read(content_length)
            data = json.loads(post_data.decode('utf-8'))
            
            message = data.get('message', '')
            session_id = data.get('session_id', 'default')  # Session ID al
            
            # Konusma gecmisini al
            history = conversation_history[session_id]
            
            # Randevu parse et
            appointment_result = parse_randevu(message)
            
            if AI_ENABLED:
                try:
                    randevular_context = get_randevular()
                    
                    # Guncel tarih bilgisi al
                    dt_info = get_current_datetime_info()
                    
                    # Hafta gunlerini formatla
                    hafta_str = ""
                    for gun, tarih in dt_info['bu_hafta'].items():
                        hafta_str += f"  {gun}: {tarih}\n"
                    
                    # System prompt'u tarih bilgileriyle doldur
                    system_prompt = SYSTEM_PROMPT_TEMPLATE.format(
                        bugun=dt_info['bugun'],
                        tarih=dt_info['tarih'],
                        saat=dt_info['saat'],
                        hafta_gunleri=hafta_str,
                        cuma_tarihi=dt_info['bu_hafta'].get('Cuma', '')
                    )
                    
                    # Konusma gecmisini olustur
                    conversation_text = ""
                    for msg in history[-6:]:  # Son 3 sohbet (6 mesaj: user+assistant)
                        conversation_text += f"{msg['role']}: {msg['content']}\n"
                    
                    full_prompt = f"{system_prompt}{randevular_context}\n\nONCEKI KONUSMA:\n{conversation_text}\nKullanici: {message}\n\nAsistan:"
                    
                    ai_response = model.generate_content(
                        full_prompt,
                        generation_config=genai.types.GenerationConfig(
                            max_output_tokens=1000,  # Arttirildi: 500 -> 1000
                            temperature=0.7,
                        )
                    )
                    response_text = ai_response.text if hasattr(ai_response, 'text') else "Cevap uretilemiyor"
                    
                    # Adres sorusu ise yol tarifi linki ekle
                    if is_address_question(message):
                        response_text += "\n\n<button class='direction-btn' onclick='getDirections()'>Yol Tarifi Al</button>"
                    
                    # Gecmise ekle
                    history.append({"role": "Kullanici", "content": message})
                    history.append({"role": "Asistan", "content": response_text})
                    
                    # Gecmis cok uzarsa kisalt (max 20 mesaj)
                    if len(history) > 20:
                        history[:] = history[-20:]
                    
                except Exception as e:
                    error_msg = str(e)
                    print(f"AI Hatasi: {error_msg}")
                    
                    # Kota hatasi kontrolu
                    if "429" in error_msg or "quota" in error_msg.lower() or "exceeded" in error_msg.lower():
                        response_text = """🔴 GUNLUK AI KOTASI DOLDU - BASIT MODDA CALISIYORUM

Merhaba! Luxe Beauty Center'a hos geldiniz.

📋 HIZMETLERIMIZ VE FIYATLAR:
• Lazer Epilasyon: 2000 TL
• Protez Tirnak: 500 TL
• Cilt Bakimi: 1200 TL
• Masaj Terapisi: 800 TL

📍 ADRESIMIZ:
Ortakoy Caddesi No: 45/A, 34340 Besiktas/Istanbul
📞 Telefon: +90 212 123 45 67
💬 WhatsApp: +90 531 123 45 67

🕒 CALISMA SAATLERI:
Pazartesi-Cumartesi: 09:00-19:00
Pazar: Kapali

📅 RANDEVU ICIN:
Asagidaki bilgileri yazin:
1. Adiniz ve soyadiniz
2. Telefon (05XX XXX XX XX)
3. Hangi islem (Lazer/Tirnak/Cilt/Masaj)
4. Tarih (YYYY-MM-DD)
5. Saat (HH:MM)

⚠️ NOT: AI kotasi yarin sifirlanacak. Simdilik randevunuzu manuel kaydediyorum."""
                    else:
                        response_text = f"Teknik sorun: {error_msg}"
            else:
                response_text = "AI devre disi"
            
            response = {
                "status": "success",
                "response": response_text,
                "appointment": appointment_result if appointment_result.get("success") else None,
                "session_id": session_id
            }
            
            self.send_response(200)
            self.send_header('Content-type', 'application/json; charset=utf-8')
            self.send_header('Access-Control-Allow-Origin', '*')
            self.end_headers()
            self.wfile.write(json.dumps(response, ensure_ascii=False).encode('utf-8'))
        else:
            self.send_response(404)
            self.end_headers()
    
    def do_OPTIONS(self):
        self.send_response(200)
        self.send_header('Access-Control-Allow-Origin', '*')
        self.send_header('Access-Control-Allow-Methods', 'GET, POST, OPTIONS')
        self.send_header('Access-Control-Allow-Headers', 'Content-Type')
        self.end_headers()

os.chdir(os.path.dirname(__file__) or '.')

with socketserver.TCPServer(("127.0.0.1", PORT), MyHandler) as httpd:
    print(f"Sunucu baslatildi: http://127.0.0.1:{PORT}")
    print("Durdurmak icin Ctrl+C")
    httpd.serve_forever()
