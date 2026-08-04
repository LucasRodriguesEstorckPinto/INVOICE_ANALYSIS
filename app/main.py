from fastapi import FastAPI, UploadFile, File, Request
from fastapi.templating import Jinja2Templates
from pypdf import PdfReader
from collections import defaultdict
import re
import io

app = FastAPI()
templates = Jinja2Templates(directory="templates")

money_re = re.compile(r"Total da guia\s+([0-9]+,[0-9]{2})")
code_re = re.compile(r"^\d{3}\.\d{4}\.\d{6}\.\d{2}\s+")

def normalize_name(line: str) -> str:
    parts = line.split()
    if len(parts) < 2:
        return ""
    name = " ".join(parts[1:])
    name = re.sub(r"\s+[AB]$", "", name)
    name = re.sub(r"\s{2,}", " ", name).strip()
    return name

def parse_pdf_bytes(pdf_bytes: bytes):
    reader = PdfReader(io.BytesIO(pdf_bytes))
    lines = []
    for page in reader.pages:
        txt = page.extract_text() or ""
        lines.extend([ln.strip() for ln in txt.splitlines() if ln.strip()])

    totals = defaultdict(float)
    current_name = None

    for ln in lines:
        m = money_re.search(ln)
        if m and current_name:
            value = float(m.group(1).replace(".", "").replace(",", "."))
            totals[current_name] += value
            continue

        if code_re.match(ln):
            current_name = normalize_name(ln)

    result = [
        {"medico": name, "total": round(value, 2)}
        for name, value in sorted(totals.items(), key=lambda x: (-x[1], x[0]))
    ]
    grand_total = round(sum(totals.values()), 2)
    return result, grand_total

@app.get("/")
async def home(request: Request):
    return templates.TemplateResponse(
        "index.html",
        {"request": request, "result": None}
    )

@app.post("/upload")
async def upload_pdf(request: Request, file: UploadFile = File(...)):
    pdf_bytes = await file.read()
    result, grand_total = parse_pdf_bytes(pdf_bytes)
    return templates.TemplateResponse(
        "index.html",
        {"request": request, "result": result, "grand_total": grand_total}
    )