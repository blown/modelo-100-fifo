import pypdf
import json
import re

def parse_pdf_report(pdf_path):
    reader = pypdf.PdfReader(pdf_path)
    text = ""
    for page in reader.pages:
        text += page.extract_text() + "\n"
    
    # Split by year (e.g. 2024, 2025)
    # The format seems to be: Year \n Type \n ISIN \n Product \n Numbers
    lines = [l.strip() for l in text.split('\n') if l.strip()]
    
    results = []
    i = 0
    while i < len(lines):
        if lines[i] in ["2024", "2025", "2026"]:
            year = int(lines[i])
            try:
                # Basic check for expected block
                if lines[i+1] == "STK":
                    isin = lines[i+2]
                    # Product name might be multiple lines
                    # We look for the first number starting with digit or minus
                    product_parts = []
                    j = i + 3
                    while j < len(lines) and not re.match(r'^-?\d+[\.,]\d+', lines[j]):
                        product_parts.append(lines[j])
                        j += 1
                    
                    product = " ".join(product_parts)
                    
                    # Next 4 lines or matches should be the 4 numeric values
                    nums = []
                    while j < len(lines) and len(nums) < 4:
                        if re.match(r'^-?\d+[\.,]\d+', lines[j]):
                            val = lines[j].replace('.', '').replace(',', '.')
                            nums.append(float(val))
                        j += 1
                    
                    if len(nums) == 4:
                        results.append({
                            "year": year,
                            "isin": isin,
                            "product": product,
                            "gain": nums[0],
                            "loss_imputable": nums[1],
                            "loss_unblocked": nums[2],
                            "loss_blocked": nums[3]
                        })
                    i = j - 1 # Skip to next block
            except Exception:
                pass
        i += 1
                
    return results

if __name__ == "__main__":
    sales_info = parse_pdf_report("../InformePyG.pdf")
    with open("pdf_data_extracted.json", "w", encoding="utf-8") as f:
        json.dump(sales_info, f, indent=2, ensure_ascii=False)
    print(f"Extracted {len(sales_info)} ISIN summaries from PDF.")
