# 🎓 LearningAI — AI-Powered Learning Recommendation System

An intelligent learning platform that uses **AI (xAI Grok API)** to generate personalized academic content, quizzes, career roadmaps, and study recommendations for engineering students.

---

## ✨ Features

| Feature | Description |
|---|---|
| **AI-Generated Subjects** | Dynamically generates semester-wise subjects based on your branch using xAI Grok |
| **Smart Quizzes** | AI-generated MCQ quizzes to test your knowledge, with instant scoring |
| **Career Roadmaps** | Personalized 8-semester career roadmaps generated per engineering branch |
| **Study Recommendations** | AI-powered recommendations based on your quiz performance — highlights weak areas |
| **Resource Library** | AI-curated study resources (notes, videos, articles) for any subject |
| **AI Chatbot** | Built-in chatbot for academic Q&A, powered by Grok |
| **User Authentication** | Secure signup/login with hashed passwords |
| **Profile Management** | Update your branch and semester anytime |

---

## 🛠️ Tech Stack

### Backend (`/backend`)

| Technology | Purpose |
|---|---|
| **Python 3** | Core language |
| **Flask** | Web framework (routes, sessions, templating) |
| **SQLite** | Lightweight database for users, subjects, quizzes, and roadmaps |
| **xAI Grok API** | AI engine for generating all academic content |
| **Werkzeug** | Password hashing and security utilities |
| **Jinja2** | Server-side HTML templating |
| **python-dotenv** | Environment variable management |

### Frontend (`/frontend`)

| Technology | Purpose |
|---|---|
| **HTML5** | Page structure (Jinja2 templates) |
| **CSS3** | Styling and responsive design |
| **JavaScript** | Client-side interactivity (chatbot, forms) |

---

## 📁 Project Structure

```
LearningRecommendationSystem/
├── backend/
│   ├── app.py              # Main Flask app — all routes and logic
│   ├── recommender.py      # Grok AI integration — subjects, quizzes, recommendations
│   ├── db_init.py          # Database schema initialization
│   ├── requirements.txt    # Python dependencies
│   ├── .env.example        # Environment variable template
│   └── .env                # Your API keys (not committed to git)
│
├── frontend/
│   ├── templates/          # Jinja2 HTML templates
│   │   ├── base.html       # Base layout with navbar and chatbot
│   │   ├── dashboard.html  # Main dashboard with subjects and roadmap
│   │   ├── login.html      # Login page
│   │   ├── signup.html     # Registration page
│   │   ├── quiz.html       # AI-generated quiz page
│   │   ├── recommendations.html  # Personalized recommendations
│   │   ├── library.html    # AI-curated resource library
│   │   └── semester.html   # Semester subject view
│   └── static/
│       ├── style.css       # Global styles
│       └── script.js       # Client-side JavaScript
│
├── .gitignore
└── README.md
```

---

## 🚀 How to Run Locally

### Prerequisites

- **Python 3.8+** installed
- **xAI API Key** — get one at [console.x.ai](https://console.x.ai)

### 1. Clone the Repository

```bash
git clone https://github.com/YOUR_USERNAME/LearningRecommendationSystem.git
cd LearningRecommendationSystem
```

### 2. Set Up the Backend

```bash
cd backend

# Create a virtual environment
python -m venv .venv

# Activate the virtual environment
# Windows:
.venv\Scripts\activate
# macOS/Linux:
source .venv/bin/activate

# Install dependencies
pip install -r requirements.txt
```

### 3. Configure Environment Variables

```bash
# Copy the example env file
cp .env.example .env

# Edit .env and add your real API key
# XAI_API_KEY=your-actual-key
# SECRET_KEY=any-random-secret-string
```

### 4. Run the App

```bash
python app.py
```

The app will start at **http://localhost:5000**

### 5. Use the App

1. Open `http://localhost:5000` in your browser
2. **Sign up** with your name, email, branch, and semester
3. **Dashboard** shows AI-generated subjects and a career roadmap
4. Take **quizzes** to test your knowledge
5. View **recommendations** based on your quiz scores
6. Browse the **library** for curated study resources
7. Chat with the **AI chatbot** for academic help

---

## 🔑 Environment Variables

| Variable | Description |
|---|---|
| `XAI_API_KEY` | Your xAI Grok API key for AI content generation |
| `SECRET_KEY` | Flask secret key for session management |

---

## 📝 How It Works

1. **User registers** with their engineering branch and semester
2. **AI generates subjects** specific to the user's branch and semester using Grok
3. **AI generates quizzes** (5 MCQs per subject) to assess knowledge
4. **Quiz scores** are stored and used to classify performance (weak / intermediate / strong)
5. **AI analyzes performance** and generates personalized study recommendations
6. **Career roadmaps** are generated per branch showing an 8-semester learning path
7. **Library resources** are AI-curated notes, videos, and articles for each subject
8. **Chatbot** provides real-time academic assistance using the Grok API
9. **Fallback system** — if the AI API is unavailable, the app uses pre-built local data to stay functional

---

## 🌐 Deployment

This project is structured with separate `frontend/` and `backend/` folders for easy deployment:

- **Backend** can be deployed on platforms like **Render**, **Railway**, or **Heroku**
- The frontend is served by Flask (Jinja2 templates), so deploying the backend deploys everything
- Set the environment variables (`XAI_API_KEY`, `SECRET_KEY`) on your hosting platform
- The app binds to `0.0.0.0` and reads the `PORT` environment variable for compatibility with cloud platforms

---

## 📄 License

This project is for educational purposes.
