"""
Basit Flask Sunucu - Güzellik Merkezi AI Bot
"""
import os
import sys
from flask import Flask, request, jsonify
from flask_cors import CORS

app = Flask(__name__)
CORS(app)

@app.route('/')
def index():
    html_path = os.path.join(os.path.dirname(__file__), 'index.html')
    with open(html_path, 'r', encoding='utf-8') as f:
        return f.read()

@app.route('/chat', methods=['POST'])
def chat():
    try:
        data = request.json
        message = data.get('message', '')
        
        # Basit cevap
        response_text = f"Mesajınız alındı: {message}\n\nHizmetlerimiz:\n- Lazer: 2000 TL\n- Tırnak: 500 TL\n- Cilt Bakımı: 1200 TL"
        
        return jsonify({
            "status": "success",
            "response": response_text
        })
    except Exception as e:
        return jsonify({"status": "error", "message": str(e)}), 500

@app.route('/health')
def health():
    return jsonify({"status": "healthy"})

if __name__ == '__main__':
    PORT = 8080
    print(f"\n{'='*50}")
    print(f"Sunucu baslatiliyor...")
    print(f"Adres: http://localhost:{PORT}")
    print(f"{'='*50}\n")
    
    app.run(
        host='127.0.0.1',
        port=PORT,
        debug=False,
        use_reloader=False
    )
