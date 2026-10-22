# backend/app.py

"""
Main Flask application for LearningAI.
Provides routes for signup, login, dashboard, semester view, quiz handling,
notes management, video lectures, and recommendations.
All content (subjects, roadmaps, quizzes) is generated dynamically by the Grok AI API,
with comprehensive local fallbacks when the API is unavailable.
Supports MongoDB Atlas (via pymongo) and SQLite persistence.
"""

from flask import Flask, render_template, request, redirect, url_for, session, jsonify, flash
from werkzeug.security import generate_password_hash, check_password_hash
from dotenv import load_dotenv
import os
import json
import time

# Optional CORS support for cross-origin deployments (e.g. Vercel frontend + Render backend)
try:
    from flask_cors import CORS
    CORS_AVAILABLE = True
except ImportError:
    CORS_AVAILABLE = False

# ---------------------------------------------------------------------------
# Bootstrap — load env BEFORE any other module reads it
# ---------------------------------------------------------------------------
BASE_DIR = os.path.abspath(os.path.dirname(__file__))
load_dotenv(os.path.join(BASE_DIR, ".env"))

# ---------------------------------------------------------------------------
# Startup validation
# ---------------------------------------------------------------------------
SECRET_KEY = os.environ.get("SECRET_KEY", "")
if not SECRET_KEY or SECRET_KEY in (
    "learningai-change-this-to-a-long-random-secret",
    "change-this-to-a-long-random-secret-key",
):
    import secrets
    SECRET_KEY = secrets.token_hex(32)
    print(
        "[Startup] [WARN] SECRET_KEY is not set or is using the default placeholder. "
        "Generated random session key. Set SECRET_KEY in your .env for persistence across restarts."
    )

if not (os.environ.get("GROQ_API_KEY") or os.environ.get("XAI_API_KEY")):
    print(
        "[Startup] [INFO] Neither GROQ_API_KEY nor XAI_API_KEY is set. "
        "The AI features will use the verified syllabus knowledge engine."
    )

# ---------------------------------------------------------------------------
# Flask setup
# ---------------------------------------------------------------------------
FRONTEND_DIR = os.path.join(os.path.dirname(BASE_DIR), "frontend")
TEMPLATE_DIR = os.path.join(FRONTEND_DIR, "templates")
STATIC_DIR = os.path.join(FRONTEND_DIR, "static")

app = Flask(__name__, template_folder=TEMPLATE_DIR, static_folder=STATIC_DIR)
app.secret_key = SECRET_KEY

# Configure Flask to serialize MongoDB ObjectIds and datetimes natively
try:
    from bson.objectid import ObjectId
    from datetime import datetime, date
    from flask.json.provider import DefaultJSONProvider

    class MongoJSONProvider(DefaultJSONProvider):
        def default(self, obj):
            if isinstance(obj, ObjectId):
                return str(obj)
            if isinstance(obj, (datetime, date)):
                return obj.isoformat()
            return super().default(obj)

    app.json = MongoJSONProvider(app)
except Exception:
    pass

# Secure session cookies
app.config["SESSION_COOKIE_HTTPONLY"] = True
app.config["SESSION_COOKIE_SAMESITE"] = "Lax"
app.config["MAX_CONTENT_LENGTH"] = 16 * 1024 * 1024  # 16 MB max request payload

if CORS_AVAILABLE:
    CORS(app, supports_credentials=True)

# ---------------------------------------------------------------------------
# Database initialization (Pure MongoDB Atlas)
# ---------------------------------------------------------------------------
import db_manager
import video_catalog

try:
    active_db = db_manager.init_db()
    print(f"[Startup] [OK] Active database engine: {active_db}")
except Exception as e:
    print(f"[Startup] [ERROR] Database init error: {e}")


# ---------------------------------------------------------------------------
# Branches list (used for UI dropdowns)
# ---------------------------------------------------------------------------
BRANCHES = [
    "Computer Science Engineering", "Information Technology",
    "Artificial Intelligence & Machine Learning",
    "Data Science", "Web Development", "Cyber Security", "Cloud & DevOps",
    "Mechanical Engineering", "Electrical Engineering",
    "Electronics & Communication Engineering",
    "Civil Engineering", "Chemical Engineering", "Biotechnology",
    "Automobile Engineering", "Aerospace Engineering", "Instrumentation Engineering"
]

# ---------------------------------------------------------------------------
# In-memory rate limiter for /chat endpoint (20 requests/minute per user)
# ---------------------------------------------------------------------------
_chat_rate: dict = {}
CHAT_RATE_LIMIT = 20
CHAT_RATE_WINDOW = 60


def _check_chat_rate(user_id) -> bool:
    now = time.time()
    window_start = now - CHAT_RATE_WINDOW
    timestamps = _chat_rate.get(str(user_id), [])
    timestamps = [t for t in timestamps if t > window_start]
    if len(timestamps) >= CHAT_RATE_LIMIT:
        _chat_rate[str(user_id)] = timestamps
        return False
    timestamps.append(now)
    _chat_rate[str(user_id)] = timestamps
    return True


# ---------------------------------------------------------------------------
# Authentication routes
# ---------------------------------------------------------------------------
@app.route('/signup', methods=['GET', 'POST'])
def signup():
    if request.method == 'POST':
        name = (request.form.get('name') or '').strip()
        email = (request.form.get('email') or '').strip().lower()
        password = request.form.get('password') or ''
        branch = request.form.get('branch') or ''
        try:
            semester = int(request.form.get('semester', 1))
        except (TypeError, ValueError):
            semester = 1

        if not name or not email or not password or not branch:
            return render_template('signup.html', error='Please fill in all fields.')

        if len(password) < 6:
            return render_template('signup.html', error='Password must be at least 6 characters.')

        # Check existing user
        existing = db_manager.get_user_by_email(email)
        if existing:
            return render_template('signup.html', error='Email already registered.')

        pw_hash = generate_password_hash(password)
        uid = db_manager.create_user(name, email, pw_hash, branch, semester)
        if uid:
            flash('Account created successfully! Please log in.', 'success')
            return redirect(url_for('login'))
        else:
            return render_template('signup.html', error='An error occurred during signup. Please try again.')

    return render_template('signup.html')


@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        email = (request.form.get('email') or '').strip().lower()
        password = request.form.get('password') or ''

        if not email or not password:
            return render_template('login.html', error='Please fill in all fields.')

        user = db_manager.get_user_by_email(email)

        if user and check_password_hash(user['password_hash'], password):
            session['user_id'] = user['id']
            session['name'] = user['name']
            session['branch'] = user['branch']
            session['semester'] = user['semester']
            return redirect(url_for('dashboard'))
        return render_template('login.html', error='Invalid email or password.')

    return render_template('login.html')


@app.route('/logout')
def logout():
    session.clear()
    return redirect(url_for('login'))


# ---------------------------------------------------------------------------
# Dashboard
# ---------------------------------------------------------------------------
@app.route('/')
@app.route('/dashboard')
def dashboard():
    if 'user_id' not in session:
        return redirect(url_for('login'))
    user_id = session['user_id']
    branch = session['branch']
    semester = session['semester']

    from recommender import generate_subjects, generate_roadmap
    subjects_data = generate_subjects(branch, semester)
    domain_roadmap = generate_roadmap(branch)

    # Fetch user quiz results
    quiz_results = db_manager.get_user_quiz_results(user_id)
    score_map = {row['subject_name']: row['score'] for row in quiz_results}

    return render_template(
        'dashboard.html',
        name=session['name'], branch=branch, semester=semester,
        subjects=subjects_data, scores=score_map, domain_roadmap=domain_roadmap
    )


# ---------------------------------------------------------------------------
# Semester view
# ---------------------------------------------------------------------------
@app.route('/semester/<int:sem>')
def semester_view(sem):
    if 'user_id' not in session:
        return redirect(url_for('login'))

    branch = session['branch']
    from recommender import generate_subjects
    subjects_data = generate_subjects(branch, sem)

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


# ---------------------------------------------------------------------------
# Notes Feature (Phase 3 CRUD, Search, Filter, Grounding)
# ---------------------------------------------------------------------------
@app.route('/notes', methods=['GET'])
def notes():
    if 'user_id' not in session:
        return redirect(url_for('login'))

    user_id = session['user_id']
    search_q = request.args.get('q', '').strip()
    subject_filter = request.args.get('subject', '').strip()

    from recommender import generate_subjects
    subjects = generate_subjects(session['branch'], session['semester'])

    user_notes = db_manager.get_notes_for_user(
        user_id,
        search=search_q if search_q else None,
        subject=subject_filter if subject_filter else None
    )

    return render_template(
        'notes.html',
        notes=user_notes,
        subjects=subjects,
        search_query=search_q,
        current_subject_filter=subject_filter
    )


@app.route('/notes/create', methods=['POST'])
def create_note_route():
    if 'user_id' not in session:
        return redirect(url_for('login'))

    user_id = session['user_id']
    title = (request.form.get('title') or '').strip()
    subject = (request.form.get('subject') or '').strip()
    content = (request.form.get('content') or '').strip()
    tags = (request.form.get('tags') or '').strip()

    if not title or not subject or not content:
        flash('Please provide title, subject, and note content.', 'danger')
        return redirect(url_for('notes'))

    nid = db_manager.create_note(user_id, title, subject, content, tags)
    if nid:
        flash(f'Note "{title}" saved successfully!', 'success')
    else:
        flash('Could not save note. Please try again.', 'danger')

    return redirect(url_for('notes'))


@app.route('/notes/<note_id>/edit', methods=['POST'])
def edit_note_route(note_id):
    if 'user_id' not in session:
        return redirect(url_for('login'))

    user_id = session['user_id']
    title = (request.form.get('title') or '').strip()
    subject = (request.form.get('subject') or '').strip()
    content = (request.form.get('content') or '').strip()
    tags = (request.form.get('tags') or '').strip()

    if not title or not subject or not content:
        flash('Please fill in all required note fields.', 'danger')
        return redirect(url_for('notes'))

    ok = db_manager.update_note(note_id, user_id, title, subject, content, tags)
    if ok:
        flash(f'Note "{title}" updated successfully.', 'success')
    else:
        flash('Could not update note. Access denied or note not found.', 'danger')

    return redirect(url_for('notes'))


@app.route('/notes/<note_id>/delete', methods=['POST'])
def delete_note_route(note_id):
    if 'user_id' not in session:
        return redirect(url_for('login'))

    user_id = session['user_id']
    ok = db_manager.delete_note(note_id, user_id)
    if ok:
        flash('Note deleted successfully.', 'success')
    else:
        flash('Could not delete note.', 'danger')

    return redirect(url_for('notes'))


# ---------------------------------------------------------------------------
# Video Tutorials & Lectures (Phase 4)
# ---------------------------------------------------------------------------
@app.route('/videos', methods=['GET'])
def videos():
    if 'user_id' not in session:
        return redirect(url_for('login'))

    subject_filter = request.args.get('subject', '').strip()
    search_q = request.args.get('q', '').strip()

    vids = video_catalog.get_all_videos(
        subject=subject_filter if subject_filter else None,
        search=search_q if search_q else None
    )

    all_subjects = video_catalog.get_all_subject_names()
    active_video = vids[0] if vids else video_catalog.VERIFIED_VIDEOS[0]

    return render_template(
        'videos.html',
        video_list=vids,
        active_video=active_video,
        all_subjects=all_subjects,
        current_subject=subject_filter,
        search_query=search_q
    )


# ---------------------------------------------------------------------------
# Quiz
# ---------------------------------------------------------------------------
@app.route('/quiz/<subject_id>', methods=['GET', 'POST'])
def quiz(subject_id):
    if 'user_id' not in session:
        return redirect(url_for('login'))

    subject = db_manager.get_subject_by_id(subject_id)
    if not subject:
        return redirect(url_for('dashboard'))

    if request.method == 'POST':
        correct_answers = session.get('quiz_answers', {})
        total_questions = len(correct_answers)

        if total_questions == 0:
            return redirect(url_for('dashboard'))

        score_counter = 0
        for q_id, correct_idx in correct_answers.items():
            user_answer = request.form.get(q_id)
            if user_answer is not None and int(user_answer) == int(correct_idx):
                score_counter += 1

        final_score = int((score_counter / total_questions) * 100)

        db_manager.save_quiz_result(session['user_id'], subject_id, final_score)
        session.pop('quiz_answers', None)

        if final_score >= 70:
            flash(f'Quiz Complete! You scored {final_score}/100 on {subject["name"]}. Great job!', 'success')
        elif final_score >= 40:
            flash(f'Quiz Complete! You scored {final_score}/100 on {subject["name"]}. Keep practising!', 'warning')
        else:
            flash(f'Quiz Complete! You scored {final_score}/100 on {subject["name"]}. Review the material and try again.', 'danger')

        return redirect(url_for('dashboard'))

    # GET — generate quiz questions via AI (or fallback)
    from recommender import generate_quiz
    questions = generate_quiz(subject['name'])

    quiz_answers = {}
    for i, q in enumerate(questions):
        quiz_answers[f"q{i}"] = q.get("correct", 0)
    session['quiz_answers'] = quiz_answers

    return render_template('quiz.html', subject=subject, questions=questions)


# ---------------------------------------------------------------------------
# Recommendations
# ---------------------------------------------------------------------------
@app.route('/recommendations')
def recommendations():
    if 'user_id' not in session:
        return redirect(url_for('login'))

    from recommender import get_recommendations
    recs = get_recommendations(session['user_id'])
    return render_template('recommendations.html', recommendations=recs)


# ---------------------------------------------------------------------------
# Update profile
# ---------------------------------------------------------------------------
@app.route('/update_profile', methods=['POST'])
def update_profile():
    if 'user_id' not in session:
        return redirect(url_for('login'))

    new_branch = request.form.get('branch') or session['branch']
    try:
        new_sem = max(1, min(8, int(request.form.get('semester', session['semester']))))
    except (TypeError, ValueError):
        new_sem = session['semester']

    db_manager.update_user_profile(session['user_id'], new_branch, new_sem)

    session['branch'] = new_branch
    session['semester'] = new_sem
    flash('Profile updated successfully.', 'success')
    return redirect(url_for('dashboard'))


# ---------------------------------------------------------------------------
# View resource (redirect from recommendations -> library)
# ---------------------------------------------------------------------------
@app.route('/view_resource')
def view_resource():
    """Redirect to the library page for a given subject."""
    if 'user_id' not in session:
        return redirect(url_for('login'))
    subject = request.args.get('subject', '')
    branch = session.get('branch', '')
    semester = session.get('semester', 1)
    row = db_manager.get_subject_by_name(subject, branch, semester)
    if row:
        return redirect(url_for('library', branch=branch, semester=semester, subject_id=row['id']))
    return redirect(url_for('library', branch=branch, semester=semester))


# ---------------------------------------------------------------------------
# Global Library
# ---------------------------------------------------------------------------
@app.route('/library', methods=['GET', 'POST'])
def library():
    if 'user_id' not in session:
        return redirect(url_for('login'))

    selected_branch = (
        request.form.get('branch')
        or request.args.get('branch')
        or session.get('branch', 'Computer Science Engineering')
    )
    try:
        selected_sem = int(
            request.form.get('semester')
            or request.args.get('semester')
            or session.get('semester', 1)
        )
    except (TypeError, ValueError):
        selected_sem = 1
    selected_sem = max(1, min(8, selected_sem))

    selected_subject_id = request.args.get('subject_id')

    from recommender import generate_subjects, get_ai_resources
    subjects = generate_subjects(selected_branch, selected_sem)

    ai_resources = None
    target_subject = None

    if selected_subject_id:
        for sub in subjects:
            if str(sub.get('id', '')) == str(selected_subject_id):
                target_subject = sub
                break

        if target_subject:
            ai_resources = get_ai_resources(target_subject['name'], selected_branch, selected_sem)

    return render_template(
        'library.html',
        subjects=subjects,
        ai_resources=ai_resources,
        target_subject=target_subject,
        current_branch=selected_branch,
        current_sem=selected_sem,
        branches=BRANCHES
    )


# ---------------------------------------------------------------------------
# Chat endpoint (LearnBot)
# ---------------------------------------------------------------------------
@app.route('/chat', methods=['POST'])
def chat():
    if 'user_id' not in session:
        return jsonify({'reply': 'Please log in to use the chatbot.'}), 401

    user_id = session['user_id']

    # Rate limiting
    if not _check_chat_rate(user_id):
        return jsonify({
            'reply': 'You are sending messages too quickly. Please wait a moment before trying again.',
            'ai_mode': 'offline_engine'
        }), 429

    data = request.get_json(force=True, silent=True) or {}
    user_message = (data.get('message') or '').strip()
    history = data.get('history', [])

    if not user_message:
        return jsonify({'reply': 'Please type a message.'}), 400

    if len(user_message) > 2000:
        return jsonify({'reply': 'Your message is too long. Please keep it under 2000 characters.'}), 400

    from recommender import chat_with_ai
    reply, ai_mode = chat_with_ai(
        user_id=user_id,
        user_message=user_message,
        history=history,
        return_mode=True
    )

    # Persist chat turns to database for session continuity
    try:
        db_manager.save_chat_turn(user_id, 'user', user_message)
        db_manager.save_chat_turn(user_id, 'assistant', reply)
    except Exception:
        pass

    return jsonify({'reply': reply, 'ai_mode': ai_mode})


# ---------------------------------------------------------------------------
# Health endpoint — required for Render deployment checks
# ---------------------------------------------------------------------------
@app.route('/health')
def health():
    """Health check endpoint for Render, monitoring tools, and CI."""
    db_status = db_manager.get_db_status()
    groq_key = bool(os.environ.get("GROQ_API_KEY"))
    xai_key = bool(os.environ.get("XAI_API_KEY"))

    provider_name = "GroqCloud" if groq_key else ("xAI Grok" if xai_key else "None")

    status = {
        'status': 'ok',
        'app': 'LearningAI',
        'database': db_status,
        'ai_provider': {
            'configured': groq_key or xai_key,
            'provider': provider_name,
            'fallback_engine': 'active'
        }
    }
    return jsonify(status), 200


# ---------------------------------------------------------------------------
# Error handlers
# ---------------------------------------------------------------------------
@app.errorhandler(404)
def not_found(e):
    return render_template('error.html', code=404, message='Page not found.'), 404


@app.errorhandler(500)
def server_error(e):
    print(f"[500 Error] {e}")
    return render_template('error.html', code=500, message='Internal server error. Please try again.'), 500


@app.errorhandler(413)
def request_too_large(e):
    return jsonify({'error': 'Request too large. Maximum size is 16 MB.'}), 413


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------
if __name__ == '__main__':
    port = int(os.environ.get("PORT", 5000))
    app.run(host='0.0.0.0', port=port, debug=False, use_reloader=False)
