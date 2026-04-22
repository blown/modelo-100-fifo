import pypdf
import json
import re

def parse_pdf_report(pdf_path):
    reader = pypdf.PdfReader(pdf_path)
    text = ""
    for page in reader.pages:
        text += page.extract_text() + "\n"
    
    # Simple regex to find blocks of sales/gains 
    # Example table in Spanish: ISIN / Producto ... Ganancia
    # I'll look for lines with ISINs (starts with US, ES, GB, etc.)
    lines = text.split('\n')
    sales = []
    
    # Patterns for ISINs
    isin_pattern = re.compile(r'([A-Z]{2}[A-Z0-9]{9}\d)')
    
    for line in lines:
        if isin_pattern.search(line):
            # Extract numbers: quantity, cost, value, gain
            # This is heuristic based on common PDF layouts
            nums = re.findall(r'-?\d+[\.,]\d+', line)
            if len(nums) >= 3:
                sales.append({
                    "line": line.strip(),
                    "isin": isin_pattern.search(line).group(0),
                    "numbers": nums
                })
                
    return sales

if __name__ == "__main__":
    sales_info = parse_pdf_report("../InformePyG.pdf")
    with open("pdf_comparison.json", "w", encoding="utf-8") as f:
        json.dump(sales_info, f, indent=2, ensure_ascii=False)
    print(f"Extracted {len(sales_info)} sales lines from PDF.")
