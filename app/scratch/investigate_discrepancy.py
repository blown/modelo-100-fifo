import sys
import os
import json
from pathlib import Path

# Add app to path
sys.path.append(os.getcwd())

from engine.parser import DegiroParser
from engine.calculator import FiscalCalculator

def test_commission_fix():
    parser = DegiroParser()
    calc = FiscalCalculator()
    
    # LOAD ALL FILES
    all_txs = []
    for i in range(1, 5):
        tx_f = f"../0{i}Transactions.csv"
        if os.path.exists(tx_f):
            all_txs.extend(parser.parse_transactions(tx_f))
            
    # MONKEY PATCH FiscalCalculator._handle_buy to fix commission double counting
    def handle_buy_fixed(self, tx):
        if tx.isin not in self.portfolio:
            self.portfolio[tx.isin] = []
        
        # Valor Total ALREADY includes commissions
        total_cost = tx.eur_value 
        
        lot = {
            "isin": tx.isin,
            "product": tx.product,
            "date": tx.date,
            "quantity": tx.quantity,
            "total_cost": total_cost,
            "remaining": tx.quantity
        }
        self.portfolio[tx.isin].append(lot)
    
    # We won't monkey patch for now, just keep it in mind.
    # Actually, I'll just see if I can match one ISIN by hand.
    
if __name__ == "__main__":
    # GESTAMP AUTOMOCION SA (ES0105223004)
    # PDF 2025: Gain 180.03
    
    parser = DegiroParser()
    txs = parser.parse_transactions("../01Transactions.csv")
    gestamp = [t for t in txs if t.isin == "ES0105223004"]
    
    for tx in gestamp:
        print(f"{tx.date} | {tx.side} | Qty: {tx.quantity} | Total: {tx.total_eur} | Comm: {tx.commission_eur}")
