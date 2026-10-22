# backend/video_catalog.py
"""
Curated verified educational video catalog for engineering students.
Provides real YouTube embed IDs, verified durations, and channels for
core computer science and engineering disciplines.
"""

from typing import List, Dict, Any, Optional

VERIFIED_VIDEOS: List[Dict[str, Any]] = [
    {
        "youtube_id": "0IAPZzGSbME",
        "title": "Introduction to Algorithms & Complexity Analysis",
        "subject": "Data Structures & Algorithms",
        "channel": "Abdul Bari",
        "duration": "14:52",
        "description": "Fundamental introduction to algorithm design, time complexity Big-O notation, and asymptotic bounds."
    },
    {
        "youtube_id": "RBSGKlAvoiM",
        "title": "Data Structures Easy to Advanced Course — Full Tutorial",
        "subject": "Data Structures & Algorithms",
        "channel": "freeCodeCamp.org",
        "duration": "8:03:13",
        "description": "Comprehensive visual guide to arrays, linked lists, binary search trees, hash tables, heaps, and graphs."
    },
    {
        "youtube_id": "xLetJpcjHS0",
        "title": "Data Structures Full Course for Engineering Students",
        "subject": "Data Structures & Algorithms",
        "channel": "Gate Smashers",
        "duration": "32:10",
        "description": "High-yield engineering exam revision covering stacks, queues, trees, and graph traversal algorithms."
    },
    {
        "youtube_id": "vBURTt97EkA",
        "title": "Introduction to Operating Systems & Kernels",
        "subject": "Operating Systems",
        "channel": "Gate Smashers",
        "duration": "11:24",
        "description": "Overview of OS architecture, system calls, process management, and kernel vs user mode transitions."
    },
    {
        "youtube_id": "26QPDBe-NB8",
        "title": "Process Management, Threads & Concurrency",
        "subject": "Operating Systems",
        "channel": "Neso Academy",
        "duration": "18:40",
        "description": "Deep dive into process control blocks (PCB), CPU scheduling criteria, and context switching mechanics."
    },
    {
        "youtube_id": "mXw9ruZaxzQ",
        "title": "Operating Systems Crash Course & Memory Management",
        "subject": "Operating Systems",
        "channel": "freeCodeCamp.org",
        "duration": "2:26:40",
        "description": "Covers virtual memory, paging, page replacement algorithms, TLB translation, and file system layouts."
    },
    {
        "youtube_id": "kBdlM6hNDAE",
        "title": "Database Management System (DBMS) Full Architecture",
        "subject": "Database Management Systems",
        "channel": "Gate Smashers",
        "duration": "14:15",
        "description": "3-tier database architecture, schemas, instances, data independence, and relational model fundamentals."
    },
    {
        "youtube_id": "ztHopE5Wnpc",
        "title": "Database Design & Relational Normalization (1NF to BCNF)",
        "subject": "Database Management Systems",
        "channel": "freeCodeCamp.org",
        "duration": "8:07:22",
        "description": "In-depth guide to relational database design, entity relationship diagrams (ERD), functional dependencies, and normal forms."
    },
    {
        "youtube_id": "HXV3zeRR3h4",
        "title": "SQL Tutorial for Beginners — Full Course",
        "subject": "Database Management Systems",
        "channel": "Edureka",
        "duration": "4:18:20",
        "description": "Master SQL queries, joins, aggregates, subqueries, indexing, and transaction management (ACID properties)."
    },
    {
        "youtube_id": "IPvYjXCsTg8",
        "title": "Computer Networks — Architecture & OSI 7-Layer Model",
        "subject": "Computer Networks",
        "channel": "Gate Smashers",
        "duration": "12:05",
        "description": "Clear explanation of network protocols, packet switching vs circuit switching, and the OSI vs TCP/IP reference models."
    },
    {
        "youtube_id": "qiQR5rTSshw",
        "title": "Computer Networking Complete Course for Beginners",
        "subject": "Computer Networks",
        "channel": "NetworkChuck",
        "duration": "1:35:10",
        "description": "Hands-on breakdown of IP addressing, subnetting, routers, switches, DHCP, DNS, and HTTP/HTTPS headers."
    },
    {
        "youtube_id": "vv4y_uOneC0",
        "title": "TCP vs UDP & Transport Layer Flow Control",
        "subject": "Computer Networks",
        "channel": "Neso Academy",
        "duration": "16:22",
        "description": "3-way handshake, sequence numbers, sliding window protocol, congestion control, and socket programming."
    },
    {
        "youtube_id": "WUvTyaaNkzM",
        "title": "Essence of Calculus — Visual Intuition",
        "subject": "Engineering Mathematics",
        "channel": "3Blue1Brown",
        "duration": "17:04",
        "description": "Brilliant geometric intuition for limits, derivatives, integrals, and the fundamental theorem of calculus."
    },
    {
        "youtube_id": "fNk_zzaMoSs",
        "title": "Essence of Linear Algebra — Vectors, Matrices & Eigenvalues",
        "subject": "Engineering Mathematics",
        "channel": "3Blue1Brown",
        "duration": "11:58",
        "description": "Geometric understanding of linear transformations, dot products, cross products, determinants, and eigenvectors."
    },
    {
        "youtube_id": "wGLQP9TDXx8",
        "title": "Discrete Mathematics & Graph Theory Fundamentals",
        "subject": "Engineering Mathematics",
        "channel": "Gate Smashers",
        "duration": "19:45",
        "description": "Set theory, relations, propositional logic, recurrence relations, and Eulerian/Hamiltonian graph properties."
    },
    {
        "youtube_id": "aircAruvnKk",
        "title": "Neural Networks & Deep Learning Explained",
        "subject": "Artificial Intelligence & ML",
        "channel": "3Blue1Brown",
        "duration": "19:12",
        "description": "Visual explanation of artificial neurons, activation functions, weights, biases, and gradient descent backpropagation."
    },
    {
        "youtube_id": "jGwO_Ej3308",
        "title": "Machine Learning Fundamentals with Andrew Ng",
        "subject": "Artificial Intelligence & ML",
        "channel": "DeepLearning.AI",
        "duration": "22:30",
        "description": "Supervised vs unsupervised learning, linear regression cost functions, and model evaluation metrics."
    },
    {
        "youtube_id": "_uQrJ0TkZlc",
        "title": "Python Programming for Engineering Applications",
        "subject": "Programming & Software Engineering",
        "channel": "Programming with Mosh",
        "duration": "1:00:15",
        "description": "Essential Python syntax, data structures, object-oriented programming, and file handling for engineers."
    }
]


def get_all_videos(subject: Optional[str] = None, search: Optional[str] = None) -> List[Dict[str, Any]]:
    """Filter videos by subject or keyword."""
    results = VERIFIED_VIDEOS
    if subject:
        norm_subj = subject.strip().lower()
        results = [v for v in results if norm_subj in v["subject"].lower() or norm_subj in v["title"].lower()]
    if search:
        norm_q = search.strip().lower()
        results = [
            v for v in results
            if norm_q in v["title"].lower()
            or norm_q in v["description"].lower()
            or norm_q in v["subject"].lower()
            or norm_q in v["channel"].lower()
        ]
    return results


def get_all_subject_names() -> List[str]:
    """Return distinct subject categories in catalog."""
    seen = set()
    subjects = []
    for v in VERIFIED_VIDEOS:
        s = v["subject"]
        if s not in seen:
            seen.add(s)
            subjects.append(s)
    return subjects
