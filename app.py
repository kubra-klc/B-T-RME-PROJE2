import os
from flask import Flask, request, jsonify, render_template_string
from flask_cors import CORS
from dotenv import load_dotenv
import logging
import google.generativeai as genai
import sqlite3
from datetime import datetime

# Logging ayarla
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Ayarları yükle
load_dotenv()
api_key = os.getenv("GEMINI_API_KEY")

if not api_key:
    logger.error("GEMINI_API_KEY bulunamadı! .env dosyasını kontrol edin.")
    raise ValueError("GEMINI_API_KEY environment variable is required")

# Gemini'yi yapılandır
genai.configure(api_key=api_key)
model = genai.GenerativeModel('gemini-pro')

# Veritabanı dosyası yolu
DB_PATH = os.path.join(os.path.dirname(__file__), '..', 'isletme.db')

# Flask uygulamasını oluştur
app = Flask(__name__)
CORS(app)  # CORS desteği ekle

def randevu_kaydet(musteri_ad: str, telefon: str, islem: str, tarih: str, saat: str) -> dict:
    """Randevuyu veritabanına kaydet"""
    try:
        conn = sqlite3.connect(DB_PATH)
        cursor = conn.cursor()
        
        cursor.execute('''
            INSERT INTO randevular (musteri_ad, telefon, islem, tarih, saat, durum)
            VALUES (?, ?, ?, ?, ?, 'Beklemede')
        ''', (musteri_ad, telefon, islem, tarih, saat))
        
        conn.commit()
        randevu_id = cursor.lastrowid
        conn.close()
        
        logger.info(f"Randevu kaydedildi: ID={randevu_id}, Müşteri={musteri_ad}")
        return {
            "success": True,
            "message": f"Randevu başarıyla kaydedildi! Randevu ID: {randevu_id}",
            "randevu_id": randevu_id
        }
    except Exception as e:
        logger.error(f"Veritabanı hatası: {str(e)}")
        return {
            "success": False,
            "message": f"Randevu kaydedilirken hata oluştu: {str(e)}"
        }

def extract_and_save_appointment(ai_response: str, user_message: str) -> dict:
    """AI cevaplarından randevu bilgisini parse ederek veritabanına kaydet (Basit haliyle)"""
    import re
    
    try:
        # Telefonları bul: 05XXXXXXXXX
        phone_pattern = r'0\d{10}'
        phones = re.findall(phone_pattern, user_message)
        
        # Tarihleri bul: YYYY-MM-DD
        date_pattern = r'\d{4}-\d{2}-\d{2}'
        dates = re.findall(date_pattern, user_message)
        
        # Saatleri bul: HH:MM
        time_pattern = r'\d{1,2}:\d{2}'
        times = re.findall(time_pattern, user_message)
        
        # İsmi bul (örn: "Adım Ayşe" veya "Ben Ahmet")
        name_pattern = r'(?:Adım|Ben|İsim|adım)\s+([A-ZÇĞİÖŞÜa-zçğıöşü]+(?:\s+[A-ZÇĞİÖŞÜa-zçğıöşü]+)*)'
        names = re.findall(name_pattern, user_message)
        
        # İşlemi bul
        operations = ["Lazer", "Tırnak", "Cilt Bakımı", "lazer", "tırnak", "cilt bakımı", "protez tırnak", "epilasyon"]
        islem = ""
        for op in operations:
            if op.lower() in user_message.lower():
                islem = op
                break
        
        # Eğer zorunlu bilgiler bulunduysa kaydet
        if phones and dates and times and (names or islem):
            musteri_ad = names[0] if names else "Müşteri"
            islem = islem if islem else "Güzellik İşlemi"
            
            result = randevu_kaydet(
                musteri_ad=musteri_ad,
                telefon=phones[0],
                islem=islem,
                tarih=dates[0],
                saat=times[0]
            )
            return result
        else:
            return {
                "success": False,
                "message": f"Eksik bilgiler - Bulundu: Ad:{names}, Telefon:{phones}, Tarih:{dates}, Saat:{times}"
            }
    
    except Exception as e:
        logger.error(f"Parse hatası: {str(e)}")
        return {
            "success": False,
            "message": f"Hata: {str(e)}"
        }

def get_appointments_info() -> str:
    """Bugünkü ve yakın randevuları getir (AI'ya context olarak)"""
    try:
        conn = sqlite3.connect(DB_PATH)
        cursor = conn.cursor()
        
        cursor.execute('''
            SELECT musteri_ad, telefon, islem, tarih, saat, durum 
            FROM randevular 
            ORDER BY tarih DESC, saat DESC 
            LIMIT 5
        ''')
        
        randevular = cursor.fetchall()
        conn.close()
        
        if randevular:
            info = "\n\nSON RANDEVULAR:\n"
            for r in randevular:
                info += f"- {r[0]} ({r[1]}): {r[2]} | {r[3]} {r[4]} | Durum: {r[5]}\n"
            return info
        return ""
    except Exception as e:
        logger.error(f"Randevu bilgisi alınamadı: {e}")
        return ""

app = Flask(__name__)
CORS(app)  # CORS desteği ekle

# AI'ya vereceğin talimat (Sistemin beyni)
SYSTEM_PROMPT = """
Sen bir Güzellik Merkezi asistanısın. Müşterilere yardımcı ol ve aşağıdaki bilgileri ver:

HİZMETLER VE FİYATLAR:
- Lazer Epilasyon: 2000 TL
- Protez Tırnak: 500 TL
- Cilt Bakımı: 1200 TL

RANDEVU ALMA:
Müşteri randevu isterse, şu bilgileri sor:
1. Adı ve soyadı
2. Telefon numarası  
3. Hangi işlem için randevu istediği
4. Hangi tarih (YYYY-AA-GG formatında)
5. Hangi saat (SS:DD formatında)

Tüm bilgileri aldıktan sonra randevunun kaydedildiğini söyle.
Nazik ve yardımsever ol.
"""

# Function Calling tanımları (Gemini'ye hangi fonksiyonları çağırabileceğini söyle)
tools = [
    {
        "name": "randevu_kaydet",
        "description": "Müşteri randevusunu veritabanına kaydeder. Randevu bilgisini aldıktan sonra mutlaka bu fonksiyonu çağır!",
        "input_schema": {
            "type": "object",
            "properties": {
                "musteri_ad": {
                    "type": "string",
                    "description": "Müşterinin tam adı"
                },
                "telefon": {
                    "type": "string",
                    "description": "Müşterinin telefon numarası"
                },
                "islem": {
                    "type": "string",
                    "description": "Yapılacak işlem (örn: Lazer, Tırnak, Cilt Bakımı)"
                },
                "tarih": {
                    "type": "string",
                    "description": "Randevu tarihi (YYYY-MM-DD formatında)"
                },
                "saat": {
                    "type": "string",
                    "description": "Randevu saati (HH:MM formatında)"
                }
            },
            "required": ["musteri_ad", "telefon", "islem", "tarih", "saat"]
        }
    }
]

# HTML içeriğini oku
def get_html_content():
    html_path = os.path.join(os.path.dirname(__file__), 'index.html')
    if os.path.exists(html_path):
        with open(html_path, 'r', encoding='utf-8') as f:
            return f.read()
    return "<h1>HTML dosyası bulunamadı!</h1>"

@app.route('/')
def index():
    """Ana sayfa - HTML arayüzünü sun"""
    return get_html_content()

@app.route('/chat', methods=['POST'])
def chat():
    try:
        # Dışarıdan (örneğin WhatsApp'tan) gelen veriyi al
        user_data = request.json
        
        if not user_data:
            return jsonify({"status": "error", "message": "JSON verisi gerekli"}), 400
        
        user_message = user_data.get("message")
        
        if not user_message or user_message.strip() == "":
            return jsonify({"status": "error", "message": "Mesaj boş olamaz"}), 400
        
        logger.info(f"Gelen mesaj: {user_message}")

        # Randevu bilgilerini al ve prompt'a ekle
        appointments_context = get_appointments_info()
        
        # Gemini'ye basit prompt ile sor
        full_prompt = f"{SYSTEM_PROMPT}{appointments_context}\n\nKullanıcı: {user_message}\n\nAsistan:"
        
        response = model.generate_content(
            full_prompt,
            generation_config=genai.types.GenerationConfig(
                max_output_tokens=500,
                temperature=0.7,
            )
        )
        
        # AI'nın yanıtını al
        ai_response = response.text if hasattr(response, 'text') else ""
        logger.info(f"AI cevabı: {ai_response}")
        
        # Otomatik parse yöntemi ile randevu bilgilerini kontrol et ve kaydet
        parse_result = extract_and_save_appointment(ai_response, user_message)
        
        return jsonify({
            "status": "success",
            "response": ai_response,
            "appointment": parse_result if parse_result.get("success") else None
        })
    
    except Exception as e:
        logger.error(f"Hata oluştu: {str(e)}")
        return jsonify({"status": "error", "message": f"Bir hata oluştu: {str(e)}"}), 500

@app.route('/health', methods=['GET'])
def health():
    """Servisin çalışıp çalışmadığını kontrol et"""
    return jsonify({"status": "healthy", "service": "Güzellik Merkezi AI Bot"})

if __name__ == '__main__':
    logger.info("Flask uygulaması başlatılıyor...")
    app.run(host='127.0.0.1', port=5001, debug=True, use_reloader=False)