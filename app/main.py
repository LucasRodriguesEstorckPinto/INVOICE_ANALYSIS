import re
import io
from collections import defaultdict
from pathlib import Path
from fastapi import FastAPI, UploadFile, File, Request
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates
from fastapi.staticfiles import StaticFiles
from pypdf import PdfReader

app = FastAPI()

# Configuração de caminhos absolutos (Essencial para rodar na nuvem da Vercel)
BASE_DIR = Path(__file__).resolve().parent.parent

app.mount("/static", StaticFiles(directory=str(BASE_DIR / "static")), name="static")
templates = Jinja2Templates(directory=str(BASE_DIR / "templates"))

def extrair_faturamento(pdf_bytes: bytes) -> dict:
    reader = PdfReader(io.BytesIO(pdf_bytes))
    texto_completo = ""
    
    for page in reader.pages:
        texto_completo += page.extract_text() + "\n"
        
    soma_por_medico = defaultdict(float)
    
    # Remove quebras de linha e pipes para tratar a tabela de forma linear
    texto_flat = re.sub(r'\s+', ' ', texto_completo.replace('|', ''))
    chunks = re.split(r'Total\s+da\s+[gq]u[ií]a', texto_flat, flags=re.IGNORECASE)
    
    # Regex SUPER restrita: exige que o número decimal seja seguido obrigatoriamente 
    # por um dos identificadores de prestador da clínica (ignorando maiúsculas/minúsculas)
    padrao_valores = re.compile(r'(\d{1,5})[,\.](\d{2})\s*\+?\s*(?i)(mery|manu|sl|s|st|c|m)\b')
    
    for chunk in chunks[1:]:
        # Analisa apenas os primeiros 100 caracteres após a palavra "Total da guia"
        janela = chunk[:100]
        
        # Encontra o primeiro padrão que dê "match" exato (Número + Sigla do médico)
        match = padrao_valores.search(janela)
        
        if match:
            inteiro = match.group(1)
            decimal = match.group(2)
            medico_raw = match.group(3).lower()
            
            valor = float(f"{inteiro}.{decimal}")
            
            # Padroniza as assinaturas manuais em nomenclaturas uniformes
            if medico_raw in ['c']: 
                medico_limpo = 'C'
            elif medico_raw in ['mery', 'm']: 
                medico_limpo = 'Mery'
            elif medico_raw in ['manu']: 
                medico_limpo = 'Manu'
            elif medico_raw in ['sl', 's']: 
                medico_limpo = 'Sl'
            elif medico_raw in ['st']: 
                medico_limpo = 'St'
            else: 
                medico_limpo = 'Outros'
            
            soma_por_medico[medico_limpo] += valor
            
    # Retorna o dicionário arredondado (2 casas decimais) e ordenado do maior para o menor
    resultados_finais = {k: round(v, 2) for k, v in soma_por_medico.items()}
    return dict(sorted(resultados_finais.items(), key=lambda item: item[1], reverse=True))

@app.get("/", response_class=HTMLResponse)
async def read_root(request: Request):
    return templates.TemplateResponse(
        request=request, 
        name="index.html"
    )

@app.post("/api/upload")
async def upload_pdf(file: UploadFile = File(...)):
    if not file.filename.endswith('.pdf'):
        return {"error": "O arquivo deve ser um PDF."}
    
    conteudo = await file.read()
    resultados = extrair_faturamento(conteudo)
    
    return {"data": resultados}