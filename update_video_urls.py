# update_video_urls.py
# Script to update resources.json with actual embeddable YouTube video URLs

import json
import os

BASE_DIR = os.path.dirname(__file__)
RESOURCES_PATH = os.path.join(BASE_DIR, "data", "resources.json")

# Curated YouTube video IDs for common engineering subjects
# These are popular educational videos for each topic
VIDEO_MAP = {
    # Core CS/IT Subjects
    "Engineering Mathematics-I": "LwCRRUa8yTU",  # Engineering Mathematics
    "Engineering Physics": "ZM8ECpBuQYE",  # Engineering Physics
    "Engineering Chemistry": "bka20Q9TN6M",  # Engineering Chemistry
    "Communication Skills": "HAnw168huqA",  # Communication Skills
    "Environmental Science": "OfV3VzpPMGI",  # Environmental Science
    "Engineering Graphics": "1Cov2R0L3JY",  # Engineering Graphics
    "Programming Fundamentals": "zOjov-2OZ0E",  # C Programming Full Course
    "Data Structures": "8hly31xKli0",  # Data Structures Full Course
    "Algorithms": "0IAPZzGSbME",  # Algorithms Course
    "Operating Systems": "vBURTt3pGJ8",  # Operating Systems Course
    "DBMS": "kBdlM6hNDAE",  # DBMS Complete Course
    "Computer Networks": "VwN91x5i25g",  # Computer Networks Course
    "Software Engineering": "uJpQlyT-Rzs",  # Software Engineering
    "Web Technologies": "G3e-cpL7ofc",  # HTML CSS JS
    "AI Basics": "JMUxmLyrhSk",  # AI Full Course
    "Cloud Computing": "M988_fsOSWo",  # Cloud Computing
    "Machine Learning": "i_LwzRVP7bg",  # Machine Learning Course
    "Compiler Design": "Qkwj65l_96I",  # Compiler Design
    
    # Information Technology
    "IT Fundamentals": "0J-4Ks8SPPA",  # IT Fundamentals
    "Networking": "qiQR5rTSshw",  # Networking Course
    "Database Systems": "kBdlM6hNDAE",  # Database Systems
    "Web Programming": "pQN-pnXPaVg",  # Web Development
    "Cyber Security Basics": "inWWhr5tnEA",  # Cyber Security
    "Scripting Languages": "rfscVS0vtbw",  # Python Course
    "E-Commerce": "dOUlpBjpNBs",  # E-Commerce
    "Mobile Computing": "fis26HvvDII",  # Mobile Computing
    "Data Mining": "qZjZX-4zLoM",  # Data Mining
    "Cloud Architecture": "M988_fsOSWo",  # Cloud Architecture
    
    # AI/ML Subjects
    "Python Programming": "rfscVS0vtbw",  # Python Full Course
    "Statistics & Probability": "xxpc-HPKN28",  # Statistics
    "Linear Algebra": "JnTa9XtvmfI",  # Linear Algebra
    "Deep Learning": "VyWAvY2CF9c",  # Deep Learning
    "Neural Networks": "aircAruvnKk",  # Neural Networks
    "NLP": "X2vAabgKiuM",  # NLP Course
    "Computer Vision": "-4E2-0sxVUM",  # Computer Vision
    "Reinforcement Learning": "Mut_u40Sqz4",  # Reinforcement Learning
    
    # Data Science
    "Data Analytics": "r-uOLxNrNk8",  # Data Analytics
    "Big Data": "yZvFH7B6gKI",  # Big Data
    "Data Visualization": "3RoSVWf3tdk",  # Data Visualization
    "Statistical Modeling": "xxpc-HPKN28",  # Statistics
    "Predictive Analytics": "JcI5Vnw0b2c",  # Predictive Analytics
    
    # Web Development
    "HTML/CSS Basics": "G3e-cpL7ofc",  # HTML CSS JS
    "JavaScript Fundamentals": "PkZNo7MFNFg",  # JavaScript Course
    "Frontend Frameworks": "w7ejDZ8SWv8",  # React JS
    "Backend Development": "f2EqECiTBL8",  # Node.js
    "Full Stack Projects": "nu_pCVPKzTk",  # Full Stack
    "React JS": "w7ejDZ8SWv8",  # React
    "Node.js": "f2EqECiTBL8",  # Node.js
    "APIs & REST": "GZvSYJDk-us",  # REST API
    
    # Cyber Security
    "Network Security": "hXSFdwIOfnE",  # Network Security
    "Ethical Hacking": "3Kq1MIfTWCE",  # Ethical Hacking
    "Cryptography": "jhXCTbFnK8o",  # Cryptography
    "Penetration Testing": "3Kq1MIfTWCE",  # Penetration Testing
    "Security Protocols": "0TLDTodL7Lc",  # Security Protocols
    "Malware Analysis": "EtLlNQ0X-LM",  # Malware Analysis
    
    # Cloud & DevOps
    "Cloud Fundamentals": "M988_fsOSWo",  # Cloud Computing
    "AWS": "k1RI5locZE4",  # AWS Full Course
    "Docker": "fqMOX6JJhGo",  # Docker
    "Kubernetes": "X48VuDVv0do",  # Kubernetes
    "CI/CD Pipelines": "scEDHsr3APg",  # CI/CD
    "Infrastructure as Code": "l5k1ai_GBDE",  # Terraform
    "DevOps Practices": "j5Zsa_eOXeY",  # DevOps
    
    # Mechanical Engineering
    "Engineering Mechanics": "b1t41Q3xRM8",  # Engineering Mechanics
    "Thermodynamics": "fDLCF1atUBE",  # Thermodynamics
    "Fluid Mechanics": "PXbYRD6kes0",  # Fluid Mechanics
    "Manufacturing Processes": "m8fUk3RlY0Y",  # Manufacturing
    "Machine Design": "5mMNkqfXhwE",  # Machine Design
    "Heat Transfer": "qPi8tOcK7Gs",  # Heat Transfer
    "CAD/CAM": "xJF0kAkU19g",  # CAD/CAM
    "Automobile Engineering": "fRBpZ0cSCLI",  # Automobile
    "Robotics": "1I7K7J8bhf8",  # Robotics
    "Material Science": "kG4y0Bd5OxE",  # Materials
    
    # Electrical Engineering
    "Circuit Theory": "7ukDKVHnac4",  # Circuit Theory
    "Electromagnetic Theory": "rtR_hMWGnXk",  # EM Theory
    "Power Systems": "RNsLC3UD_0A",  # Power Systems
    "Control Systems": "oBc_BHxw78s",  # Control Systems
    "Electrical Machines": "zBQ_Xkl87wM",  # Electrical Machines
    "Power Electronics": "NBD_bUTzLaA",  # Power Electronics
    "Signals & Systems": "s8rsR_TStaA",  # Signals
    "Microprocessors": "Ed8RxNFJOMk",  # Microprocessors
    
    # Electronics & Communication
    "Analog Electronics": "ZKl8u_vx5Po",  # Analog Electronics
    "Digital Electronics": "M0mx8S05v60",  # Digital Electronics
    "Communication Systems": "ek1kVd8WUi0",  # Communication
    "VLSI Design": "fVPXvX9XBp8",  # VLSI
    "Signal Processing": "hewTwm5P0Gg",  # Signal Processing
    "Antenna Theory": "uvr25Ml_ZLc",  # Antenna
    "Embedded Systems": "Lpk-z4XSXFM",  # Embedded Systems
    "IoT": "h0gWfVCSGQQ",  # IoT
    
    # Civil Engineering
    "Structural Analysis": "BUfZLnQHYv4",  # Structural Analysis
    "Concrete Technology": "pFJv3EL-Vn8",  # Concrete
    "Surveying": "jCmTqLWIl_c",  # Surveying
    "Soil Mechanics": "qxAqLq3yU8U",  # Soil Mechanics
    "Transportation Engineering": "XRWrH2jUJME",  # Transportation
    "Environmental Engineering": "6UTg-vGZlxs",  # Environmental
    "Building Materials": "KGrQHZCEfBQ",  # Building Materials
    "Construction Management": "BtlOsHhZQAo",  # Construction
    "Hydraulics": "OzwTHqeP8dY",  # Hydraulics
    
    # Chemical Engineering
    "Chemical Process Calculations": "RL-hZBpEEAU",  # Chemical Calculations
    "Reaction Engineering": "GcOQbEGHQco",  # Reaction Engineering
    "Mass Transfer": "L9DKA-lVYfs",  # Mass Transfer
    "Process Control": "vy7eDHCGZwA",  # Process Control
    "Plant Design": "5aqjz26Ck2Q",  # Plant Design
    "Polymer Engineering": "WZCLiQvPEps",  # Polymers
    
    # Biotechnology
    "Molecular Biology": "H-wBIpXNK18",  # Molecular Biology
    "Genetic Engineering": "l3J7S3xUcHw",  # Genetic Engineering
    "Bioprocess Engineering": "Q2iIiMzXCOU",  # Bioprocess
    "Bioinformatics": "hFrvSiZMUUc",  # Bioinformatics
    "Immunology": "GIJK3dwCWCw",  # Immunology
    "Biochemistry": "KlnGBTzz5Bk",  # Biochemistry
    
    # Aerospace Engineering
    "Aerodynamics": "P5D5N3H5bbs",  # Aerodynamics
    "Flight Mechanics": "L2WXlXLBQa0",  # Flight Mechanics
    "Propulsion": "h0xd-jUJwKU",  # Propulsion
    "Aircraft Structures": "INqcf6_nq6Y",  # Aircraft Structures
    "Space Mechanics": "brVpqbmLqhI",  # Space Mechanics
    
    # Instrumentation
    "Measurement Systems": "4C2K4cArQvY",  # Measurement
    "Industrial Instrumentation": "yiP0gDJKLdI",  # Instrumentation
    "Process Dynamics": "GS8TjxvIw7U",  # Process Dynamics
    "Sensors & Transducers": "TG7dxA1-4lE",  # Sensors
}

def update_resources():
    # Read current resources
    with open(RESOURCES_PATH, 'r', encoding='utf-8') as f:
        resources = json.load(f)
    
    updated_count = 0
    
    for resource in resources:
        subject = resource.get('subject', '')
        
        # Check if we have a curated video for this subject
        if subject in VIDEO_MAP:
            video_id = VIDEO_MAP[subject]
            resource['video_url'] = f"https://www.youtube.com/embed/{video_id}"
            updated_count += 1
        else:
            # For subjects not in our map, try to find a partial match
            for key, video_id in VIDEO_MAP.items():
                if key.lower() in subject.lower() or subject.lower() in key.lower():
                    resource['video_url'] = f"https://www.youtube.com/embed/{video_id}"
                    updated_count += 1
                    break
    
    # Write updated resources
    with open(RESOURCES_PATH, 'w', encoding='utf-8') as f:
        json.dump(resources, f, indent=2, ensure_ascii=False)
    
    print(f"Updated {updated_count} video URLs in resources.json")

if __name__ == "__main__":
    update_resources()
