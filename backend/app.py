# backend/app.py

"""Main Flask application for LearningAI.
Provides routes for signup, login, dashboard, semester view, quiz handling, and recommendations.
All content (subjects, roadmaps, quizzes) is generated dynamically by the Grok AI API.
"""

from flask import Flask, render_template, request, redirect, url_for, session, jsonify, flash
from werkzeug.security import generate_password_hash, check_password_hash
from dotenv import load_dotenv
import sqlite3
import os
import json

# Load env from backend folder
BASE_DIR = os.path.abspath(os.path.dirname(__file__))
load_dotenv(os.path.join(BASE_DIR, ".env"))

# Setup Flask with new template/static paths
# frontend is at ../frontend relative to backend/app.py
FRONTEND_DIR = os.path.join(os.path.dirname(BASE_DIR), "frontend")
TEMPLATE_DIR = os.path.join(FRONTEND_DIR, "templates")
STATIC_DIR = os.path.join(FRONTEND_DIR, "static")

app = Flask(__name__, template_folder=TEMPLATE_DIR, static_folder=STATIC_DIR)
# Load stable secret key from env; fall back to a fixed default if not set
# Using os.urandom(24) on every restart would invalidate all existing sessions
app.secret_key = os.environ.get("SECRET_KEY", "learningai-default-secret-key-change-in-prod")

DB_PATH = os.path.join(BASE_DIR, "learning_ai.db")

# Auto-create DB schema when the sqlite file was removed/emptied.
# Keeps the app functional without bundled datasets; AI will repopulate on demand.
try:
    from db_init import init_db  # local module
    init_db()
except Exception as e:
    print("[Startup] Warning: could not initialize database:", e)


# Branches list (used for UI dropdowns, not data)
BRANCHES = [
    "Computer Science Engineering", "Information Technology", "Artificial Intelligence & Machine Learning",
    "Data Science", "Web Development", "Cyber Security", "Cloud & DevOps",
    "Mechanical Engineering", "Electrical Engineering", "Electronics & Communication Engineering",
    "Civil Engineering", "Chemical Engineering", "Biotechnology",
    "Automobile Engineering", "Aerospace Engineering", "Instrumentation Engineering"
]

def get_db_connection():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

# ---------- Authentication ----------
@app.route('/signup', methods=['GET', 'POST'])
def signup():
    if request.method == 'POST':
        name = request.form['name']
        email = request.form['email']
        password = request.form['password']
        branch = request.form['branch']
        semester = int(request.form['semester'])
        pw_hash = generate_password_hash(password)
        conn = get_db_connection()
        try:
            conn.execute(
                "INSERT INTO users (name, email, password_hash, branch, semester) VALUES (?,?,?,?,?)",
                (name, email, pw_hash, branch, semester)
            )
            conn.commit()
            conn.close()
            return redirect(url_for('login'))
        except sqlite3.IntegrityError:
            conn.close()
            return render_template('signup.html', error='Email already registered')
        except Exception as e:
            conn.close()
            return render_template('signup.html', error=f'An error occurred: {e}')
    return render_template('signup.html')

@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        email = request.form['email']
        password = request.form['password']
        
        if not email or not password:
            return render_template('login.html', error='Please fill all fields')

        conn = get_db_connection()
        user = conn.execute('SELECT * FROM users WHERE email = ?', (email,)).fetchone()
        conn.close()
        
        if user and check_password_hash(user['password_hash'], password):
            session['user_id'] = user['id']
            session['name'] = user['name']
            session['branch'] = user['branch']
            session['semester'] = user['semester']
            return redirect(url_for('dashboard'))
        else:
            return render_template('login.html', error='Invalid credentials')
    return render_template('login.html')

@app.route('/logout')
def logout():
    session.clear()
    return redirect(url_for('login'))

# ---------- Dashboard ----------
@app.route('/')
@app.route('/dashboard')
def dashboard():
    if 'user_id' not in session:
        return redirect(url_for('login'))
    user_id = session['user_id']
    branch = session['branch']
    semester = session['semester']

    # AI-generate subjects if not cached in DB
    from recommender import generate_subjects, generate_roadmap
    subjects_data = generate_subjects(branch, semester)
    
    # AI-generate career roadmap
    domain_roadmap = generate_roadmap(branch)
    
    # Get quiz scores for this user
    conn = get_db_connection()
    scores = conn.execute(
        "SELECT s.name, q.score FROM quizzes q JOIN subjects s ON q.subject_id = s.id WHERE q.user_id = ?",
        (user_id,)
    ).fetchall()
    conn.close()

    # Build a dict of subject -> score (or None)
    score_map = {row['name']: row['score'] for row in scores}
    return render_template('dashboard.html', name=session['name'], branch=branch, semester=semester, subjects=subjects_data, scores=score_map, domain_roadmap=domain_roadmap)

# ---------- Semester view ----------
@app.route('/semester/<int:sem>')
def semester_view(sem):
    if 'user_id' not in session:
        return redirect(url_for('login'))
    
    branch = session['branch']
    
    # AI-generate subjects if not cached
    from recommender import generate_subjects
    subjects_data = generate_subjects(branch, sem)

    # Parse roadmap_json for each subject
    subjects = []
    for s in subjects_data:
        sub = dict(s) if not isinstance(s, dict) else s
        try:
            if isinstance(sub.get('roadmap_json'), str):
                sub['roadmap'] = json.loads(sub['roadmap_json'])
            elif 'roadmap' not in sub:
                sub['roadmap'] = []
        except (TypeError, ValueError):
            sub['roadmap'] = []
        subjects.append(sub)

    return render_template('semester.html', semester=sem, subjects=subjects)

# ---------- Quiz (AI-generated questions) ----------
@app.route('/quiz/<int:subject_id>', methods=['GET', 'POST'])
def quiz(subject_id):
    if 'user_id' not in session:
        return redirect(url_for('login'))
    
    conn = get_db_connection()
    subject = conn.execute('SELECT * FROM subjects WHERE id = ?', (subject_id,)).fetchone()
    conn.close()
    
    if not subject:
        return redirect(url_for('dashboard'))

    if request.method == 'POST':
        # Get the correct answers from session (stored during GET)
        correct_answers = session.get('quiz_answers', {})
        
        score_counter = 0
        total_questions = len(correct_answers)
        
        if total_questions == 0:
            return redirect(url_for('dashboard'))
        
        for q_id, correct_idx in correct_answers.items():
            user_answer = request.form.get(q_id)
            if user_answer is not None and int(user_answer) == int(correct_idx):
                score_counter += 1
        
        # Calculate percentage
        final_score = int((score_counter / total_questions) * 100)
        
        # Store in DB
        conn = get_db_connection()
        conn.execute(
            "INSERT INTO quizzes (user_id, subject_id, score) VALUES (?,?,?)",
            (session['user_id'], subject_id, final_score)
        )
        conn.commit()
        conn.close()
        
        # Clean up session
        session.pop('quiz_answers', None)
        
        # Flash the score result to the user
        if final_score >= 70:
            flash(f'✅ Quiz Complete! You scored {final_score}/100 on {subject["name"]}. Great job!', 'success')
        elif final_score >= 40:
            flash(f'📈 Quiz Complete! You scored {final_score}/100 on {subject["name"]}. Keep practising!', 'warning')
        else:
            flash(f'⚠️ Quiz Complete! You scored {final_score}/100 on {subject["name"]}. Review the material and try again.', 'danger')
        
        return redirect(url_for('dashboard'))
    
    # GET — Generate quiz questions via AI
    from recommender import generate_quiz
    questions = generate_quiz(subject['name'])
    
    # Store correct answers in session for POST evaluation
    quiz_answers = {}
    for i, q in enumerate(questions):
        quiz_answers[f"q{i}"] = q.get("correct", 0)
    session['quiz_answers'] = quiz_answers
    
    return render_template('quiz.html', subject=subject, questions=questions)

# ---------- Recommendations ----------
@app.route('/recommendations')
def recommendations():
    if 'user_id' not in session:
        return redirect(url_for('login'))
    
    from recommender import get_recommendations
    recs = get_recommendations(session['user_id'])
    return render_template('recommendations.html', recommendations=recs)

# ---------- Update Profile ----------
@app.route('/update_profile', methods=['POST'])
def update_profile():
    if 'user_id' not in session:
        return redirect(url_for('login'))
    
    new_branch = request.form['branch']
    new_sem = int(request.form['semester'])
    
    conn = get_db_connection()
    conn.execute(
        "UPDATE users SET branch = ?, semester = ? WHERE id = ?",
        (new_branch, new_sem, session['user_id'])
    )
    conn.commit()
    conn.close()
    
    # Update session
    session['branch'] = new_branch
    session['semester'] = new_sem
    
    return redirect(url_for('dashboard'))

# ---------- View Resource (redirect to library with subject pre-selected) ----------
@app.route('/view_resource')
def view_resource():
    """Redirect to library page for a given subject.
    The recommendations page links here. Previously this route was missing, causing a BuildError crash.
    """
    if 'user_id' not in session:
        return redirect(url_for('login'))
    subject = request.args.get('subject', '')
    branch = session.get('branch', '')
    semester = session.get('semester', 1)
    # Find the subject_id from the DB if possible
    conn = get_db_connection()
    row = conn.execute(
        "SELECT id FROM subjects WHERE name = ? AND branch = ? AND semester = ?",
        (subject, branch, semester)
    ).fetchone()
    conn.close()
    if row:
        return redirect(url_for('library', branch=branch, semester=semester, subject_id=row['id']))
    return redirect(url_for('library', branch=branch, semester=semester))

# ---------- Global Library (Grok Powered) ----------
@app.route('/library', methods=['GET', 'POST'])
def library():
    if 'user_id' not in session:
        return redirect(url_for('login'))
    
    selected_branch = request.form.get('branch') or request.args.get('branch') or session['branch']
    try:
        selected_sem = int(request.form.get('semester') or request.args.get('semester') or session['semester'])
    except Exception:
        selected_sem = 1
    selected_sem = max(1, min(8, selected_sem))
        
    # Check if a specific subject is requested for AI resources
    selected_subject_id = request.args.get('subject_id')
    
    # AI-generate subjects for the selected branch/semester
    from recommender import generate_subjects
    subjects = generate_subjects(selected_branch, selected_sem)
    
    ai_resources = None
    target_subject = None

    if selected_subject_id:
        # Find the subject name
        for sub in subjects:
            if str(sub.get('id', '')) == str(selected_subject_id):
                target_subject = sub
                break
        
        if target_subject:
            from recommender import get_ai_resources
            ai_resources = get_ai_resources(target_subject['name'], selected_branch, selected_sem)
    
    return render_template('library.html', 
                           subjects=subjects,
                           ai_resources=ai_resources,
                           target_subject=target_subject,
                           current_branch=selected_branch, 
                           current_sem=selected_sem,
                           branches=BRANCHES)

# ---------- Chatbot ----------
@app.route('/chat', methods=['POST'])
def chat():
    if 'user_id' not in session:
        return jsonify({'reply': 'Please log in to use the chatbot.'}), 401

    data = request.get_json(force=True)
    user_message = (data.get('message') or '').strip()
    history = data.get('history', [])  # list of {role, content}

    if not user_message:
        return jsonify({'reply': 'Please type a message.'}), 400

    from recommender import chat_with_ai
    reply = chat_with_ai(
        user_id=session['user_id'],
        user_message=user_message,
        history=history
    )
    return jsonify({'reply': reply})


if __name__ == '__main__':
    # Ensure DB exists
    if not os.path.exists(DB_PATH):
        try:
            from db_init import init_db
            init_db()
        except Exception as e:
            print(f"DB Init Error: {e}")

    # Bind to 0.0.0.0 and use PORT environment variable if available
    port = int(os.environ.get("PORT", 5000))
    app.run(host='0.0.0.0', port=port, debug=False, use_reloader=False)
