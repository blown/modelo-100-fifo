import sys
import os
import json
from pathlib import Path

# Add app to path
sys.path.append(os.getcwd())

from engine.parser import DegiroParser
from engine.calculator import FiscalCalculator

def run_comparison():
    parser = DegiroParser()
    calc = FiscalCalculator()
    
    # Load all Golden Dataset files
    all_txs = []
    all_divs = []
    for i in range(1, 5):
        tx_f = f"../0{i}Transactions.csv"
        acc_f = f"../0{i}Account.csv"
        if os.path.exists(tx_f):
            all_txs.extend(parser.parse_transactions(tx_f))
        if os.path.exists(acc_f):
            all_divs.extend(parser.parse_account_movements(acc_f))
            
    calc.process_transactions(all_txs)
    
    # Load PDF extracted data
    with open("pdf_data_extracted.json", "r", encoding="utf-8") as f:
        pdf_data = json.load(f)
        
    differences = []
    
    for pdf_item in pdf_data:
        year = pdf_item['year']
        isin = pdf_item['isin']
        
        # Get engine results for this year/isin
        sales = calc.get_fiscal_results(year)
        engine_stats = next((s for s in sales if s['isin'] == isin), None)
        
        if not engine_stats:
            differences.append({
                "year": year,
                "isin": isin,
                "error": "Not found in engine results"
            })
            continue
            
        engine_gain = engine_stats['gain']
        engine_loss_imputable = engine_stats['loss_imputable']
        engine_loss_blocked = engine_stats['loss_blocked']
        engine_loss_unblocked = engine_stats['loss_unblocked']
        
        pdf_gain = pdf_item['gain'] / 100.0
        pdf_loss_imputable = pdf_item['loss_imputable'] / 100.0
        pdf_loss_blocked = pdf_item['loss_blocked'] / 100.0
        pdf_loss_unblocked = pdf_item['loss_unblocked'] / 100.0
        
        if abs(engine_gain - pdf_gain) > 1.0 or \
           abs(engine_loss_imputable - pdf_loss_imputable) > 1.0 or \
           abs(engine_loss_blocked - pdf_loss_blocked) > 1.0 or \
           abs(engine_loss_unblocked - pdf_loss_unblocked) > 1.0:
            differences.append({
                "year": year,
                "isin": isin,
                "product": pdf_item['product'],
                "pdf": {"gain": pdf_gain, "loss_imp": pdf_loss_imputable, "loss_unblocked": pdf_loss_unblocked, "loss_block": pdf_loss_blocked},
                "engine": {"gain": engine_gain, "loss_imp": engine_loss_imputable, "loss_unblocked": engine_loss_unblocked, "loss_block": engine_loss_blocked}
            })
            
    print(json.dumps(differences, indent=2))
    print(f"\nTotal discrepancies found: {len(differences)}")

if __name__ == "__main__":
    run_comparison()
