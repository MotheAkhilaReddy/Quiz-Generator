from fastapi import FastAPI, Request, Form, UploadFile, File
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from fastapi.staticfiles import StaticFiles
from dotenv import load_dotenv
import google.generativeai as genai
import os, json
import sqlite3
from PIL import Image
import io

load_dotenv()

genai.configure(api_key=os.getenv("GEMINI_API_KEY"))
model = genai.GenerativeModel("gemini-flash-latest")

app = FastAPI()
templates = Jinja2Templates(directory="templates")
app.mount("/static", StaticFiles(directory="static"), name="static")

conn = sqlite3.connect("users.db", check_same_thread=False)
cursor = conn.cursor()

cursor.execute("""
CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    username TEXT UNIQUE,
    password TEXT
)
""")
conn.commit()

@app.get("/")
def root():
    return RedirectResponse("/login")

@app.get("/signup", response_class=HTMLResponse)
def signup_page(request: Request):
    return templates.TemplateResponse("signup.html", {"request": request})

@app.post("/signup")
def signup(request: Request, username: str = Form(...), password: str = Form(...)):
    try:
        cursor.execute(
            "INSERT INTO users (username, password) VALUES (?, ?)",
            (username, password)
        )
        conn.commit()
        return RedirectResponse("/login", status_code=303)
    except:
        return templates.TemplateResponse(
            "signup.html",
            {"request": request, "error": "User already exists"}
        )

@app.get("/login", response_class=HTMLResponse)
def login_page(request: Request):
    return templates.TemplateResponse("login.html", {"request": request})

@app.post("/login")
def login(request: Request, username: str = Form(...), password: str = Form(...)):
    cursor.execute(
        "SELECT * FROM users WHERE username=? AND password=?",
        (username, password)
    )
    user = cursor.fetchone()

    if user:
        return RedirectResponse("/quiz", status_code=303)
    else:
        return templates.TemplateResponse(
            "login.html",
            {"request": request, "error": "Invalid username or password"}
        )

QUIZ_STORE = []

# @app.get("/quiz", response_class=HTMLResponse)
# def quiz_home(request: Request):
#     return templates.TemplateResponse("index.html", {"request": request, "quiz": None})

# ===========================
# EXISTING FEATURE (TOPIC QUIZ)
# ===========================
@app.get("/quiz", response_class=HTMLResponse)
def quiz_dashboard(request: Request):
    return templates.TemplateResponse("dashboard.html", {"request": request})

@app.get("/topic", response_class=HTMLResponse)
def topic_page(request: Request):
    return templates.TemplateResponse("topic.html", {"request": request})

@app.get("/image", response_class=HTMLResponse)
def image_page(request: Request):
    return templates.TemplateResponse("image.html", {"request": request})


@app.get("/link", response_class=HTMLResponse)
def link_page(request: Request):
    return templates.TemplateResponse("link.html", {"request": request})

@app.post("/generate_quiz", response_class=HTMLResponse)
def generate_quiz(request: Request, topic: str = Form(...)):

    prompt = f"""
Generate 10 MCQs on "{topic}".

Rules:
- ONLY JSON
- No markdown
- DO NOT number the questions
- Options must include A, B, C, D
- Answer must exactly match one option

Format:
[
  {{
    "question": "What is ...?",
    "options": ["A. ...", "B. ...", "C. ...", "D. ..."],
    "answer": "A. ..."
  }}
]
"""

    try:
        response = model.generate_content(prompt)
        raw = response.text.strip()

        start = raw.find("[")
        end = raw.rfind("]") + 1
        quiz = json.loads(raw[start:end])

        QUIZ_STORE.clear()
        QUIZ_STORE.extend(quiz)

        return RedirectResponse("/show_quiz", status_code=303)


    except Exception as e:
        print("GEN ERROR:", e)
        return RedirectResponse("/topic", status_code=303)


# =====================================================
# 🆕 NEW FEATURE — IMAGE BASED QUIZ GENERATION
# =====================================================

# @app.get("/quiz", response_class=HTMLResponse)
# def quiz_dashboard(request: Request):
#     return templates.TemplateResponse("dashboard.html", {"request": request})


@app.post("/generate_quiz_image", response_class=HTMLResponse)
async def generate_quiz_image(request: Request, file: UploadFile = File(...)):

    try:
        image_bytes = await file.read()
        image = Image.open(io.BytesIO(image_bytes))

        prompt = """
Generate 10 MCQs based ONLY on the given image.

Rules:
- ONLY JSON
- No explanation
- No image description
- Each question must have A,B,C,D options
- Answer must match exactly

Format:
[
  {
    "question": "...",
    "options": ["A. ...", "B. ...", "C. ...", "D. ..."],
    "answer": "A. ..."
  }
]
"""

        response = model.generate_content([prompt, image])
        raw = response.text.strip()

        start = raw.find("[")
        end = raw.rfind("]") + 1
        quiz = json.loads(raw[start:end])

        QUIZ_STORE.clear()
        QUIZ_STORE.extend(quiz)

        return RedirectResponse("/show_quiz", status_code=303)


    except Exception as e:
        print("IMAGE ERROR:", e)
        return RedirectResponse("/image", status_code=303)

    

# @app.get("/quiz", response_class=HTMLResponse)
# def quiz_dashboard(request: Request):
#     return templates.TemplateResponse("dashboard.html", {"request": request})


@app.post("/generate_quiz_link", response_class=HTMLResponse)
async def generate_quiz_link(request: Request, link: str = Form(...)):
    
    prompt = f"""
Read the content from this webpage URL and generate 10 MCQs.

URL: {link}

Rules:
- ONLY JSON
- No explanation
- Questions must come from the webpage content
- Include A,B,C,D options

Format:
[
  {{
    "question": "...",
    "options": ["A. ...", "B. ...", "C. ...", "D. ..."],
    "answer": "A. ..."
  }}
]
"""

    try:
        response = model.generate_content(prompt)
        raw = response.text.strip()

        start = raw.find("[")
        end = raw.rfind("]") + 1
        quiz = json.loads(raw[start:end])

        QUIZ_STORE.clear()
        QUIZ_STORE.extend(quiz)

        return RedirectResponse("/show_quiz", status_code=303)

    except Exception as e:
        print("LINK ERROR:", e)
        return RedirectResponse("/link", status_code=303)


# ===========================
# SUBMIT QUIZ
# ===========================
@app.get("/show_quiz", response_class=HTMLResponse)
def show_quiz(request: Request):
    return templates.TemplateResponse(
        "quiz_page.html",
        {"request": request, "quiz": QUIZ_STORE}
    )

@app.post("/submit_quiz", response_class=HTMLResponse)
async def submit_quiz(request: Request):
    form = await request.form()
    score = 0
    results = []

    for i, q in enumerate(QUIZ_STORE):
        user_ans = form.get(f"q{i}")
        correct_ans = q["answer"]

        is_correct = user_ans == correct_ans
        if is_correct:
            score += 1

        results.append({
            "question": q["question"],
            "user": user_ans,
            "correct": correct_ans,
            "status": is_correct
        })

    return templates.TemplateResponse(
        "result.html",
        {
            "request": request,
            "score": score,
            "total": len(QUIZ_STORE),
            "results": results
        }
    )
