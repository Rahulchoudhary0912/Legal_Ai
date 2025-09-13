from flask import Flask, render_template, request, jsonify, session, redirect, url_for, flash
import pytesseract
from PIL import Image
import re
import mysql.connector
from datetime import datetime
from werkzeug.security import generate_password_hash, check_password_hash
from langchain_ollama import OllamaLLM
import io

app = Flask(__name__)
app.secret_key = 'your_secret_key'  # <-- change for production

# -------------------------
# DB config
# -------------------------
db_config = {
    'host': 'localhost',
    'user': 'root',
    'password': '',   # set your MySQL password
    'database': 'legal_ai_db',
    'port': 3306,  # default MySQL port
    'autocommit': False
}

def get_db_connection():
    return mysql.connector.connect(**db_config)

# -------------------------
# Ensure tables exist
# -------------------------
def create_tables_if_not_exist():
    conn = None
    cursor = None
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute("""
        CREATE TABLE IF NOT EXISTS users (
            id INT AUTO_INCREMENT PRIMARY KEY,
            username VARCHAR(150) NOT NULL UNIQUE,
            password_hash VARCHAR(255) NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        ) ENGINE=InnoDB;
        """)
        cursor.execute("""
        CREATE TABLE IF NOT EXISTS chat_interactions (
            id INT AUTO_INCREMENT PRIMARY KEY,
            user_id INT,
            question TEXT NOT NULL,
            response TEXT NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE SET NULL
        ) ENGINE=InnoDB;
        """)
        cursor.execute("""
        CREATE TABLE IF NOT EXISTS legal_ai_interactions (
            id INT AUTO_INCREMENT PRIMARY KEY,
            user_id INT,
            question TEXT NOT NULL,
            response TEXT NOT NULL,
            is_legal_question BOOLEAN NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE SET NULL
        ) ENGINE=InnoDB;
        """)
        conn.commit()
    except Exception as e:
        print("Error creating tables:", e)
        if conn:
            conn.rollback()
    finally:
        if cursor:
            cursor.close()
        if conn:
            conn.close()

# ensure tables at startup
create_tables_if_not_exist()

# -------------------------
# Helpers: store & fetch
# -------------------------
def store_chat_interaction(question, response, user_id=None):
    conn = None
    cursor = None
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute("""
            INSERT INTO chat_interactions (user_id, question, response)
            VALUES (%s, %s, %s)
        """, (user_id, question, response))
        conn.commit()
    except Exception as e:
        print("Error storing chat interaction:", e)
        if conn:
            conn.rollback()
    finally:
        if cursor:
            cursor.close()
        if conn:
            conn.close()

def store_legal_ai_interaction(question, response, is_legal_question, user_id=None):
    conn = None
    cursor = None
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute("""
            INSERT INTO legal_ai_interactions (user_id, question, response, is_legal_question)
            VALUES (%s, %s, %s, %s)
        """, (user_id, question, response, bool(is_legal_question)))
        conn.commit()
    except Exception as e:
        print("Error storing legal AI interaction:", e)
        if conn:
            conn.rollback()
    finally:
        if cursor:
            cursor.close()
        if conn:
            conn.close()

def get_chat_history(user_id, limit=50):
    if not user_id:
        return []
    conn = None
    cursor = None
    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)
        cursor.execute("""
            SELECT question, response, created_at
            FROM chat_interactions
            WHERE user_id = %s
            ORDER BY created_at DESC
            LIMIT %s
        """, (user_id, limit))
        rows = cursor.fetchall()
        return rows[::-1]  # return ascending by time (old -> new)
    except Exception as e:
        print("Error fetching chat history:", e)
        return []
    finally:
        if cursor:
            cursor.close()
        if conn:
            conn.close()

def get_legal_ai_history(user_id, limit=50):
    if not user_id:
        return []
    conn = None
    cursor = None
    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)
        cursor.execute("""
            SELECT question, response, is_legal_question, created_at
            FROM legal_ai_interactions
            WHERE user_id = %s
            ORDER BY created_at DESC
            LIMIT %s
        """, (user_id, limit))
        rows = cursor.fetchall()
        return rows[::-1]
    except Exception as e:
        print("Error fetching legal ai history:", e)
        return []
    finally:
        if cursor:
            cursor.close()
        if conn:
            conn.close()

# -------------------------
# OCR & model
# -------------------------
pytesseract.pytesseract.tesseract_cmd = r'C:\Program Files\Tesseract-OCR\tesseract.exe'  # adjust path if needed
model = OllamaLLM(model="llama3")  # keep your existing model usage

# -------------------------
# Legal keywords and check
# -------------------------
# -------------------------
LEGAL_KEYWORDS = [
    # ... (same list you already have) ...
    'law', 'legal', 'court', 'judge', 'lawyer', 'attorney', 'case', 'trial', 'evidence',
    'witness', 'plaintiff', 'defendant', 'prosecution', 'defense', 'verdict', 'sentence',
    'jurisdiction', 'statute', 'regulation', 'constitution', 'contract', 'agreement',
    'litigation', 'appeal', 'petition', 'motion', 'hearing', 'testimony', 'deposition',
    'subpoena', 'warrant', 'bail', 'parole', 'probation', 'criminal', 'civil', 'family',
    'property', 'intellectual', 'copyright', 'patent', 'trademark', 'tax', 'immigration',
    'employment', 'labor', 'corporate', 'business', 'bankruptcy', 'estate', 'trust',
    'will', 'inheritance', 'divorce', 'custody', 'adoption', 'marriage', 'domestic',
    'violence', 'abuse', 'harassment', 'discrimination', 'rights', 'freedom', 'justice',
    'equity', 'fairness', 'due process', 'habeas corpus', 'precedent', 'jurisprudence',
    'legislation', 'bill', 'act', 'code', 'ordinance', 'regulation', 'policy', 'procedure',
    'rule', 'standard', 'guideline', 'directive', 'order', 'decree', 'judgment', 'ruling',
    'opinion', 'brief', 'argument', 'pleading', 'complaint', 'indictment', 'charge',
    'offense', 'crime', 'felony', 'misdemeanor', 'infraction', 'violation', 'penalty',
    'punishment', 'fine', 'imprisonment', 'probation', 'parole', 'restitution',
    'compensation', 'damages', 'injunction', 'remedy', 'relief', 'settlement',
    'mediation', 'arbitration', 'negotiation', 'resolution', 'dispute', 'conflict',
    'controversy', 'matter', 'issue', 'question', 'concern', 'problem', 'situation',
    'circumstance', 'condition', 'state', 'status', 'position', 'standing', 'capacity',
    'authority', 'power', 'right', 'privilege', 'immunity', 'exemption', 'exception',
    'exclusion', 'limitation', 'restriction', 'condition', 'requirement', 'obligation',
    'duty', 'responsibility', 'liability', 'accountability', 'culpability', 'guilt',
    'innocence', 'conviction', 'acquittal', 'dismissal', 'withdrawal', 'abandonment',
    'termination', 'conclusion', 'finality', 'res judicata', 'stare decisis'
]

def is_legal_question(question):
    if not question:
        return False
    question_lower = question.lower()
    for keyword in LEGAL_KEYWORDS:
        if keyword in question_lower:
            return True
    legal_patterns = [
        r'what is the law',
        r'legal advice',
        r'court case',
        r'legal rights',
        r'legal obligation',
        r'legal requirement',
        r'legal procedure',
        r'legal process',
        r'legal action',
        r'legal matter',
        r'legal issue'
    ]
    for pattern in legal_patterns:
        if re.search(pattern, question_lower):
            return True
    return False

def extract_text_from_file(file):
    filename = file.filename.lower()
    if filename.endswith(('.png', '.jpg', '.jpeg', '.gif', '.bmp')):
        try:
            image = Image.open(file)
            return pytesseract.image_to_string(image)
        except Exception as e:
            print(f"Error reading image: {e}")
            return ""
    else:
        print(f"Unsupported file type: {filename}")
        return ""


# -------------------------
# Auth helper
# -------------------------
def login_required(fn):
    def wrapper(*args, **kwargs):
        if 'user_id' not in session:
            return redirect(url_for('login'))
        return fn(*args, **kwargs)
    wrapper.__name__ = fn.__name__
    return wrapper

# -------------------------
# Auth routes
# -------------------------
@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        username = request.form.get('username', '').strip()
        password = request.form.get('password', '')
        if not username or not password:
            flash("Please provide username and password", "error")
            return redirect(url_for('register'))
        conn = None
        cursor = None
        try:
            conn = get_db_connection()
            cursor = conn.cursor()
            cursor.execute("SELECT id FROM users WHERE username = %s", (username,))
            if cursor.fetchone():
                flash("Username already exists", "error")
                return redirect(url_for('register'))
            pwd_hash = generate_password_hash(password)
            cursor.execute("INSERT INTO users (username, password_hash) VALUES (%s, %s)", (username, pwd_hash))
            conn.commit()
            flash("Registration successful. Please login.", "success")
            return redirect(url_for('login'))
        except Exception as e:
            print("Registration error:", e)
            if conn:
                conn.rollback()
            flash("Registration failed", "error")
            return redirect(url_for('register'))
        finally:
            if cursor:
                cursor.close()
            if conn:
                conn.close()
    return render_template('register.html')

@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        username = request.form.get('username', '').strip()
        password = request.form.get('password', '')
        conn = None
        cursor = None
        try:
            conn = get_db_connection()
            cursor = conn.cursor(dictionary=True)
            cursor.execute("SELECT id, username, password_hash FROM users WHERE username = %s", (username,))
            user = cursor.fetchone()
            if not user or not check_password_hash(user['password_hash'], password):
                flash("Invalid credentials", "error")
                return redirect(url_for('login'))
            session['user_id'] = user['id']
            session['username'] = user['username']
            flash("Logged in successfully", "success")
            return redirect(url_for('chatbot'))
        except Exception as e:
            print("Login error:", e)
            flash("Login failed", "error")
            return redirect(url_for('login'))
        finally:
            if cursor:
                cursor.close()
            if conn:
                conn.close()
    return render_template('login.html')

@app.route('/logout')
def logout():
    session.clear()
    flash("Logged out", "info")
    return redirect(url_for('home'))

# -------------------------
# Pages & APIs
# -------------------------
@app.route('/')
def home():
    return render_template('home.html')

@app.route('/chatbot', methods=['GET', 'POST'])
@login_required
def chatbot():
    user_id = session.get('user_id')  # get logged-in user ID

    if request.method == 'POST':
        data = request.json
        question = data.get('question')
        
        if not question:
            return jsonify({'response': 'Please provide a question.'})

        result = model.invoke(question)

        # ✅ Store with user_id
        store_chat_interaction(question, result, user_id=user_id)
        
        return jsonify({'response': result})

    # ✅ Fetch history for this user
    history = get_chat_history(user_id=user_id)
    return render_template('chatbot.html', history=history)


@app.route('/legal_ai', methods=['GET', 'POST'])
@login_required
def legal_ai():
    user_id = session.get('user_id')
    if request.method == 'POST':
        data = request.get_json() or {}
        question = data.get('question', '').strip()
        if not question:
            return jsonify({'response': 'Please provide a question.'})
        is_legal = is_legal_question(question)
        if not is_legal:
            response = ("I apologize, but I can only assist with legal-related questions. "
                        "Please ask about laws, legal procedures, court cases, or other legal matters.")
        else:
            response = model.invoke(f"Question: {question}")
        store_legal_ai_interaction(question, response, is_legal_question=is_legal, user_id=user_id)
        return jsonify({'response': response})
    # GET -> fetch history for this user
    history = get_legal_ai_history(user_id)
    return render_template('legal_ai.html', history=history)

@app.route('/upload_images', methods=['POST'])
@login_required
def upload_images():
    if 'images' not in request.files:
        return jsonify({'error': 'No file part'}), 400
    files = request.files.getlist('images')
    extracted_text = ""
    for file in files:
        if file and file.filename:
            extracted_text += extract_text_from_file(file) + "\n\n"
    if not extracted_text.strip():
        return jsonify({'error': 'No text could be extracted from the uploaded files.'}), 400
    session['context'] = extracted_text.strip()
    return jsonify({'context': session['context']})

@app.route('/ask_question', methods=['POST'])
@login_required
def ask_question():
    user_id = session.get('user_id')
    data = request.get_json() or {}
    question = data.get('question', '').strip()
    context = session.get('context', '')
    if not context:
        return jsonify({'response': 'Please upload an image first to extract content.'})
    is_legal = is_legal_question(question)
    if not is_legal:
        response = ("I apologize, but I can only assist with legal-related questions.")
    else:
        response = model.invoke(f"Context: {context}\nQuestion: {question}")
    store_legal_ai_interaction(question, response, is_legal_question=is_legal, user_id=user_id)
    return jsonify({'response': response})

# -------------------------
# Run
# -------------------------
if __name__ == '__main__':
    # ensure tables exist again just before running
    #cretae_tables_if_not_exist() just add database in xmap localhost naming legal_ai_db
    create_tables_if_not_exist()
    print("Starting Flask app on http://127.0.0.1:5001")
    app.run(port=5001, debug=True)  # use port 5001 to avoid conflicts
