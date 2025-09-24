# app.py
import os
import re
from flask import Flask, render_template, request, redirect, url_for, flash
from werkzeug.utils import secure_filename
import PyPDF2
import docx

app = Flask(__name__)
app.secret_key = 'your-secret-key-here'
app.config['UPLOAD_FOLDER'] = 'static/uploads'
app.config['MAX_CONTENT_LENGTH'] = 16 * 1024 * 1024  # 16MB max file size

# Allowed file extensions
ALLOWED_EXTENSIONS = {'pdf', 'docx', 'txt'}

# Keywords to check for in resumes
KEYWORDS = {
    'technical': ['python', 'java', 'javascript', 'sql', 'html', 'css', 'flask', 'django',
                  'react', 'node.js', 'git', 'docker', 'aws', 'linux', 'api', 'machine learning'],
    'soft_skills': ['communication', 'teamwork', 'leadership', 'problem solving', 'adaptability',
                    'creativity', 'time management', 'critical thinking'],
    'education': ['bachelor', 'master', 'phd', 'degree', 'diploma', 'certificate', 'gpa'],
    'experience': ['experience', 'internship', 'worked', 'developed', 'managed', 'led', 'created']
}


def allowed_file(filename):
    return '.' in filename and \
        filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS


def extract_text_from_pdf(file_path):
    text = ""
    try:
        with open(file_path, 'rb') as file:
            reader = PyPDF2.PdfReader(file)
            for page in reader.pages:
                text += page.extract_text()
    except Exception as e:
        print(f"Error reading PDF: {e}")
    return text


def extract_text_from_docx(file_path):
    text = ""
    try:
        doc = docx.Document(file_path)
        for paragraph in doc.paragraphs:
            text += paragraph.text + "\n"
    except Exception as e:
        print(f"Error reading DOCX: {e}")
    return text


def extract_text_from_txt(file_path):
    try:
        with open(file_path, 'r', encoding='utf-8', errors='ignore') as file:
            return file.read()
    except Exception as e:
        print(f"Error reading TXT: {e}")
        return ""


def calculate_ats_score(text, keyword_matches, contact_info, word_count):
    """
    Calculate ATS score based on multiple factors important for applicant tracking systems
    """
    score = 0
    max_score = 100
    breakdown = {}

    # 1. Keyword density and relevance (30 points)
    keyword_score = 0
    total_keywords = sum(len(keywords) for keywords in KEYWORDS.values())
    found_keywords = sum(len(matches) for matches in keyword_matches.values())

    if total_keywords > 0:
        keyword_density = found_keywords / total_keywords
        keyword_score = min(30, keyword_density * 30)

    breakdown['keywords'] = {
        'score': round(keyword_score, 1),
        'max': 30,
        'description': f'Found {found_keywords} relevant keywords out of {total_keywords} common ones'
    }
    score += keyword_score

    # 2. Contact information (15 points)
    contact_score = 0
    contact_items = 0

    if 'email' in contact_info:
        contact_items += 1
    if 'phone' in contact_info:
        contact_items += 1

    contact_score = (contact_items / 2) * 15
    breakdown['contact_info'] = {
        'score': round(contact_score, 1),
        'max': 15,
        'description': f'Found {contact_items} out of 2 key contact details (email, phone)'
    }
    score += contact_score

    # 3. Resume length and structure (20 points)
    length_score = 0
    if 300 <= word_count <= 800:  # Ideal resume length
        length_score = 20
    elif 200 <= word_count < 300 or 800 < word_count <= 1200:
        length_score = 15
    elif word_count < 200:
        length_score = max(5, (word_count / 200) * 10)  # Very short resumes get penalized
    else:  # Over 1200 words
        length_score = 10  # Too long

    breakdown['length'] = {
        'score': round(length_score, 1),
        'max': 20,
        'description': f'Resume length: {word_count} words (ideal: 300-800 words)'
    }
    score += length_score

    # 4. Section completeness (20 points)
    section_score = 0
    sections_found = 0

    # Check for common resume sections
    section_patterns = {
        'experience': r'(experience|work\s*history|employment)',
        'education': r'(education|academic|qualifications)',
        'skills': r'(skills|technical\s*skills|competencies)',
        'summary': r'(summary|objective|profile)'
    }

    for section, pattern in section_patterns.items():
        if re.search(pattern, text, re.IGNORECASE):
            sections_found += 1

    section_score = (sections_found / len(section_patterns)) * 20
    breakdown['sections'] = {
        'score': round(section_score, 1),
        'max': 20,
        'description': f'Found {sections_found} out of {len(section_patterns)} key resume sections'
    }
    score += section_score

    # 5. Action verbs and achievements (15 points)
    action_verbs = [
        'managed', 'developed', 'created', 'led', 'implemented', 'achieved',
        'improved', 'increased', 'reduced', 'optimized', 'solved', 'coordinated'
    ]

    action_verb_count = 0
    for verb in action_verbs:
        if re.search(r'\b' + re.escape(verb) + r'\b', text, re.IGNORECASE):
            action_verb_count += 1

    action_score = min(15, (action_verb_count / len(action_verbs)) * 15)
    breakdown['action_verbs'] = {
        'score': round(action_score, 1),
        'max': 15,
        'description': f'Used {action_verb_count} powerful action verbs out of {len(action_verbs)} common ones'
    }
    score += action_score

    # Ensure score doesn't exceed max
    final_score = min(round(score, 1), max_score)

    return final_score, breakdown


def analyze_resume(text):
    text_lower = text.lower()
    results = {
        'word_count': len(text.split()),
        'keyword_matches': {},
        'contact_info': {},
        'score': 0,
        'ats_score': 0,
        'ats_breakdown': {},
        'suggestions': []
    }

    # Check for keywords
    for category, keywords in KEYWORDS.items():
        matches = []
        for keyword in keywords:
            if re.search(r'\b' + re.escape(keyword) + r'\b', text_lower):
                matches.append(keyword)
        results['keyword_matches'][category] = matches

    # Extract contact information
    # Email
    email_match = re.search(r'\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Z|a-z]{2,}\b', text)
    if email_match:
        results['contact_info']['email'] = email_match.group(0)

    # Phone number (improved pattern)
    phone_patterns = [
        r'(\+\d{1,2}\s?)?(\(?\d{3}\)?[\s.-]?)?\d{3}[\s.-]?\d{4}',
        r'\(\d{3}\)\s?\d{3}[-.\s]?\d{4}',
        r'\d{3}[-.\s]?\d{3}[-.\s]?\d{4}'
    ]

    for pattern in phone_patterns:
        phone_match = re.search(pattern, text)
        if phone_match and len(
                phone_match.group(0).replace(' ', '').replace('-', '').replace('(', '').replace(')', '')) >= 10:
            results['contact_info']['phone'] = phone_match.group(0)
            break

    # Calculate basic score
    total_keywords = sum(len(keywords) for keywords in KEYWORDS.values())
    found_keywords = sum(len(matches) for matches in results['keyword_matches'].values())
    results['score'] = round((found_keywords / total_keywords) * 100, 1) if total_keywords > 0 else 0

    # Calculate ATS score
    results['ats_score'], results['ats_breakdown'] = calculate_ats_score(
        text, results['keyword_matches'], results['contact_info'], results['word_count']
    )

    # Generate suggestions based on ATS score breakdown
    if results['word_count'] < 200:
        results['suggestions'].append(
            "Your resume seems quite short. Consider adding more details about your skills and experiences.")
    elif results['word_count'] > 1200:
        results['suggestions'].append(
            "Your resume is quite long. Consider simplifying and focusing on most relevant information.")

    if not results['contact_info']:
        results['suggestions'].append(
            "No contact information found. Make sure to include your email and/or phone number.")

    if len(results['keyword_matches']['technical']) < 3:
        results['suggestions'].append("Consider adding more technical skills relevant to the job you're applying for.")

    # Additional ATS-specific suggestions
    if results['ats_breakdown'].get('sections', {}).get('score', 0) < 10:
        results['suggestions'].append(
            "Include standard resume sections like Experience, Education, Skills, and Summary.")

    if results['ats_breakdown'].get('action_verbs', {}).get('score', 0) < 5:
        results['suggestions'].append("Use more action verbs to describe your achievements and responsibilities.")

    return results


@app.route('/')
def index():
    return render_template('index.html')


@app.route('/upload', methods=['POST'])
def upload_file():
    if 'resume' not in request.files:
        flash('No file part')
        return redirect(request.url)

    file = request.files['resume']

    if file.filename == '':
        flash('No selected file')
        return redirect(request.url)

    if file and allowed_file(file.filename):
        filename = secure_filename(file.filename)
        filepath = os.path.join(app.config['UPLOAD_FOLDER'], filename)
        file.save(filepath)

        # Extract text based on file type
        if filename.endswith('.pdf'):
            text = extract_text_from_pdf(filepath)
        elif filename.endswith('.docx'):
            text = extract_text_from_docx(filepath)
        else:  # txt file
            text = extract_text_from_txt(filepath)

        # Analyze the resume
        analysis = analyze_resume(text)

        # Clean up the uploaded file
        os.remove(filepath)

        return render_template('index.html', analysis=analysis, text=text[:500] + "..." if len(text) > 500 else text)
    else:
        flash('Allowed file types are pdf, docx, txt')
        return redirect(request.url)


if __name__ == '__main__':
    if not os.path.exists(app.config['UPLOAD_FOLDER']):
        os.makedirs(app.config['UPLOAD_FOLDER'])
    app.run(debug=True)