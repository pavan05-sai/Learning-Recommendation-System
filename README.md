# LearningAI

**LearningAI** is an AI-powered personalized learning recommendation system for engineering students. It guides students through their semesters, evaluates their understanding via subject-wise quizzes (backend-graded), and provides AI-driven recommendations (notes & videos) for weak areas.

## Features
- **Student Dashboard**: View all subjects for your specific Branch and Semester.
- **Roadmaps**: Step-by-step learning paths for every subject.
- **Quiz System**: Multiple-choice quizzes with secure backend grading.
- **AI Recommendations**: Automatic suggestion of resources for subjects with scores < 40%.
- **Premium UI**: Modern dark-mode interface with glassmorphism effects.

## Local Development Setup

1. **Clone the Repository**
   ```bash
   git clone <your-repo-url>
   cd LearningRecommendationSystem
   ```

2. **Create Virtual Environment** (recommended)
   ```bash
   python -m venv venv
   source venv/bin/activate  # On Windows: venv\Scripts\activate
   ```

3. **Install Dependencies**
   ```bash
   pip install -r requirements.txt
   ```

4. **Set Up Environment Variables**
   ```bash
   cp .env.example .env
   # Edit .env and set your SECRET_KEY
   ```

5. **Initialize Database**
   ```bash
   python db_init.py
   ```

6. **Run the Application**
   ```bash
   python app.py
   ```
   Access the app at: [http://127.0.0.1:5000](http://127.0.0.1:5000)

---

## 🚀 Deployment Guide

### Option 1: Deploy to Render (Recommended - Free Tier Available)

1. **Push to GitHub**
   ```bash
   git add .
   git commit -m "Prepare for deployment"
   git push origin main
   ```

2. **Create Render Account**: Go to [render.com](https://render.com) and sign up

3. **Create New Web Service**:
   - Click "New +" → "Web Service"
   - Connect your GitHub repository
   - Configure:
     - **Name**: learningai
     - **Runtime**: Python 3
     - **Build Command**: `pip install -r requirements.txt && python db_init.py`
     - **Start Command**: `gunicorn app:app`
   
4. **Set Environment Variables** in Render Dashboard:
   - `SECRET_KEY`: Generate with `python -c "import secrets; print(secrets.token_hex(32))"`
   - `FLASK_DEBUG`: `False`

5. Click **Deploy** - Your app will be live at `https://learningai.onrender.com`

---

### Option 2: Deploy to Heroku

1. **Install Heroku CLI**: [Download here](https://devcenter.heroku.com/articles/heroku-cli)

2. **Login and Create App**
   ```bash
   heroku login
   heroku create learningai-app
   ```

3. **Set Environment Variables**
   ```bash
   heroku config:set SECRET_KEY=$(python -c "import secrets; print(secrets.token_hex(32))")
   heroku config:set FLASK_DEBUG=False
   ```

4. **Deploy**
   ```bash
   git push heroku main
   ```

5. **Initialize Database**
   ```bash
   heroku run python db_init.py
   ```

---

### Option 3: Deploy to Railway

1. Go to [railway.app](https://railway.app) and sign up

2. Click **"New Project"** → **"Deploy from GitHub Repo"**

3. Select your repository

4. Railway will auto-detect the Python project

5. Add environment variables:
   - `SECRET_KEY`: Your secure secret key
   - `FLASK_DEBUG`: `False`

6. Deploy automatically!

---

### Option 4: Deploy with Docker

1. **Build the Docker Image**
   ```bash
   docker build -t learningai .
   ```

2. **Run the Container**
   ```bash
   docker run -d -p 5000:5000 \
     -e SECRET_KEY=your-secret-key \
     -e FLASK_DEBUG=False \
     learningai
   ```

---

## Tech Stack
- **Backend**: Python (Flask)
- **Database**: SQLite
- **Frontend**: HTML5, CSS3, JavaScript (No frameworks, pure Vanilla)
- **AI Logic**: Rule-based scoring engine (Backend-controlled)
- **Production Server**: Gunicorn

## Project Structure
```
LearningRecommendationSystem/
├── app.py              # Main Flask application
├── wsgi.py             # WSGI entry point for production
├── recommender.py      # AI recommendation logic
├── db_init.py          # Database setup & seeding
├── generate_data.py    # Seed data generator
├── requirements.txt    # Python dependencies
├── Procfile            # Heroku/Render process file
├── runtime.txt         # Python version specification
├── .env.example        # Environment variables template
├── templates/          # HTML templates
├── static/             # CSS, JS, and assets
└── data/               # JSON configuration files
```

## Environment Variables

| Variable | Description | Default |
|----------|-------------|---------|
| `SECRET_KEY` | Flask session encryption key | Random (generate for production!) |
| `FLASK_DEBUG` | Enable debug mode | `False` |
| `PORT` | Server port | `5000` |

## License
MIT License
