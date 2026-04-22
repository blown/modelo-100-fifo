import os
import sys
from pathlib import Path

# Add project root to sys.path
root_path = Path(__file__).resolve().parent.parent
sys.path.append(str(root_path))

from engine.parser import DegiroParser
from engine.calculator import FiscalCalculator
from backend.pdf_generator import PDFGenerator

def test_pdf():
    parser = DegiroParser()
    calc = FiscalCalculator()
    
    all_txs = []
    all_divs = []
    
    # Load Golden Dataset files
    for i in range(1, 5):
        tx_f = f"../0{i}Transactions.csv"
        acc_f = f"../0{i}Account.csv"
        if os.path.exists(tx_f):
            all_txs.extend(parser.parse_transactions(tx_f))
        if os.path.exists(acc_f):
            all_divs.extend(parser.parse_account_movements(acc_f))
            
    calc.process_transactions(all_txs)
    
    for year in [2025, 2026]:
        sales = calc.get_fiscal_results(year)
        divs = [d for d in all_divs if d.date.year == year]
        
        report_data = {
            "year": year,
            "sales": sales,
            "dividends": divs,
            "total_gain": sum(s['gain'] for s in sales if not s['is_blocked']),
            "blocked_losses": sum(abs(s['gain']) for s in sales if s['is_blocked']),
            "total_withholding": sum(d.withholding_origin_eur + d.withholding_dest_eur for d in divs),
            "total_dividends_gross": sum(d.gross_eur for d in divs)
        }
        
        pdf_gen = PDFGenerator(template_dir="backend/templates")
        pdf_gen.generate_report(report_data, f"informe_fiscal_{year}.pdf")
        print(f"Generated informe_fiscal_{year}.pdf")

if __name__ == "__main__":
    test_pdf()
