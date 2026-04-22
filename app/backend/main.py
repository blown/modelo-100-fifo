from fastapi import FastAPI, UploadFile, File, Query
from fastapi.responses import FileResponse
from fastapi.middleware.cors import CORSMiddleware
from typing import List
import os
import shutil
from datetime import datetime
import sys
from pathlib import Path

# Add project root to sys.path for engine imports
root_path = Path(__file__).resolve().parent.parent
sys.path.append(str(root_path))

from engine.parser import DegiroParser
from engine.calculator import FiscalCalculator
from backend.pdf_generator import PDFGenerator

app = FastAPI(title="DeGiro Fiscal App API")

# Add CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Temporary storage for uploaded files
UPLOAD_DIR = "temp_uploads"
os.makedirs(UPLOAD_DIR, exist_ok=True)

# Global store (simplified for this app instance)
store = {
    "transactions": [],
    "dividends": []
}

import math

def clean_nans(obj):
    if isinstance(obj, list):
        return [clean_nans(x) for x in obj]
    elif isinstance(obj, dict):
        return {k: clean_nans(v) for k, v in obj.items()}
    
    # Handle numbers (both python float and numpy float)
    try:
        if math.isnan(obj) or math.isinf(obj):
            return 0.0
    except (TypeError, ValueError):
        pass
        
    return obj

from dataclasses import asdict, dataclass

# ... (clean_nans stays same)

@app.post("/upload")
async def upload_files(files: List[UploadFile] = File(...)):
    parser = DegiroParser()
    store["transactions"] = []
    store["dividends"] = []
    
    for file in files:
        file_path = os.path.join(UPLOAD_DIR, file.filename)
        with open(file_path, "wb") as buffer:
            shutil.copyfileobj(file.file, buffer)
        
        if "transactions" in file.filename.lower():
            store["transactions"].extend(parser.parse_transactions(file_path))
        elif "account" in file.filename.lower() or "cuenta" in file.filename.lower():
            store["dividends"].extend(parser.parse_account_movements(file_path))
            
    return {
        "transactions_parsed": len(store["transactions"]),
        "dividends_parsed": len(store["dividends"]),
        "message": "Archivos procesados correctamente"
    }

@app.get("/report/{year}")
async def get_report(year: int):
    calc = FiscalCalculator()
    calc.process_transactions(store["transactions"])
    
    sales = calc.get_fiscal_results(year)
    # Filter dividends for the same year and convert to dict
    divs = [asdict(d) for d in store["dividends"] if d.date.year == year]
    
    # Clean data for JSON serialization (FastAPI/Starlette)
    return clean_nans({
        "year": year,
        "sales": sales,
        "dividends": divs,
        "summary": {
            "total_gain": sum(s['gain'] for s in sales),
            "total_loss_imputable": sum(s['loss_imputable'] for s in sales),
            "total_loss_blocked": sum(s['loss_blocked'] for s in sales),
            "total_withholding": sum(d['withholding_origin_eur'] + d['withholding_dest_eur'] for d in divs),
            "total_dividends_gross": sum(d['gross_eur'] for d in divs)
        }
    })

@app.get("/export/pdf/{year}")
async def export_pdf(year: int):
    # Reuse report logic (already cleaned)
    report_data = await get_report(year)
    
    # Flatten summary for template
    template_data = {**report_data, **report_data['summary']}
    
    pdf_gen = PDFGenerator(template_dir=os.path.join(os.path.dirname(__file__), "templates"))
    output_pdf = os.path.join(UPLOAD_DIR, f"informe_fiscal_{year}.pdf")
    
    success = pdf_gen.generate_report(template_data, output_pdf)
    
    if success:
        return FileResponse(output_pdf, media_type="application/pdf", filename=f"informe_fiscal_{year}.pdf")
    return {"error": "Error generando PDF"}

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)
