from flask import Flask, jsonify
from flask_cors import CORS

app = Flask(__name__)
CORS(app)

@app.route('/')
def index():
    return "<h1>Test Sunucu Çalışıyor!</h1>"

@app.route('/test', methods=['GET', 'POST'])
def test():
    return jsonify({"status": "success", "message": "Test başarılı!"})

if __name__ == '__main__':
    print("Test sunucusu başlatılıyor...")
    app.run(host='0.0.0.0', port=5000, debug=False)
