"""
CV screening. Reads the text of PDF and Word CVs and scores each one against
the job it was sent to. Everything runs on our own server: no CV leaves it.

The score out of 100 has four parts:
    Wording    45   how close the CV's words are to the job description,
                    measured against the other CVs for the same job
    Skills     30   share of the skills named in the job that the CV shows
    Experience 15   years of work found in the CV against the years asked for
    Education  10   highest qualification found against the one asked for

The score learns from the poster's choices: once some applicants are
shortlisted or turned down, the wording of shortlisted CVs pulls the match
towards them and the wording of turned down CVs pushes it away.
"""
import math
import re
import zipfile
from collections import Counter
from datetime import date
from io import BytesIO
from xml.etree import ElementTree

WEIGHTS = {"wording": 45, "skills": 30, "experience": 15, "education": 10}
MAX_TEXT = 60000

STOPWORDS = set("""
a about above after again against all also am an and any are as at be because been before being below between both but by can
could did do does doing down during each few for from further had has have having he her here hers herself him himself his how
i if in into is it its itself just me more most my myself no nor not now of off on once only or other our ours ourselves out over
own same she should so some such than that the their theirs them themselves then there these they this those through to too under
until up very was we were what when where which while who whom why will with would you your yours yourself yourselves
able ability apply applicant applicants candidate candidates job role position work working team company good strong excellent
must required requirements require requires responsibilities responsible duties including include within per years year experience
etc using use new well across based key make ensure provide support ideal looking join us our please send cv resume email
""".split())

# Skills we look for by name. Words in the job's own description that look like
# skills (tools, short capital terms) are added for each job.
SKILLS = """
accounting auditing bookkeeping budgeting payroll taxation ifrs quickbooks tally sage excel word powerpoint
financial analysis financial reporting procurement supply chain logistics inventory warehousing customs clearing
sales marketing digital marketing social media seo branding customer service negotiation business development
project management agile scrum risk management compliance monitoring evaluation research data analysis statistics
python java javascript typescript php django flask react angular vue node sql postgresql mysql mongodb flutter dart
kotlin swift android ios html css linux networking cybersecurity cloud aws azure docker git devops machine learning
graphic design photoshop illustrator autocad revit civil engineering structural design surveying construction
electrical engineering mechanical engineering maintenance plumbing welding quality control safety
nursing midwifery pharmacy laboratory clinical patient care public health medicine surgery
teaching curriculum lesson planning classroom management tutoring training facilitation
law legal drafting litigation contracts conveyancing human resources recruitment administration secretarial
driving driving licence hospitality catering cooking front office housekeeping tour guiding
agriculture agronomy livestock veterinary horticulture
communication leadership teamwork problem solving time management report writing presentation
english swahili kiswahili arabic french turkish
""".split()

MULTI_SKILLS = [
    "financial analysis", "financial reporting", "supply chain", "customs clearing", "digital marketing", "social media",
    "customer service", "business development", "project management", "risk management", "monitoring evaluation",
    "data analysis", "machine learning", "graphic design", "civil engineering", "structural design", "electrical engineering",
    "mechanical engineering", "quality control", "patient care", "public health", "lesson planning", "classroom management",
    "human resources", "driving licence", "front office", "tour guiding", "problem solving", "time management", "report writing",
]
SINGLE_SKILLS = {s for s in SKILLS} - {w for phrase in MULTI_SKILLS for w in phrase.split()}

EDUCATION = [
    (5, "Doctorate", r"\b(phd|ph\.d|doctorate|doctor of philosophy)\b"),
    (4, "Master's degree", r"\b(master'?s?|msc|m\.sc|mba|ma\b|m\.a\b|llm|mph)\b"),
    (3, "Bachelor's degree", r"\b(bachelor'?s?|bsc|b\.sc|ba\b|b\.a\b|bcom|b\.com|llb|beng|b\.eng|bed|b\.ed|degree)\b"),
    (2, "Diploma", r"\b(diploma|advanced diploma)\b"),
    (1, "Certificate", r"\b(certificate|acsee|csee|form (four|six))\b"),
]


# ─────────────────────────────────────────────────────────────
# READING FILES
# ─────────────────────────────────────────────────────────────
def read_text(handle, name):
    """Plain text from a PDF or DOCX file. Returns an empty string when the file has no readable text."""
    data = handle.read()
    lower = name.lower()
    try:
        if lower.endswith(".pdf") or data[:5] == b"%PDF-":
            from pypdf import PdfReader

            reader = PdfReader(BytesIO(data))
            text = "\n".join((page.extract_text() or "") for page in reader.pages[:12])
        elif lower.endswith(".docx") or data[:2] == b"PK":
            with zipfile.ZipFile(BytesIO(data)) as zf:
                xml = zf.read("word/document.xml")
            root = ElementTree.fromstring(xml)
            ns = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
            paragraphs = []
            for p in root.iter(f"{ns}p"):
                paragraphs.append("".join(t.text or "" for t in p.iter(f"{ns}t")))
            text = "\n".join(paragraphs)
        else:
            text = ""
    except Exception:
        text = ""
    return re.sub(r"[ \t]+", " ", text)[:MAX_TEXT]


def is_docx(data):
    try:
        with zipfile.ZipFile(BytesIO(data)) as zf:
            return "word/document.xml" in zf.namelist()
    except zipfile.BadZipFile:
        return False


# ─────────────────────────────────────────────────────────────
# WORDS
# ─────────────────────────────────────────────────────────────
def words(text):
    tokens = re.findall(r"[a-z][a-z0-9+#.]*[a-z0-9+#]|[a-z]", text.lower())
    return [t for t in tokens if t not in STOPWORDS and len(t) > 1]


def stem(word):
    for suffix in ("ing", "ers", "er", "ies", "es", "s", "ed", "ly"):
        if len(word) > len(suffix) + 3 and word.endswith(suffix):
            return word[: -len(suffix)]
    return word


def term_counts(text):
    tokens = [stem(w) for w in words(text)]
    pairs = [f"{a}_{b}" for a, b in zip(tokens, tokens[1:])]
    return Counter(tokens + pairs)


def tfidf(counts, idf):
    total = sum(counts.values()) or 1
    return {t: (c / total) * idf.get(t, 1.0) for t, c in counts.items()}


def cosine(a, b):
    common = set(a) & set(b)
    dot = sum(a[t] * b[t] for t in common)
    na = math.sqrt(sum(v * v for v in a.values()))
    nb = math.sqrt(sum(v * v for v in b.values()))
    return dot / (na * nb) if na and nb else 0.0


# ─────────────────────────────────────────────────────────────
# WHAT THE JOB ASKS FOR
# ─────────────────────────────────────────────────────────────
def job_skills(job_text):
    low = " " + job_text.lower() + " "
    found = [s for s in MULTI_SKILLS if f" {s} " in low or s.replace(" ", "-") in low]
    tokens = set(re.findall(r"[a-z][a-z0-9+#.]*", low))
    found += sorted(s for s in SINGLE_SKILLS if s in tokens and s not in " ".join(found))
    # Tool names and short capital terms written in the job, such as SAP, AutoCAD or CPA.
    for term in re.findall(r"\b([A-Z][A-Za-z0-9+#]{1,14})\b", job_text):
        t = term.lower()
        if (term.isupper() and len(term) >= 2) or re.search(r"[A-Z].*[A-Z]", term[1:]):
            if t not in STOPWORDS and t not in found:
                found.append(t)
    return found[:30]


def years_asked(job_text):
    match = re.search(r"(\d{1,2})\s*\+?\s*(?:or more\s*)?years?", job_text.lower())
    return int(match.group(1)) if match else 0


def education_level(text):
    low = text.lower()
    for level, label, pattern in EDUCATION:
        if re.search(pattern, low):
            return level, label
    return 0, ""


def years_of_experience(cv_text):
    """Adds up date ranges such as 2016 - 2020 or Mar 2019 to present, or takes '5 years of experience' when written."""
    low = cv_text.lower()
    stated = [int(n) for n in re.findall(r"(\d{1,2})\s*\+?\s*years?\s+(?:of\s+)?(?:work\s+|working\s+|professional\s+)?experience", low)]
    now = date.today().year
    spans = []
    for start, end in re.findall(r"((?:19|20)\d{2})\s*(?:-|to|until|\u2013|\u2014)\s*((?:19|20)\d{2}|present|current|date|now)", low):
        s = int(start)
        e = now if not end[0].isdigit() else int(end)
        if 1970 <= s <= e <= now + 1 and e - s <= 45:
            spans.append((s, e))
    spans.sort()
    total, cur_s, cur_e = 0, None, None
    for s, e in spans:
        if cur_e is None or s > cur_e:
            if cur_e is not None:
                total += cur_e - cur_s
            cur_s, cur_e = s, e
        else:
            cur_e = max(cur_e, e)
    if cur_e is not None:
        total += cur_e - cur_s
    return max([total] + stated)


# ─────────────────────────────────────────────────────────────
# SCORING ALL APPLICANTS FOR ONE JOB
# ─────────────────────────────────────────────────────────────
def score_job(job, applications):
    """
    Scores every application with readable text. Returns {application_id: (score, detail)}.
    `applications` are JobApplication objects with cv_text, note and status.
    """
    job_text = f"{job.title}. {job.title}. {job.description}"
    skills = job_skills(job_text)
    need_years = years_asked(job.description)
    need_level, need_label = education_level(job.description)

    docs = {a.pk: term_counts(f"{a.cv_text}\n{a.note}") for a in applications}
    job_counts = term_counts(job_text)
    n = len(docs) + 1
    df = Counter()
    for counts in list(docs.values()) + [job_counts]:
        df.update(set(counts))
    idf = {t: math.log((n + 1) / (c + 1)) + 1 for t, c in df.items()}
    vectors = {pk: tfidf(c, idf) for pk, c in docs.items()}
    query = tfidf(job_counts, idf)

    # Learning from the poster's choices (Rocchio relevance feedback).
    liked = [vectors[a.pk] for a in applications if a.status in ("shortlisted", "interview", "offered", "hired")]
    disliked = [vectors[a.pk] for a in applications if a.status == "not_selected"]
    learned = bool(liked or disliked)
    if learned:
        merged = Counter(query)
        for group, weight in ((liked, 0.75), (disliked, -0.25)):
            for vec in group:
                for t, v in vec.items():
                    merged[t] += weight * v / len(group)
        query = {t: v for t, v in merged.items() if v > 0}

    raw = {pk: cosine(vec, query) for pk, vec in vectors.items()}
    top = max(raw.values(), default=0) or 1

    results = {}
    for a in applications:
        text = f"{a.cv_text}\n{a.note}"
        low = " " + re.sub(r"[^a-z0-9+#]+", " ", text.lower()) + " "
        matched = [s for s in skills if f" {s} " in low or f" {stem(s)} " in low]
        missing = [s for s in skills if s not in matched]
        years = years_of_experience(text)
        level, label = education_level(text)

        wording = min(1.0, 0.35 + 0.65 * (raw[a.pk] / top)) if raw[a.pk] > 0 else 0.0
        skill_part = len(matched) / len(skills) if skills else wording
        exp_part = min(1.0, years / need_years) if need_years else min(1.0, years / 3)
        edu_part = (1.0 if level >= need_level else level / need_level) if need_level else (min(1.0, level / 3) if level else 0.5)
        if not a.cv_text.strip():
            # No CV text to read: only the note counts, so the score stays modest.
            wording, exp_part, edu_part = wording * 0.5, exp_part * 0.5, edu_part * 0.5

        score = round(WEIGHTS["wording"] * wording + WEIGHTS["skills"] * skill_part + WEIGHTS["experience"] * exp_part + WEIGHTS["education"] * edu_part)
        results[a.pk] = (max(0, min(100, score)), {
            "parts": {"wording": round(WEIGHTS["wording"] * wording), "skills": round(WEIGHTS["skills"] * skill_part),
                      "experience": round(WEIGHTS["experience"] * exp_part), "education": round(WEIGHTS["education"] * edu_part)},
            "matched": matched[:12], "missing": missing[:12], "years": years, "years_asked": need_years,
            "education": label, "education_asked": need_label, "learned": learned, "read": bool(a.cv_text.strip()),
        })
    return results


def stars(score):
    return 0 if score is None else max(1, min(5, round(score / 20 + 0.01)))
