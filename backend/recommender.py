# recommender.py
"""Grok LLM-powered engine for LearningAI.
All content (subjects, roadmaps, quizzes, recommendations, resources)
is generated dynamically by the xAI Grok API, backed by MongoDB Atlas.
"""

import json
import os
import re
import requests
from dotenv import load_dotenv

# Base dir is the backend folder where this file resides
BASE_DIR = os.path.abspath(os.path.dirname(__file__))

# Always load .env so the API key is available even when called standalone
load_dotenv(os.path.join(BASE_DIR, ".env"))

# xAI Grok API configuration
GROK_API_URL = "https://api.x.ai/v1/chat/completions"
# grok-2-1212 is the current stable xAI model (grok-3-mini-fast does not exist)
GROK_MODEL = "grok-2-1212"

# Scoring thresholds
WEAK_THRESHOLD = 40
INTERMEDIATE_THRESHOLD = 70


def _normalize_semester(semester):
    """Normalize semester to integer range [1, 8]."""
    try:
        sem = int(semester)
    except (TypeError, ValueError):
        sem = 1
    return max(1, min(8, sem))


def _clean_subject_names(rows):
    """Return normalized subject names from DB rows/dicts."""
    names = []
    for row in rows:
        name = ""
        if isinstance(row, dict):
            name = str(row.get("name", "")).strip()
        else:
            try:
                name = str(row["name"]).strip()
            except Exception:
                name = str(row).strip()
        if name:
            names.append(name)
    return names


def _is_generic_subject_name(name):
    """Detect placeholder/generic subject names that should be rejected."""
    lowered = (name or "").strip().lower()
    if not lowered:
        return True

    generic_patterns = [
        r"^subject\s*\d+$",
        r"^topic\s*[a-z0-9]+$",
        r"^course\s*\d+$",
        r"^module\s*\d+$",
        r"^unit\s*\d+$",
        r"^paper\s*\d+$",
        r"^introduction$",
        r"^fundamentals$",
        r"^basics$",
    ]
    return any(re.match(pattern, lowered) for pattern in generic_patterns)


def _has_semester_clash(branch, semester, subject_names):
    """Check if a semester list is too similar to another semester of same branch."""
    if not subject_names:
        return True

    import db_manager
    db = db_manager.get_db()
    cursor = db.subjects.find({"branch": branch, "semester": {"$ne": int(semester)}})

    by_sem = {}
    for doc in cursor:
        sem = int(doc["semester"])
        by_sem.setdefault(sem, set()).add(str(doc["name"]).strip().lower())

    current = {s.strip().lower() for s in subject_names if s and s.strip()}
    if not current:
        return True

    # If overlap is very high with any other semester, treat as invalid.
    for names in by_sem.values():
        overlap = len(current.intersection(names))
        if overlap >= 4:
            return True
    return False


def _subjects_need_regeneration(branch, semester, rows):
    """Validate cached/generated rows and determine if they should be regenerated."""
    names = _clean_subject_names(rows)
    if len(names) < 5:
        return True
    if len({n.lower() for n in names}) < 5:
        return True
    if any(_is_generic_subject_name(name) for name in names):
        return True
    expected = _get_fallback_subjects(branch, semester)
    expected_set = {x.strip().lower() for x in expected}
    actual_set = {x.strip().lower() for x in names}
    # If cached subjects barely align with semester-aware curriculum, refresh them.
    if len(actual_set.intersection(expected_set)) < 2:
        return True
    return _has_semester_clash(branch, semester, names)


def _get_api_key():
    """Get the xAI API key from environment."""
    return os.environ.get("XAI_API_KEY", "")


def _get_user_scores(user_id, db_path=None):
    """Fetch all quiz scores for a user from MongoDB."""
    import db_manager
    return db_manager.get_user_scores(user_id)


def _get_user_info(user_id, db_path=None):
    """Fetch user profile info from MongoDB."""
    import db_manager
    return db_manager.get_user_info(user_id)


def _classify_score(score):
    if score < WEAK_THRESHOLD:
        return "weak"
    elif score <= INTERMEDIATE_THRESHOLD:
        return "intermediate"
    else:
        return "strong"


def _get_ai_config():
    """Determine AI endpoint and model based on configured API key."""
    key = (os.environ.get("GROQ_API_KEY") or os.environ.get("XAI_API_KEY") or "").strip()
    if not key:
        return None, None, None, "None"

    if key.startswith("gsk_") or "groq" in os.environ.get("AI_PROVIDER", "").lower():
        endpoint = "https://api.groq.com/openai/v1/chat/completions"
        # openai/gpt-oss-120b is the most capable model available on this Groq account
        # (qwen/qwen3.8-27b has tight 1,000 OTPM limits; gpt-oss-120b has better headroom)
        model = os.environ.get("GROQ_MODEL", "openai/gpt-oss-120b")
        provider = "GroqCloud"
    else:
        endpoint = "https://api.x.ai/v1/chat/completions"
        model = os.environ.get("GROK_MODEL", "grok-2-1212")
        provider = "xAI Grok"

    return key, endpoint, model, provider


def _call_grok_api(messages, max_tokens=2000):
    """Call the LLM API (GroqCloud or xAI Grok) with a list of messages."""
    api_key, endpoint, model, provider = _get_ai_config()
    if not api_key:
        return None

    # GroqCloud free tier: cap max_tokens to avoid HTTP 429 rate limit errors.
    # llama-3.3-70b-versatile has 32K tokens/min, but individual calls are capped for safety.
    if provider == "GroqCloud":
        max_tokens = min(max_tokens, 800)

    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json"
    }

    payload = {
        "model": model,
        "messages": messages,
        "temperature": 0.7,
        "max_tokens": max_tokens
    }

    try:
        response = requests.post(endpoint, headers=headers, json=payload, timeout=30)
        if not response.ok:
            try:
                err = response.json()
            except Exception:
                err = response.text
            print(f"[{provider} API] HTTP {response.status_code} error: {err}")
            return None
        data = response.json()
        content = data["choices"][0]["message"]["content"].strip()
        # Strip code fences: handle ```json ... ``` and ``` ... ``` variants
        if content.startswith("```json"):
            content = content[len("```json"):].lstrip("\n")
        elif content.startswith("```"):
            content = content[len("```"):].lstrip("\n")
        if content.endswith("```"):
            content = content[:-3].rstrip("\n")
        return json.loads(content.strip())
    except requests.exceptions.Timeout:
        print(f"[{provider} API] Request timed out after 30 seconds.")
        return None
    except Exception as e:
        print(f"[{provider} API] Unexpected error: {e}")
        return None


# ==================== FALLBACK SUBJECTS (Real, Branch-Specific) ====================

def _get_fallback_subjects(branch, semester):
    """Return real branch/semester-specific subjects as fallback when AI is unavailable.
    Produces distinct lists per semester so each term isn't duplicated.
    """
    semester = _normalize_semester(semester)
    branch_lower = (branch or "").strip().lower()
    normalized = re.sub(r"[^a-z0-9& ]+", " ", branch_lower)

    def _bucket(sem):
        if sem <= 2:
            return 'early'
        if sem <= 4:
            return 'core'
        if sem <= 6:
            return 'advanced'
        return 'special'

    # Canonical per-semester subjects (5 each)
    fallback_by_semester = {
        'cse': {
            1: ["Programming in C", "Engineering Mathematics I", "Physics for Computing", "Basic Electrical", "Communication Skills"],
            2: ["Object Oriented Programming", "Discrete Mathematics", "Data Structures Fundamentals", "Digital Logic Design", "Environmental Science"],
            3: ["Data Structures & Algorithms", "Database Management Systems", "Computer Organization & Architecture", "Probability & Statistics", "Technical Writing"],
            4: ["Operating Systems", "Computer Networks", "Theory of Computation", "Microprocessors", "Software Engineering"],
            5: ["Design & Analysis of Algorithms", "Compiler Design", "Web Technologies", "Information Security", "Artificial Intelligence Basics"],
            6: ["Machine Learning", "Distributed Systems", "Cloud Computing", "Mobile Computing", "Elective I"],
            7: ["Data Mining & Warehousing", "Big Data Analytics", "Internet of Things", "DevOps", "Internship / Minor Project"],
            8: ["Deep Learning", "Blockchain Fundamentals", "Cybersecurity Practices", "Major Project", "Professional Elective"]
        },
        'it': {},  # will fall back to cse bucket
        'artificial intelligence': {
            1: ["Python Programming", "Linear Algebra", "Calculus for AI", "Discrete Mathematics", "Communication Skills"],
            2: ["Data Structures", "Probability & Statistics", "OOP with Java", "Digital Logic", "Ethics in AI"],
            3: ["Machine Learning Foundations", "Database Systems", "Signals & Systems", "Optimization Techniques", "Software Engineering"],
            4: ["Deep Learning", "Computer Vision", "Natural Language Processing", "Operating Systems", "Cloud Fundamentals"],
            5: ["Reinforcement Learning", "Big Data for AI", "Information Retrieval", "MLOps", "Elective I"],
            6: ["Graph Neural Networks", "Time Series Analysis", "AI Security & Privacy", "Distributed AI Systems", "Elective II"],
            7: ["Generative AI", "Recommendation Systems", "Edge AI & IoT", "Research Methodology", "Internship / Minor Project"],
            8: ["AI Product Development", "Responsible AI", "Model Deployment & Monitoring", "Major Project", "Seminar"]
        },
        'data science': {
            1: ["Python for Data Science", "Statistics I", "Linear Algebra", "Data Wrangling Basics", "Communication Skills"],
            2: ["Data Structures", "Probability", "SQL & Relational Databases", "Visualization Basics", "Business Communication"],
            3: ["Machine Learning", "Data Warehousing", "Exploratory Data Analysis", "Optimization", "Software Engineering"],
            4: ["Deep Learning", "Big Data Technologies", "Time Series Analysis", "Cloud Data Platforms", "Domain Elective"],
            5: ["Natural Language Processing", "Recommendation Systems", "Feature Engineering", "MLOps", "Elective I"],
            6: ["Advanced ML", "Bayesian Methods", "Graph Analytics", "Data Privacy", "Elective II"],
            7: ["Applied Analytics Project", "A/B Testing", "Streaming Data", "Responsible AI", "Internship"],
            8: ["Capstone Analytics", "Product Analytics", "Model Monitoring", "Entrepreneurship", "Seminar"]
        },
        'ece': {
            1: ["Basic Electronics", "Engineering Mathematics I", "Physics", "Programming in C", "Workshop"],
            2: ["Circuit Theory", "Digital Logic Design", "Signals & Systems", "Electronics Devices", "Environmental Science"],
            3: ["Analog Electronics", "Microprocessors", "Communication Systems", "Network Analysis", "Probability & Statistics"],
            4: ["Control Systems", "Digital Signal Processing", "Electromagnetic Theory", "VLSI Design", "Microcontrollers"],
            5: ["Wireless Communication", "Information Theory & Coding", "Embedded Systems", "RF Engineering", "Elective I"],
            6: ["Optical Communication", "Antennas & Wave Propagation", "Industrial Electronics", "IoT Systems", "Elective II"],
            7: ["Satellite Communication", "Advanced VLSI", "DSP Applications", "Internship / Minor Project", "Open Elective"],
            8: ["5G/6G Technologies", "Robotics & Automation", "Project Management", "Major Project", "Seminar"]
        },
        'eee': {
            1: ["Engineering Mathematics I", "Basic Electrical Engineering", "Physics", "Programming in C", "Workshop"],
            2: ["Network Analysis", "Electrical Machines I", "Digital Electronics", "Electromagnetic Field Theory", "Environmental Studies"],
            3: ["Electrical Machines II", "Power Systems I", "Control Systems", "Power Electronics", "Measurements & Instrumentation"],
            4: ["Power Systems II", "Microprocessors", "Signals & Systems", "Energy Conversion", "Professional Communication"],
            5: ["High Voltage Engineering", "Renewable Energy Systems", "Power System Protection", "Electrical Drives", "Elective I"],
            6: ["Smart Grid", "Power Quality", "HVDC Transmission", "Embedded Systems", "Elective II"],
            7: ["Electric Vehicles", "SCADA & Automation", "Industrial Power Systems", "Internship / Minor Project", "Open Elective"],
            8: ["Energy Audit & Management", "Advanced Power Electronics", "Major Project", "Entrepreneurship", "Seminar"]
        },
        'mechanical': {
            1: ["Engineering Graphics", "Engineering Mathematics I", "Physics", "Workshop Practice", "Basics of Mechanical Engineering"],
            2: ["Thermodynamics", "Engineering Mechanics", "Material Science", "Numerical Methods", "Environmental Science"],
            3: ["Fluid Mechanics", "Kinematics of Machines", "Manufacturing Processes", "Strength of Materials", "Metrology"],
            4: ["Heat Transfer", "Dynamics of Machines", "Machine Design I", "Applied Thermodynamics", "CAD/CAM"],
            5: ["Design of Machine Elements", "Refrigeration & Air Conditioning", "Industrial Engineering", "Automobile Engineering", "Elective I"],
            6: ["Finite Element Analysis", "Robotics", "Power Plant Engineering", "Mechatronics", "Elective II"],
            7: ["Advanced Manufacturing", "Additive Manufacturing", "Project Management", "Internship / Minor Project", "Open Elective"],
            8: ["Renewable Energy Systems", "Maintenance Engineering", "Major Project", "Entrepreneurship", "Seminar"]
        },
        'civil': {
            1: ["Engineering Drawing", "Engineering Mathematics I", "Physics", "Basic Civil Engineering", "Workshop"],
            2: ["Building Materials", "Surveying", "Strength of Materials", "Geology for Engineers", "Environmental Science"],
            3: ["Structural Analysis", "Concrete Technology", "Fluid Mechanics", "Transportation Engineering I", "Soil Mechanics"],
            4: ["Design of RC Structures", "Hydrology", "Transportation Engineering II", "Foundation Engineering", "Construction Materials Lab"],
            5: ["Steel Structures", "Water Resources Engineering", "Environmental Engineering", "Highway Design", "Elective I"],
            6: ["Prestressed Concrete", "Earthquake Engineering", "Irrigation Engineering", "Project Planning & Management", "Elective II"],
            7: ["Advanced Foundation Design", "Bridge Engineering", "Urban Planning", "Internship / Minor Project", "Open Elective"],
            8: ["Smart Infrastructure", "GIS & Remote Sensing", "Major Project", "Contracts & Estimation", "Seminar"]
        },
        'chemical': {
            1: ["Engineering Chemistry", "Engineering Mathematics I", "Physics", "Programming in C", "Workshop"],
            2: ["Material & Energy Balances", "Thermodynamics I", "Fluid Mechanics Basics", "Physical Chemistry", "Environmental Science"],
            3: ["Heat Transfer I", "Mass Transfer I", "Chemical Process Calculations", "Mechanical Operations", "Chemical Engineering Thermodynamics"],
            4: ["Reaction Engineering I", "Process Instrumentation", "Fluid Flow Operations", "Chemical Technology I", "Numerical Methods"],
            5: ["Reaction Engineering II", "Heat Transfer II", "Mass Transfer II", "Process Dynamics & Control", "Elective I"],
            6: ["Transport Phenomena", "Process Design", "Chemical Technology II", "Safety Engineering", "Elective II"],
            7: ["Plant Design & Economics", "Process Modelling", "Industrial Training / Internship", "Open Elective", "Project Phase I"],
            8: ["Process Optimization", "Environmental Process Engineering", "Major Project", "Entrepreneurship", "Seminar"]
        },
        'biotechnology': {
            1: ["Biology for Engineers", "Engineering Mathematics I", "Chemistry", "Programming Basics", "Communication Skills"],
            2: ["Cell Biology", "Biochemistry", "Microbiology", "Statistics", "Environmental Science"],
            3: ["Genetics", "Molecular Biology", "Immunology", "Bioprocess Engineering I", "Bioinformatics Basics"],
            4: ["Recombinant DNA Technology", "Bioprocess Engineering II", "Enzyme Technology", "Analytical Techniques", "Biostatistics"],
            5: ["Genetic Engineering", "Plant Biotechnology", "Animal Biotechnology", "Downstream Processing", "Elective I"],
            6: ["Industrial Biotechnology", "Pharmaceutical Biotechnology", "Systems Biology", "Bioreactor Design", "Elective II"],
            7: ["Omics Technologies", "Clinical Biotechnology", "Internship / Minor Project", "Open Elective", "Research Methodology"],
            8: ["Biotech Product Development", "Regulatory Affairs", "Major Project", "Entrepreneurship", "Seminar"]
        },
        'aerospace': {
            1: ["Engineering Mathematics I", "Physics", "Engineering Mechanics", "Programming in C", "Workshop"],
            2: ["Engineering Drawing", "Thermodynamics", "Materials Science", "Electrical Fundamentals", "Communication Skills"],
            3: ["Fluid Mechanics", "Aerodynamics I", "Aircraft Structures I", "Propulsion Basics", "Numerical Methods"],
            4: ["Aerodynamics II", "Aircraft Structures II", "Flight Mechanics I", "Propulsion Systems", "Control Systems"],
            5: ["Aircraft Design I", "Avionics", "Flight Mechanics II", "Heat Transfer", "Elective I"],
            6: ["Space Mechanics", "Computational Fluid Dynamics", "Aircraft Production", "Aeroelasticity", "Elective II"],
            7: ["Guidance & Navigation", "Rocket Propulsion", "Internship / Minor Project", "Open Elective", "Project Phase I"],
            8: ["Unmanned Aerial Systems", "Spacecraft Systems", "Major Project", "Entrepreneurship", "Seminar"]
        },
        'instrumentation': {
            1: ["Engineering Mathematics I", "Physics", "Basic Electrical Engineering", "Programming Basics", "Workshop"],
            2: ["Circuit Theory", "Electronic Devices", "Signals & Systems", "Digital Logic", "Environmental Science"],
            3: ["Analog Circuits", "Sensors & Transducers", "Control Systems I", "Microprocessors", "Probability & Statistics"],
            4: ["Digital Signal Processing", "Industrial Instrumentation", "Process Control", "Communication Systems", "Embedded Systems"],
            5: ["Control Systems II", "Biomedical Instrumentation", "PLC & SCADA", "Measurement Systems", "Elective I"],
            6: ["Advanced Process Control", "Industrial Automation", "Robotics Basics", "IoT Systems", "Elective II"],
            7: ["Smart Sensors", "Instrumentation System Design", "Internship / Minor Project", "Open Elective", "Project Phase I"],
            8: ["AI in Automation", "Instrumentation Reliability", "Major Project", "Entrepreneurship", "Seminar"]
        },
    }

    # Alias maps
    fallback_by_semester['information technology'] = fallback_by_semester['cse']
    fallback_by_semester['computer science'] = fallback_by_semester['cse']
    fallback_by_semester['computer science engineering'] = fallback_by_semester['cse']
    fallback_by_semester['artificial intelligence & machine learning'] = fallback_by_semester['artificial intelligence']
    fallback_by_semester['aiml'] = fallback_by_semester['artificial intelligence']
    fallback_by_semester['electronics & communication engineering'] = fallback_by_semester['ece']
    fallback_by_semester['electrical engineering'] = fallback_by_semester['eee']
    fallback_by_semester['mechanical engineering'] = fallback_by_semester['mechanical']
    fallback_by_semester['civil engineering'] = fallback_by_semester['civil']
    fallback_by_semester['chemical engineering'] = fallback_by_semester['chemical']
    fallback_by_semester['automobile engineering'] = fallback_by_semester['mechanical']
    fallback_by_semester['web development'] = fallback_by_semester['cse']
    fallback_by_semester['cyber security'] = fallback_by_semester['cse']
    fallback_by_semester['cloud & devops'] = fallback_by_semester['cse']

    def pick_list(key):
        branch_map = fallback_by_semester.get(key)
        if not branch_map:
            return None
        return branch_map.get(semester) or branch_map.get(min(branch_map, key=lambda k: abs(k-semester)))

    # Try exact and substring keys
    for candidate in (normalized, branch_lower):
        subjects = pick_list(candidate)
        if subjects:
            return subjects

    for key in fallback_by_semester:
        if key in normalized:
            subjects = pick_list(key)
            if subjects:
                return subjects

    # Generic per-semester fallback keeps semesters distinct.
    generic = {
        1: ["Engineering Mathematics I", "Physics", "Programming Fundamentals", "Basic Electrical", "Communication Skills"],
        2: ["Engineering Mathematics II", "Chemistry", "Object Oriented Programming", "Environmental Science", "Engineering Graphics"],
        3: ["Data Structures", "Discrete Mathematics", "Digital Logic", "Probability & Statistics", "Technical Writing"],
        4: ["Operating Systems", "Database Systems", "Computer Networks", "Microprocessors", "Software Engineering"],
        5: ["Design & Analysis of Algorithms", "Web Technologies", "Information Security", "Computer Architecture", "Elective I"],
        6: ["Machine Learning", "Cloud Computing", "Distributed Systems", "Mobile Computing", "Elective II"],
        7: ["Data Mining", "Internet of Things", "DevOps", "Internship / Minor Project", "Open Elective"],
        8: ["Advanced Computing Topics", "Project Management", "Entrepreneurship", "Major Project", "Seminar"]
    }
    return generic[semester]




def _get_fallback_roadmap(branch):
    """Return a real pre-written 8-semester roadmap for a branch."""
    branch_lower = branch.lower()

    roadmaps = {
        "computer science": [
            "Sem 1: Programming in C, Engineering Maths, Problem Solving",
            "Sem 2: OOP with Java/C++, Data Structures fundamentals",
            "Sem 3: Data Structures & Algorithms, DBMS, Digital Logic",
            "Sem 4: OS, Computer Networks, Theory of Computation",
            "Sem 5: Software Engineering, Compilers, Computer Architecture",
            "Sem 6: Web Development, Cloud Computing, Electives",
            "Sem 7: Machine Learning, Distributed Systems, Internship",
            "Sem 8: Capstone Project, Interview Prep, Career Placement",
        ],
        "information technology": [
            "Sem 1: Programming basics, Maths, Communication Skills",
            "Sem 2: Data Structures, Web Technologies basics",
            "Sem 3: DBMS, Computer Networks, OOP",
            "Sem 4: OS, Software Engineering, Network Security",
            "Sem 5: Web Frameworks, Cloud Services, UI/UX Design",
            "Sem 6: Mobile App Development, DevOps, Electives",
            "Sem 7: Full Stack Projects, Cybersecurity, Internship",
            "Sem 8: Capstone Project, Portfolio, Career Placement",
        ],
        "artificial intelligence": [
            "Sem 1: Programming in Python, Maths, Statistics basics",
            "Sem 2: Linear Algebra, Data Structures, Probability",
            "Sem 3: Machine Learning fundamentals, DBMS",
            "Sem 4: Deep Learning, Computer Vision basics",
            "Sem 5: NLP, Reinforcement Learning, Big Data",
            "Sem 6: AI Ethics, MLOps, Advanced Neural Networks",
            "Sem 7: AI Research Projects, Internship, Publications",
            "Sem 8: Capstone AI System, GATE/Industry Prep",
        ],
        "data science": [
            "Sem 1: Python programming, Statistics, Probability",
            "Sem 2: Data Structures, Linear Algebra, SQL basics",
            "Sem 3: Machine Learning, DBMS, Data Wrangling",
            "Sem 4: Deep Learning, Data Visualisation, Big Data",
            "Sem 5: NLP, Time Series Analysis, Cloud Platforms",
            "Sem 6: Advanced ML, Feature Engineering, Electives",
            "Sem 7: Data Science Projects, Internship, Kaggle",
            "Sem 8: Capstone Analytics Project, Career Placement",
        ],
        "electronics": [
            "Sem 1: Basic Electronics, Engineering Maths, Physics",
            "Sem 2: Circuit Analysis, Digital Logic Design",
            "Sem 3: Signals & Systems, Analog Electronics",
            "Sem 4: Communication Systems, Microprocessors",
            "Sem 5: VLSI Design, Digital Signal Processing",
            "Sem 6: Embedded Systems, RF Engineering, Electives",
            "Sem 7: IoT, Advanced Communication, Internship",
            "Sem 8: Capstone Project, GATE/Industry Prep",
        ],
        "electrical": [
            "Sem 1: Circuit Theory, Engineering Maths, Physics",
            "Sem 2: Electrical Machines basics, Network Analysis",
            "Sem 3: Electrical Machines, Power Systems I",
            "Sem 4: Control Systems, Power Electronics",
            "Sem 5: Power Systems II, Electromagnetic Theory",
            "Sem 6: High Voltage Engg, Renewable Energy, Electives",
            "Sem 7: Smart Grid, Power Quality, Internship",
            "Sem 8: Capstone Project, GATE/UPSC Preparation",
        ],
        "mechanical": [
            "Sem 1: Engineering Drawing, Maths, Physics, Workshop",
            "Sem 2: Mechanics of Solids, Thermodynamics basics",
            "Sem 3: Fluid Mechanics, Manufacturing Processes",
            "Sem 4: Machine Design, Heat Transfer",
            "Sem 5: Theory of Machines, Industrial Engineering",
            "Sem 6: CAD/CAM, Automobile Engg, Electives",
            "Sem 7: Robotics, Finite Element Analysis, Internship",
            "Sem 8: Capstone Design Project, GATE Preparation",
        ],
        "civil": [
            "Sem 1: Engineering Drawing, Maths, Surveying basics",
            "Sem 2: Building Materials, Mechanics of Structures",
            "Sem 3: Structural Analysis, Geotechnical Engg",
            "Sem 4: Transportation Engineering, Concrete Technology",
            "Sem 5: Environmental Engineering, Water Resources",
            "Sem 6: Construction Management, Earthquake Engg",
            "Sem 7: Smart Infrastructure, GIS & Remote Sensing, Internship",
            "Sem 8: Capstone Project, GATE/Government Exam Prep",
        ],
    }

    for key, roadmap in roadmaps.items():
        if key in branch_lower:
            return roadmap

    # Generic engineering fallback
    return [
        "Sem 1: Engineering Maths, Basic Sciences, Programming",
        "Sem 2: Core Domain Introduction, Problem Solving",
        "Sem 3: Core Subject I, Core Subject II, Lab Practice",
        "Sem 4: Core Subject III, Core Subject IV, Mini Project",
        "Sem 5: Advanced Core, Elective I, Industry Exposure",
        "Sem 6: Elective II, Specialisation, Domain Projects",
        "Sem 7: Internship, Applied Research, Industry Skills",
        "Sem 8: Capstone Project, Portfolio, Career Placement",
    ]


# ==================== AI GENERATION FUNCTIONS ====================

def generate_subjects(branch, semester, db_path=None):
    """Generate subjects for a branch/semester using Grok AI.
    Results are cached in MongoDB Atlas.
    Returns a list of subject dicts with id, name, branch, semester, roadmap.
    """
    semester = _normalize_semester(semester)
    import db_manager

    # Check cache first
    existing = db_manager.get_subjects_by_branch_sem(branch, semester)
    if existing:
        if not _subjects_need_regeneration(branch, semester, existing):
            return existing
        db_manager.delete_subjects_by_branch_sem(branch, semester)

    # Generate via AI with strict AICTE/UGC-aligned prompt
    system_msg = """You are an AI Academic Learning Recommendation Engine for Indian BTech and MTech students.
You behave like a university curriculum expert (AICTE/UGC aligned).
STRICT RULES:
1. DO NOT output placeholder names like "Subject 1", "Topic A", etc.
2. DO NOT generate generic or fake subjects.
3. Use REAL university-level subjects ONLY.
4. Recommendations MUST depend on the Branch/Domain and Semester.
5. Return ONLY valid JSON, no extra text."""

    user_msg = f"""Generate accurate, semester-wise learning subjects for:
Branch: {branch}
Semester: {semester} (out of 8)
Degree: BTech

Return JSON format — an array of objects:
[
  {{
    "name": "Real Subject Name",
    "category": "Core",
    "why_this_subject": "Brief reason why this subject is taught in this semester",
    "core_topics": ["Topic1", "Topic2", "Topic3", "Topic4", "Topic5"],
    "learning_sequence": ["Step1", "Step2", "Step3", "Step4", "Step5"],
    "difficulty_level": "Beginner / Intermediate / Advanced",
    "practical_outcomes": "What the student can do after completing this",
    "roadmap": ["Topic 1: Introduction & Fundamentals", "Topic 2: Core Concepts", "Topic 3: Intermediate Techniques", "Topic 4: Advanced Applications", "Topic 5: Review & Assessment"]
  }}
]

SUBJECT GENERATION RULES:
- Generate exactly 5 subjects.
- Subjects must be REAL subjects taught at Indian universities for {branch} in Semester {semester}.
- Earlier semesters (1-3) should have foundational subjects (Math, Physics, Programming basics).
- Middle semesters (4-5) should have core branch subjects.
- Later semesters (6-8) should have advanced/specialized/elective subjects.
- Each roadmap should have 5 meaningful, specific topic names (not generic).
- No duplicate subject names.
- Core topics must be academically correct.
- Learning sequence must be logical.
- Outcomes must reflect industry or research readiness.

Examples of REAL subjects by branch (use only if relevant to the semester):
  CSE/IT: Data Structures, Operating Systems, DBMS, Computer Networks, Software Engineering
  AI&ML/DS: Machine Learning, Deep Learning, Probability & Statistics, Data Mining, NLP
  ECE: Signals and Systems, Analog Electronics, Digital Electronics, Communication Systems, VLSI Design
  EEE: Electrical Machines, Power Systems, Control Systems, Power Electronics
  Mechanical: Thermodynamics, Fluid Mechanics, Manufacturing Processes, Machine Design
  Civil: Structural Analysis, Geotechnical Engineering, Transportation Engineering, Environmental Engineering

FINAL VALIDATION: If any subject is generic, fake, or unrelated to {branch}/Semester {semester} → REGENERATE.
"""
    messages = [
        {"role": "system", "content": system_msg},
        {"role": "user", "content": user_msg}
    ]

    result = _call_grok_api(messages, max_tokens=3000)

    if not result or not isinstance(result, list):
        fallback_subjects = _get_fallback_subjects(branch, semester)
        result = [{"name": s, "roadmap": []} for s in fallback_subjects]
    else:
        ai_names = _clean_subject_names(result)
        if (
            len(ai_names) < 5
            or len({n.lower() for n in ai_names}) < 5
            or any(_is_generic_subject_name(name) for name in ai_names)
            or _has_semester_clash(branch, semester, ai_names)
        ):
            fallback_subjects = _get_fallback_subjects(branch, semester)
            result = [{"name": s, "roadmap": []} for s in fallback_subjects]

    # Save to MongoDB Atlas
    return db_manager.save_subjects_batch(branch, semester, result)


def generate_roadmap(branch, db_path=None):
    """Generate a career roadmap for a branch using Grok AI.
    Returns a list of 8 strings (one per semester).
    Cached in MongoDB roadmaps collection.
    """
    import db_manager

    # Check cache
    existing = db_manager.get_roadmap_by_branch(branch)
    if existing and len(existing) >= 8:
        return existing

    # Generate via AI
    system_msg = "You are a career advisor for engineering students. Return ONLY valid JSON."
    user_msg = f"""Create an 8-semester career/learning roadmap for a student studying "{branch}".

Return a JSON array of exactly 8 strings, one per semester. Each string should list 2-3 key skills/topics for that semester.

Example format:
["Sem 1: Skill A, Skill B", "Sem 2: Skill C, Skill D", ...]

Rules:
- Start with foundational topics in early semesters
- Progress to advanced/specialized topics in later semesters
- Final semester should mention capstone project and career prep
- Keep each entry concise (under 60 characters)
"""
    messages = [
        {"role": "system", "content": system_msg},
        {"role": "user", "content": user_msg}
    ]

    result = _call_grok_api(messages)

    if not result or not isinstance(result, list) or len(result) < 8:
        if result and isinstance(result, list) and len(result) > 0:
            padded = list(result)
            while len(padded) < 8:
                padded.append(f"Semester {len(padded)+1} skills for {branch}")
            db_manager.save_roadmap_by_branch(branch, padded)
            return padded
        fallback = _get_fallback_roadmap(branch)
        db_manager.save_roadmap_by_branch(branch, fallback)
        return fallback

    roadmap_list = result[:8]
    db_manager.save_roadmap_by_branch(branch, roadmap_list)
    return roadmap_list


def generate_quiz(subject_name):
    """Generate 5 quiz questions for a subject using Grok AI.
    Returns a list of question dicts (not cached — fresh each time).
    """
    system_msg = """You are an expert quiz creator for Indian university engineering students (AICTE/UGC aligned).
Return ONLY valid JSON. DO NOT include any text outside the JSON array.
Questions must test REAL academic knowledge — no generic or placeholder questions."""
    user_msg = f"""Create exactly 5 multiple-choice quiz questions for the subject: "{subject_name}"

Return JSON format:
[
  {{
    "question": "Academically accurate question text?",
    "options": ["Option A", "Option B", "Option C", "Option D"],
    "correct": 0
  }}
]

Rules:
- "correct" is the 0-based index of the correct option
- Questions must test REAL, specific knowledge of {subject_name} as taught in Indian engineering colleges
- Mix difficulty: 2 easy, 2 medium, 1 hard
- Options must be plausible and academically relevant (no joke or obviously wrong answers)
- Each question must have exactly 4 options
- Cover different core topics within {subject_name}
- Questions should reflect GATE/university exam level content
"""
    messages = [
        {"role": "system", "content": system_msg},
        {"role": "user", "content": user_msg}
    ]

    result = _call_grok_api(messages)

    if not result or not isinstance(result, list):
        return _get_fallback_quiz(subject_name)

    return result


def _get_fallback_quiz(subject_name):
    """Return real subject-specific quiz questions with varied correct answers.
    Correct index is randomised (0-3) so quizzes are meaningful without the API."""
    import hashlib

    subject_lower = subject_name.lower()

    # Subject-specific real question banks
    question_bank = {
        "data structures": [
            {"question": "What is the time complexity of searching in a balanced Binary Search Tree?",
             "options": ["O(n)", "O(log n)", "O(n²)", "O(1)"],
             "correct": 1},
            {"question": "Which data structure uses LIFO (Last In First Out) order?",
             "options": ["Queue", "Linked List", "Stack", "Tree"],
             "correct": 2},
            {"question": "What is the worst-case time complexity of QuickSort?",
             "options": ["O(n log n)", "O(log n)", "O(n)", "O(n²)"],
             "correct": 3},
            {"question": "Which traversal of a Binary Search Tree gives elements in sorted order?",
             "options": ["Pre-order", "In-order", "Post-order", "Level-order"],
             "correct": 1},
            {"question": "What is the space complexity of Merge Sort?",
             "options": ["O(1)", "O(log n)", "O(n)", "O(n²)"],
             "correct": 2},
        ],
        "operating systems": [
            {"question": "Which scheduling algorithm gives minimum average waiting time?",
             "options": ["FCFS", "Round Robin", "SJF (Shortest Job First)", "Priority"],
             "correct": 2},
            {"question": "What is a deadlock in an operating system?",
             "options": ["A process running forever", "A memory overflow condition",
                         "A CPU scheduling error", "Two or more processes waiting indefinitely for each other"],
             "correct": 3},
            {"question": "Which page replacement algorithm suffers from Belady's anomaly?",
             "options": ["LRU", "Optimal", "FIFO", "LFU"],
             "correct": 2},
            {"question": "What does a semaphore do in an OS?",
             "options": ["Manages CPU scheduling", "Controls access to shared resources",
                         "Handles disk I/O", "Allocates memory pages"],
             "correct": 1},
            {"question": "What is thrashing in an OS context?",
             "options": ["Excessive CPU usage", "Constant page faults reducing CPU utilisation",
                         "Disk fragmentation", "Network congestion"],
             "correct": 1},
        ],
        "database": [
            {"question": "Which normal form eliminates partial dependencies?",
             "options": ["1NF", "2NF", "3NF", "BCNF"],
             "correct": 1},
            {"question": "What does ACID stand for in database transactions?",
             "options": ["Array, Commit, Index, Delete",
                         "Atomicity, Consistency, Isolation, Durability",
                         "Access, Control, Integration, Data",
                         "Aggregate, Contain, Index, Distribute"],
             "correct": 1},
            {"question": "Which SQL command is used to remove a table from a database?",
             "options": ["DELETE TABLE", "REMOVE TABLE", "DROP TABLE", "TRUNCATE TABLE"],
             "correct": 2},
            {"question": "What is a foreign key?",
             "options": ["A primary key in another format",
                         "A key used for encryption",
                         "A field that links to a primary key in another table",
                         "An index on a non-primary column"],
             "correct": 2},
            {"question": "Which JOIN returns all rows from BOTH tables, filling nulls for non-matches?",
             "options": ["INNER JOIN", "LEFT JOIN", "RIGHT JOIN", "FULL OUTER JOIN"],
             "correct": 3},
        ],
        "machine learning": [
            {"question": "Which algorithm is used for classification and regression tasks based on proximity?",
             "options": ["K-Means", "K-Nearest Neighbours (KNN)", "SVM", "Naive Bayes"],
             "correct": 1},
            {"question": "What does overfitting mean in machine learning?",
             "options": ["Model performs well on training data but poorly on new data",
                         "Model performs poorly on both training and test data",
                         "Model converges too slowly",
                         "Model uses too many features"],
             "correct": 0},
            {"question": "Which activation function is most commonly used in hidden layers of deep neural networks?",
             "options": ["Sigmoid", "Tanh", "ReLU", "Softmax"],
             "correct": 2},
            {"question": "What is the purpose of the learning rate in gradient descent?",
             "options": ["To set the number of epochs",
                         "To control the step size in updating weights",
                         "To select training data",
                         "To regularise the model"],
             "correct": 1},
            {"question": "Which metric is best suited for evaluating an imbalanced classification dataset?",
             "options": ["Accuracy", "R² Score", "Mean Squared Error", "F1-Score"],
             "correct": 3},
        ],
        "computer networks": [
            {"question": "Which layer of the OSI model handles end-to-end delivery?",
             "options": ["Network layer", "Data Link layer", "Transport layer", "Session layer"],
             "correct": 2},
            {"question": "What is the maximum segment size in TCP?",
             "options": ["Based on IP MTU minus TCP/IP headers", "Fixed at 512 bytes",
                         "Fixed at 1500 bytes", "Determined randomly"],
             "correct": 0},
            {"question": "Which protocol is used to assign IP addresses dynamically?",
             "options": ["DNS", "ARP", "DHCP", "ICMP"],
             "correct": 2},
            {"question": "What does DNS stand for?",
             "options": ["Data Network System", "Domain Name System",
                         "Dynamic Numbering Service", "Distributed Node Server"],
             "correct": 1},
            {"question": "Which topology requires a central hub or switch?",
             "options": ["Bus", "Ring", "Mesh", "Star"],
             "correct": 3},
        ],
        "software engineering": [
            {"question": "Which SDLC model is best for projects with well-defined, unchanging requirements?",
             "options": ["Agile", "Spiral", "Waterfall", "RAD"],
             "correct": 2},
            {"question": "What does coupling refer to in software design?",
             "options": ["Number of lines of code", "Test coverage percentage",
                         "Degree of interdependence between modules", "Project timeline management"],
             "correct": 2},
            {"question": "Which testing method tests without knowledge of internal code structure?",
             "options": ["White-box testing", "Grey-box testing", "Unit testing", "Black-box testing"],
             "correct": 3},
            {"question": "What is the purpose of version control systems like Git?",
             "options": ["To compile code faster",
                         "To track changes and enable collaboration on code",
                         "To deploy applications to servers",
                         "To write test cases"],
             "correct": 1},
            {"question": "In Agile development, what is a Sprint?",
             "options": ["A code review process",
                         "A performance benchmark test",
                         "A time-boxed iteration for delivering working software",
                         "A deployment pipeline stage"],
             "correct": 2},
        ],
        "thermodynamics": [
            {"question": "What does the first law of thermodynamics state?",
             "options": ["Entropy always increases", "Energy cannot be created or destroyed",
                         "Heat flows from cold to hot", "Work done equals heat transferred"],
             "correct": 1},
            {"question": "What is the efficiency of a Carnot engine operating between 300K and 600K?",
             "options": ["25%", "33%", "50%", "75%"],
             "correct": 2},
            {"question": "Which process occurs at constant pressure?",
             "options": ["Isochoric", "Adiabatic", "Isothermal", "Isobaric"],
             "correct": 3},
            {"question": "What is entropy a measure of?",
             "options": ["Total energy of a system", "Pressure at constant temperature",
                         "Degree of disorder or randomness in a system", "Work output of an engine"],
             "correct": 2},
            {"question": "Which thermodynamic cycle is used in petrol engines?",
             "options": ["Rankine cycle", "Otto cycle", "Diesel cycle", "Brayton cycle"],
             "correct": 1},
        ],
        "signals": [
            {"question": "What is the Nyquist sampling theorem?",
             "options": ["Signal frequency must equal sampling rate",
                         "Sampling rate must be at least twice the maximum signal frequency",
                         "Sampling rate must equal the signal bandwidth",
                         "Signal must be sampled once per wavelength"],
             "correct": 1},
            {"question": "Which transform is used to convert a time-domain signal to the frequency domain?",
             "options": ["Laplace Transform", "Z-Transform", "Fourier Transform", "Wavelet Transform"],
             "correct": 2},
            {"question": "What is aliasing in digital signal processing?",
             "options": ["Signal amplification beyond limits",
                         "Distortion due to undersampling causing frequency overlap",
                         "Phase shift in a filter",
                         "Noise introduced during quantisation"],
             "correct": 1},
            {"question": "What type of system has output depending only on present and past inputs?",
             "options": ["Non-causal", "Time-variant", "Causal", "Non-linear"],
             "correct": 2},
            {"question": "What is the ROC (Region of Convergence) associated with?",
             "options": ["Fourier Transform", "Z-Transform", "DFT", "DTFT"],
             "correct": 1},
        ],
    }

    # Match subject to bank using keyword search
    for key, questions in question_bank.items():
        if key in subject_lower:
            return questions

    # Generic fallback with varied correct indices for any unknown subject
    topics = [
        ("fundamental concept", ["Core definition", "Peripheral overview", "Unrelated theory", "Historical background"], 0),
        ("primary algorithm or method", ["Iterative approach", "Primary specialised method", "Random heuristic", "Generic strategy"], 1),
        ("key formula or theorem", ["Approximate rule", "Unrelated law", "The main theorem", "Historical conjecture"], 2),
        ("practical application", ["Laboratory test", "Documentation step", "Research proposal", "Real-world implementation"], 3),
        ("relationship to other subjects", ["Interdisciplinary connections", "Isolated specialisation", "Contradicts other fields", "Has no relation"], 0),
    ]
    return [
        {
            "question": f"Which best describes the {topic} of {subject_name}?",
            "options": options,
            "correct": correct
        }
        for topic, options, correct in topics
    ]


# ==================== EXISTING AI FUNCTIONS ====================

def get_recommendations(user_id, db_path=None):
    """Return personalized recommendations using Grok LLM."""
    scores = _get_user_scores(user_id, db_path)
    scores_data = [{"subject": row["subject_name"], "score": row["score"]} for row in scores]
    user_info = _get_user_info(user_id, db_path)

    # Construct prompt
    scores_text = ""
    for item in scores_data:
        level = _classify_score(item["score"])
        scores_text += f"  - {item['subject']}: {item['score']}/100 ({level})\n"
    if not scores_text:
        scores_text = "  No quizzes attempted yet.\n"

    system_msg = "You are a helpful AI learning advisor. Always respond with valid JSON only."
    user_msg = f"""Analyze the following student profile and quiz performance, then provide personalized recommendations.

Student: {user_info.get('name', 'Student')}, {user_info.get('branch', 'Engineering')}, Sem {user_info.get('semester', 1)}
Scores:
{scores_text}

Return JSON format:
{{
  "overall_advice": "Brief assessment",
  "subjects": {{
    "<SubjectName>": {{
      "level": "weak|intermediate|strong",
      "score": <int>,
      "advice": "Specific advice",
      "study_tips": ["tip1", "tip2"],
      "recommended_topics": ["topic1", "topic2"]
    }}
  }}
}}
"""
    messages = [
        {"role": "system", "content": system_msg},
        {"role": "user", "content": user_msg}
    ]

    grok_response = _call_grok_api(messages)

    # Restore/Fill scores from actual data to ensure accuracy
    if grok_response and "subjects" in grok_response:
        for row in scores:
            sub = row["subject_name"]
            if sub in grok_response["subjects"]:
                grok_response["subjects"][sub]["score"] = row["score"]
                grok_response["subjects"][sub]["level"] = _classify_score(row["score"])

    if not grok_response:
        # Build a complete local recommendation from actual DB scores
        grok_response = _build_local_recommendations(scores_data, user_info)

    return grok_response


def _build_local_recommendations(scores_data, user_info):
    """Build meaningful recommendations purely from quiz scores, without needing the API."""
    if not scores_data:
        return {
            "overall_advice": (
                f"Welcome, {user_info.get('name', 'Student')}! You haven't attempted any quizzes yet. "
                "Head to your Dashboard, pick a subject and take a quiz to unlock personalised recommendations."
            ),
            "subjects": {}
        }

    weak    = [s for s in scores_data if s["score"] < WEAK_THRESHOLD]
    mid     = [s for s in scores_data if WEAK_THRESHOLD <= s["score"] <= INTERMEDIATE_THRESHOLD]
    strong  = [s for s in scores_data if s["score"] > INTERMEDIATE_THRESHOLD]
    avg     = sum(s["score"] for s in scores_data) // len(scores_data)

    if avg >= 70:
        overall = (f"Great work, {user_info.get('name', 'Student')}! Your average score is {avg}/100. "
                   "You're performing well. Focus on advanced topics and challenging problems to master these subjects.")
    elif avg >= 40:
        overall = (f"Good effort, {user_info.get('name', 'Student')}! Your average score is {avg}/100. "
                   "You have a solid base — strengthen the weak areas below to reach the next level.")
    else:
        overall = (f"Keep going, {user_info.get('name', 'Student')}! Your average score is {avg}/100. "
                   "Don't be discouraged — review the fundamentals for each subject and re-attempt the quizzes.")

    advice_map = {
        "weak": {
            "advice": "Your score indicates gaps in the fundamentals. Start from scratch — read the textbook chapter-by-chapter before attempting problems.",
            "study_tips": [
                "Watch NPTEL lectures to build a conceptual foundation",
                "Solve previous year university exam questions",
                "Make concise notes summarising key definitions and formulas",
                "Revisit this quiz after 3-4 days of focused study",
            ],
        },
        "intermediate": {
            "advice": "Good understanding of the basics. You need to deepen your problem-solving skills and cover edge cases.",
            "study_tips": [
                "Practice GATE-level questions for this subject on GeeksforGeeks",
                "Attempt mock tests under timed conditions",
                "Connect theory to real-world applications — look for case studies",
                "Form or join a study group to discuss difficult topics",
            ],
        },
        "strong": {
            "advice": "Excellent command of this subject! Take on advanced challenges and help peers — teaching accelerates mastery.",
            "study_tips": [
                "Explore research papers and advanced textbooks on this topic",
                "Work on a mini-project applying concepts from this subject",
                "Attempt competitive programming or domain-specific challenges",
                "Prepare to teach this subject — mentor juniors or write blog posts",
            ],
        },
    }

    subjects_out = {}
    for item in scores_data:
        sub   = item["subject"]
        score = item["score"]
        level = _classify_score(score)
        base  = advice_map[level]
        # Generate some subject-specific focus topics based on the name
        topic_hints = _get_focus_topics(sub, level)
        subjects_out[sub] = {
            "level": level,
            "score": score,
            "advice": base["advice"],
            "study_tips": base["study_tips"],
            "recommended_topics": topic_hints,
        }

    return {"overall_advice": overall, "subjects": subjects_out}


def _get_focus_topics(subject_name, level):
    """Return subject-specific focus topics based on subject name and performance level."""
    sub = subject_name.lower()
    topic_map = {
        "data structures": {
            "weak":         ["Arrays & Strings", "Linked Lists", "Stack & Queue basics"],
            "intermediate": ["Trees & Graphs", "Hashing", "Sorting algorithms"],
            "strong":       ["Advanced graph algorithms", "Segment trees", "Trie & Suffix structures"],
        },
        "operating systems": {
            "weak":         ["Process vs Thread", "CPU scheduling basics", "Memory management overview"],
            "intermediate": ["Deadlock detection & prevention", "Virtual memory & paging", "File system internals"],
            "strong":       ["Linux kernel internals", "Concurrency & synchronisation", "Distributed OS concepts"],
        },
        "database": {
            "weak":         ["ER diagrams", "Basic SQL (SELECT, INSERT, UPDATE)", "Primary & Foreign keys"],
            "intermediate": ["Normalisation (1NF–BCNF)", "Transactions & ACID", "Indexing strategies"],
            "strong":       ["Query optimisation", "NoSQL databases", "Distributed database design"],
        },
        "machine learning": {
            "weak":         ["Supervised vs Unsupervised learning", "Linear Regression basics", "Data pre-processing"],
            "intermediate": ["Decision Trees & Random Forests", "Cross-validation & Bias-Variance tradeoff", "Feature engineering"],
            "strong":       ["Deep Learning architectures", "Hyperparameter tuning", "Model deployment & MLOps"],
        },
        "computer networks": {
            "weak":         ["OSI & TCP/IP models", "IP addressing & subnetting", "Basic protocols (HTTP, DNS)"],
            "intermediate": ["TCP vs UDP", "Routing algorithms", "Network security basics"],
            "strong":       ["Software-Defined Networking", "Network performance analysis", "Wireless & mobile networks"],
        },
        "software engineering": {
            "weak":         ["SDLC phases", "Requirements gathering", "Basic testing concepts"],
            "intermediate": ["Design patterns", "UML diagrams", "Agile & Scrum"],
            "strong":       ["DevOps & CI/CD pipelines", "Microservices architecture", "Software metrics & quality"],
        },
        "thermodynamics": {
            "weak":         ["Laws of thermodynamics", "System & surroundings", "Work and heat"],
            "intermediate": ["Carnot cycle", "Entropy calculations", "Gas power cycles"],
            "strong":       ["Irreversibility & availability", "Psychrometrics", "Refrigeration cycles"],
        },
        "signals": {
            "weak":         ["Continuous vs Discrete signals", "Basic Fourier series", "System properties"],
            "intermediate": ["Fourier & Laplace transforms", "Convolution", "Z-Transform"],
            "strong":       ["DSP filter design", "Sampling theorem & reconstruction", "Multirate signal processing"],
        },
    }
    for key, levels in topic_map.items():
        if key in sub:
            return levels.get(level, ["Fundamentals", "Core algorithms", "Advanced applications"])
    # Generic fallback
    generic = {
        "weak":         ["Subject fundamentals", "Core definitions", "Basic problem-solving"],
        "intermediate": ["Intermediate concepts", "Practice problems", "Application areas"],
        "strong":       ["Advanced topics", "Research applications", "Cross-domain connections"],
    }
    return generic[level]


def get_ai_resources(subject_name, branch, semester):
    """Fetch curated resources for a subject from Grok LLM.
    Resources are generated as in-app content — NO external redirects to Google/YouTube."""
    system_msg = """You are an academic resource curator for Indian engineering students.
Return ONLY valid JSON. DO NOT redirect to Google or YouTube search pages.
Provide DIRECT links to specific, real educational resources (NPTEL, GeeksforGeeks, Tutorialspoint, MIT OCW, Coursera courses, specific YouTube video links)."""
    user_msg = f"""Provide high-quality educational resources for the subject '{subject_name}'
suitable for a {branch} student in Semester {semester}.

Return JSON format:
{{
  "notes": [
    {{ "title": "Specific Resource Title", "url": "https://direct-link-to-resource.com/page", "description": "Brief description of what the student will learn" }}
  ],
  "videos": [
    {{ "title": "Specific Video/Lecture Title", "url": "https://direct-link-to-video.com/watch", "description": "Brief description of the lecture content" }}
  ],
  "summary": "A 2-3 sentence overview of {subject_name} and its importance in {branch}"
}}

Rules:
- Provide at least 3 notes and 3 videos.
- Use DIRECT links to specific pages/videos (e.g., specific NPTEL lecture, specific GFG article, specific YouTube video).
- DO NOT use Google search URLs or YouTube search URLs.
- Prefer Indian educational platforms: NPTEL, GeeksforGeeks, Tutorialspoint.
- Include at least one NPTEL resource if available for this subject.
- Resources must be relevant to {subject_name} as taught in Indian engineering curriculum.
"""
    messages = [
        {"role": "system", "content": system_msg},
        {"role": "user", "content": user_msg}
    ]

    response = _call_grok_api(messages, max_tokens=2500)

    # ----------------------- Post-process for safety & direct links -----------------------
    def _is_direct_link(url: str) -> bool:
        if not isinstance(url, str) or not url.startswith("http"):
            return False
        lowered = url.lower()
        # Disallow search/result pages
        blocked_keywords = ["google.com/search", "youtube.com/results", "search_query=", "youtube.com/@", "/search?"]
        if any(k in lowered for k in blocked_keywords):
            return False
        # For YouTube insist on direct video
        if "youtube.com" in lowered and "watch?v=" not in lowered and "youtu.be/" not in lowered:
            return False
        return True

    def _fallback_resources():
        return {
            "notes": [
                {"title": f"{subject_name} - NPTEL Course", "url": "https://nptel.ac.in/", "description": f"Search for {subject_name} on NPTEL for comprehensive video lectures by IIT/IISc professors."},
                {"title": f"{subject_name} - GeeksforGeeks", "url": "https://www.geeksforgeeks.org/", "description": f"Explore {subject_name} articles, tutorials, and practice problems."},
                {"title": f"{subject_name} - Tutorialspoint", "url": "https://www.tutorialspoint.com/", "description": f"Read concise notes and examples for {subject_name}."},
            ],
            "videos": [
                {"title": f"{subject_name} - NPTEL Lecture Playlist", "url": "https://nptel.ac.in/", "description": f"Watch NPTEL video lectures on {subject_name} by top professors."},
                {"title": f"{subject_name} - GFG YouTube", "url": "https://www.youtube.com/c/GeeksforGeeksVideos", "description": f"Curated {subject_name} video explanations."}
            ],
            "summary": f"{subject_name} is a core subject in {branch}. AI-generated resources are temporarily unavailable; curated academic links are provided instead."
        }

    if not response or not isinstance(response, dict):
        return _fallback_resources()

    # Clean and keep only direct links
    cleaned = {
        "notes": [],
        "videos": [],
        "summary": response.get("summary", f"Resources for {subject_name}")
    }

    for item in response.get("notes", []) or []:
        url = item.get("url")
        if _is_direct_link(url):
            cleaned["notes"].append(item)

    for item in response.get("videos", []) or []:
        url = item.get("url")
        if _is_direct_link(url):
            cleaned["videos"].append(item)

    # Ensure minimum viable results; fallback fills gaps
    if len(cleaned["notes"]) < 3 or len(cleaned["videos"]) < 1:
        fallback = _fallback_resources()
        if len(cleaned["notes"]) < 3:
            cleaned["notes"].extend(fallback["notes"][len(cleaned["notes"]):])
        if len(cleaned["videos"]) < 1:
            cleaned["videos"].extend(fallback["videos"])
        if not cleaned.get("summary"):
            cleaned["summary"] = fallback["summary"]

    return cleaned


# ==================== CHATBOT ====================

def _find_relevant_notes(user_id, query, db_path=None):
    """Retrieve any personal study notes of the user that match the query words."""
    try:
        import db_manager
        notes = db_manager.get_notes_for_user(user_id)
        q_words = [w.lower() for w in query.split() if len(w) > 3]
        matched = []
        for n in notes:
            text = f"{n.get('title', '')} {n.get('subject', '')} {n.get('content', '')}".lower()
            if any(w in text for w in q_words):
                matched.append(n)
        return matched[:2]
    except Exception:
        return []


def chat_with_ai(user_id, user_message, history=None, db_path=None, return_mode=False):
    """
    Main chatbot entry point.
    Tries Grok API with full user context. Falls back to smart local responder.
    Grounds answers in student's notes and syllabus performance.
    history = list of {role: 'user'|'assistant', content: str}
    """
    if history is None:
        history = []

    user_info = _get_user_info(user_id, db_path)
    scores    = _get_user_scores(user_id, db_path)

    name   = user_info.get("name", "Student")
    branch = user_info.get("branch", "Engineering")
    sem    = user_info.get("semester", 1)

    scores_lines = "\n".join(
        f"  - {r['subject_name']}: {r['score']}/100 ({_classify_score(r['score'])})"
        for r in scores
    ) or "  No quizzes attempted yet."

    roadmap = _get_fallback_roadmap(branch)
    roadmap_text = "\n".join(f"  {item}" for item in roadmap)

    # Grounding: retrieve any user notes matching the question
    relevant_notes = _find_relevant_notes(user_id, user_message, db_path)
    notes_context = ""
    if relevant_notes:
        notes_lines = []
        for n in relevant_notes:
            notes_lines.append(f"  [Note: {n.get('title')} - {n.get('subject')}]: {n.get('content', '')[:250]}")
        notes_context = "\nStudent's Saved Study Notes:\n" + "\n".join(notes_lines) + "\n"

    system_msg = f"""You are LearnBot, an intelligent AI study assistant built into the LearningAI platform.

Student Profile:
  Name: {name}
  Branch: {branch}
  Current Semester: {sem}

Quiz Performance:
{scores_lines}
{notes_context}
Career Roadmap for {branch}:
{roadmap_text}

Your role:
- Help the student with homework and concept explanations
- Give personalised career and study advice based on their scores
- If the student has saved notes matching their question, reference them
- Explain topics related to their branch and semester
- Motivate and guide the student
- Answer general engineering/science questions clearly
- Keep responses concise (3-5 sentences) unless a detailed explanation is requested
- Use the roadmap above when answering career questions

Always respond in a friendly, encouraging, academic tone."""

    messages = [{"role": "system", "content": system_msg}]
    for turn in (history[-6:] if len(history) > 6 else history):
        role    = turn.get("role", "user")
        content = turn.get("content", "")
        if role in ("user", "assistant") and content:
            messages.append({"role": role, "content": content})
    messages.append({"role": "user", "content": user_message})

    api_key, endpoint, model, provider = _get_ai_config()
    if api_key:
        headers = {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}
        payload = {"model": model, "messages": messages, "temperature": 0.75, "max_tokens": 600}
        try:
            response = requests.post(endpoint, headers=headers, json=payload, timeout=30)
            if response.ok:
                ans = response.json()["choices"][0]["message"]["content"].strip()
                tag = "groq" if provider == "GroqCloud" else "grok"
                return (ans, tag) if return_mode else ans
            else:
                print(f"[{provider} API] HTTP {response.status_code}")
        except Exception as e:
            print(f"[{provider} API] Error: {e}")

    # Fallback to verified local educational engine
    fallback_reply = _local_chat_fallback(user_message, user_info, list(scores), roadmap)
    if relevant_notes:
        note_ref = f"📌 *From your notes on {relevant_notes[0].get('title')} ({relevant_notes[0].get('subject')}):*\n> \"{relevant_notes[0].get('content')[:180]}...\"\n\n"
        fallback_reply = note_ref + fallback_reply

    return (fallback_reply, "offline_engine") if return_mode else fallback_reply


def _detect_branch_from_message(msg):
    """Detect a branch name from a chat message. Returns a branch string or None."""
    msg = msg.lower()
    # Ordered by specificity (longer/more specific matches first)
    branch_keywords = [
        (["artificial intelligence", "ai engineer", "ai/ml", "aiml", " ai ", "machine learning engineer"], "artificial intelligence"),
        (["data science", "data scientist", "data analyst", "data engineer"], "data science"),
        (["information technology", " it ", "information tech"], "information technology"),
        (["computer science", "cse", "cs engineer", "software engineer", "software dev"], "computer science"),
        (["mechanical engineer", "mechanical", " mech "], "mechanical"),
        (["electrical engineer", "electrical", "eee"], "electrical"),
        (["electronics", "ece", "communication engineer"], "electronics"),
        (["civil engineer", "civil"], "civil"),
    ]
    for keywords, branch in branch_keywords:
        if any(kw in msg for kw in keywords):
            return branch
    return None


def _local_chat_fallback(message, user_info, scores, roadmap):
    """Smart keyword-based local chatbot that works without the API."""
    msg    = message.lower().strip()
    name   = user_info.get("name", "Student")
    branch = user_info.get("branch", "Engineering")
    sem    = user_info.get("semester", 1)

    if any(w in msg for w in ["hello", "hi", "hey", "good morning", "good evening"]):
        return (f"Hey {name}! I'm LearnBot, your AI study assistant. "
                f"You're studying {branch}, Semester {sem}. Ask me anything about "
                "your studies, career path, homework, or quiz performance!")

    if any(w in msg for w in ["roadmap", "career", "future", "path", "plan", "after graduation", "placement"]):
        # Check if user asked about a specific branch — if so, use that roadmap
        asked_branch = _detect_branch_from_message(msg)
        if asked_branch:
            target_roadmap = _get_fallback_roadmap(asked_branch)
            display_branch = asked_branch.title()
        else:
            target_roadmap = roadmap
            display_branch = branch
        items = "\n".join(f"\u2022 {item}" for item in target_roadmap)
        return (f"Here's the career roadmap for **{display_branch}**:\n\n{items}\n\n"
                f"You're in Semester {sem} now. Focus on mastering the fundamentals "
                "and pick a specialisation from Semester 5 onwards.")

    if any(w in msg for w in ["score", "performance", "result", "quiz", "marks", "how am i doing"]):
        if not scores:
            return (f"You haven't attempted any quizzes yet, {name}! "
                    "Go to your Dashboard and pick a subject to take a quiz.")
        lines = [f"\u2022 **{r['subject_name']}**: {r['score']}/100 ({_classify_score(r['score'])})" for r in scores]
        avg   = sum(r["score"] for r in scores) // len(scores)
        tip   = ("Keep pushing to advanced topics!" if avg >= 70
                 else "Strengthen your weak subjects with daily practice." if avg >= 40
                 else "Review fundamentals and re-attempt the quizzes.")
        return f"Your quiz performance:\n\n" + "\n".join(lines) + f"\n\n**Average: {avg}/100** \u2014 {tip}"

    if any(w in msg for w in ["study", "tips", "how to study", "improve", "prepare"]):
        weak = [r["subject_name"] for r in scores if r["score"] < WEAK_THRESHOLD]
        focus = f"Focus extra attention on: **{', '.join(weak)}**.\n\n" if weak else ""
        return (focus +
                "Study tips:\n"
                "\u2022 Use the Pomodoro technique \u2014 25 min focus, 5 min break\n"
                "\u2022 Watch NPTEL lectures for conceptual clarity\n"
                "\u2022 Solve 5 practice questions per topic every day\n"
                "\u2022 Review notes before sleeping \u2014 memory consolidates overnight\n"
                "\u2022 Test yourself actively \u2014 don't just re-read")

    if any(w in msg for w in ["data structure", "linked list", "stack", "queue", "tree", "graph", "bst", "sorting"]):
        return ("**Data Structures quick reference:**\n"
                "\u2022 Array: O(1) access, fixed size\n"
                "\u2022 Linked List: O(n) search, O(1) insert at head\n"
                "\u2022 Stack (LIFO): function calls, undo operations\n"
                "\u2022 Queue (FIFO): BFS, scheduling\n"
                "\u2022 BST: O(log n) avg search; in-order = sorted output\n"
                "\u2022 Graph: DFS uses stack, BFS uses queue\n\n"
                "Which concept would you like me to explain in depth?")

    if any(w in msg for w in ["operating system", "process", "thread", "deadlock", "paging", "semaphore", "scheduling"]):
        return ("**Operating Systems essentials:**\n"
                "\u2022 Process vs Thread: Process = own memory; Thread = shared memory\n"
                "\u2022 SJF minimises average wait time\n"
                "\u2022 Deadlock: Mutual Exclusion + Hold & Wait + No Preemption + Circular Wait\n"
                "\u2022 Paging eliminates external fragmentation\n"
                "\u2022 Semaphore: wait() decrements, signal() increments\n\n"
                "Ask me about any specific OS concept!")

    if any(w in msg for w in ["database", "sql", "query", "join", "normalisation", "acid", "transaction"]):
        return ("**Database Management essentials:**\n"
                "\u2022 ACID: Atomicity, Consistency, Isolation, Durability\n"
                "\u2022 2NF: no partial dependencies; 3NF: no transitive dependencies\n"
                "\u2022 INNER JOIN = matching rows; LEFT JOIN = all left rows\n"
                "\u2022 Index speeds up SELECT but slows INSERT/UPDATE\n"
                "\u2022 ORDER: SELECT \u2192 FROM \u2192 WHERE \u2192 GROUP BY \u2192 HAVING \u2192 ORDER BY\n\n"
                "What DB topic do you need help with?")

    if any(w in msg for w in ["machine learning", "neural network", "deep learning", "overfitting", "regression", "classification", "model"]):
        return ("**Machine Learning essentials:**\n"
                "\u2022 Supervised: Labelled data \u2014 Classification or Regression\n"
                "\u2022 Unsupervised: Unlabelled \u2014 Clustering, PCA\n"
                "\u2022 Overfitting: fix with regularisation, dropout, more data\n"
                "\u2022 MSE for regression; Cross-entropy for classification\n"
                "\u2022 Use F1-Score on imbalanced datasets, not accuracy\n\n"
                "Which ML topic do you want a deeper dive on?")

    if any(w in msg for w in ["python", "code", "programming", "java", "c++", "function", "syntax", "debug", "error"]):
        return (f"Happy to help with code, {name}!\n\n"
                "For the best help, tell me:\n"
                "\u2022 What language are you using?\n"
                "\u2022 What are you trying to do?\n"
                "\u2022 What error or output are you getting?\n\n"
                "Paste your code or describe the problem and I'll walk you through it!")

    if any(w in msg for w in ["motivation", "stressed", "tired", "give up", "hard", "difficult", "frustrated", "can't"]):
        return (f"Engineering is tough \u2014 and that's completely normal, {name}. "
                "Every expert was once a beginner.\n\n"
                "\u2022 Take a 10-minute break and come back fresh\n"
                "\u2022 Start with just ONE small concept \u2014 momentum builds\n"
                "\u2022 Your scores show you're already making progress\n"
                "\u2022 Remember why you started this journey\n\n"
                "You've got this. What subject shall we tackle together? \U0001f680")

    if any(w in msg for w in ["homework", "assignment", "explain", "what is", "how does", "difference between", "define"]):
        return (f"I'd love to help with that, {name}!\n\n"
                "Tell me:\n"
                "1. Which subject is this for?\n"
                "2. What's the specific concept or question?\n\n"
                "The more specific you are, the better I can explain it!")

    return (f"Great question, {name}! I can help you with:\n"
            "\u2022 \U0001f5fa\ufe0f **Career roadmap** \u2014 'What is my career roadmap?'\n"
            "\u2022 \U0001f4ca **Quiz performance** \u2014 'How am I doing?'\n"
            "\u2022 \U0001f4da **Study tips** \u2014 'Give me study tips'\n"
            "\u2022 \U0001f4bb **Subject help** \u2014 DS, OS, DBMS, ML and more\n"
            "\u2022 \U0001f4dd **Homework** \u2014 describe your question\n\n"
            "What would you like to explore?")
