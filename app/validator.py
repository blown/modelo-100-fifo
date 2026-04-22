import pandas as pd
import os
import sys
from engine.parser import DegiroParser
from engine.calculator import FiscalCalculator

TX_REF_FILE = '../Historico_Transacciones.xlsx'
DIV_REF_FILE = '../Historico_Dividendos.xlsx'

def validate():
    print("Starting Validation against Golden Dataset...")
    
    parser = DegiroParser()
    calc = FiscalCalculator()
    
    all_transactions = []
    all_dividends = []
    
    # Load all input CSVs
    data_dir = ".." # Files are in the parent directory of 'app'
    for i in range(1, 5):
        tx_file = os.path.join(data_dir, f"0{i}Transactions.csv")
        acc_file = os.path.join(data_dir, f"0{i}Account.csv")
        
        if os.path.exists(tx_file):
            print(f"Parsing {tx_file}...")
            all_transactions.extend(parser.parse_transactions(tx_file))
        
        if os.path.exists(acc_file):
            print(f"Parsing {acc_file}...")
            all_dividends.extend(parser.parse_account_movements(acc_file))

    # Run calculation
    calc.process_transactions(all_transactions)
    
    # Load Golden Dataset
    try:
        df_target_tx = pd.read_excel(TX_REF_FILE)
        df_target_div = pd.read_excel(DIV_REF_FILE)
    except Exception as e:
        print(f"Error loading golden dataset: {e}")
        return

    # Compare Transactions
    print("\n=== TRANSACTION COMPARISON ===")
    # Create a simplified DF from our calculated transactions for comparison
    our_txs = []
    for tx in all_transactions:
        our_txs.append({
            'ISIN': tx.isin,
            'Fecha': tx.date.date(),
            'Numero': tx.quantity,
            'Total': tx.total_eur,
            'Side': tx.side.value
        })
    df_ours = pd.DataFrame(our_txs)
    
    # Target simplified
    df_target_tx['Fecha_dt'] = pd.to_datetime(df_target_tx['Fecha']).dt.date
    target_simple = df_target_tx[['ISIN', 'Fecha_dt', 'Numero', 'Valor Total Transaccion en (€)', 'Compra/Venta (C-V)']].copy()
    target_simple.columns = ['ISIN', 'Fecha', 'Numero', 'Total', 'Side']
    
    print(f"Ours count: {len(df_ours)}")
    print(f"Target count: {len(target_simple)}")
    
    # Check for discrepancies
    merged = pd.merge(df_ours, target_simple, on=['ISIN', 'Fecha', 'Side', 'Numero'], how='outer', indicator=True)
    
    only_ours = merged[merged['_merge'] == 'left_only']
    only_target = merged[merged['_merge'] == 'right_only']
    
    print(f"Matched rows (ISIN, Fecha, Side, Numero exacto): {len(merged[merged['_merge'] == 'both'])}")
    print(f"Only in Ours: {len(only_ours)}")
    print(f"Only in Target: {len(only_target)}")
    
    if not only_target.empty:
        print("\n=== SAMPLES ONLY IN TARGET (Missing in Ours) ===")
        print(only_target.head(10).to_string())

    # DIVIDEND COMPARISON
    df_ours_div = pd.DataFrame([{
        'ISIN': d.isin,
        'Fecha': d.date.date(),
        'Neto': round(d.net_eur, 2)
    } for d in all_dividends])
    
    # Target dividends
    df_target_div['Fecha_dt'] = pd.to_datetime(df_target_div['Fecha']).dt.date
    target_div_simple = df_target_div[['ISIN', 'Fecha_dt', 'Valor Neto(€)']].copy()
    target_div_simple.columns = ['ISIN', 'Fecha', 'Neto']
    target_div_simple['Neto'] = target_div_simple['Neto'].round(2)

    print("\n=== DIVIDEND COMPARISON ===")
    print(f"Ours count: {len(df_ours_div)}")
    print(f"Target count: {len(target_div_simple)}")
    
    if not df_ours_div.empty:
        print("\n=== OUR DIVIDENDS SAMPLES ===")
        print(df_ours_div.head(10).to_string())

    merged_div = pd.merge(df_ours_div, target_div_simple, on=['ISIN', 'Fecha', 'Neto'], how='outer', indicator=True)
    print(f"\nMatched rows: {len(merged_div[merged_div['_merge'] == 'both'])}")
    print(f"Only in Ours: {len(merged_div[merged_div['_merge'] == 'left_only'])}")
    print(f"Only in Target: {len(merged_div[merged_div['_merge'] == 'right_only'])}")

    if not merged_div[merged_div['_merge'] == 'right_only'].empty:
        print("\n=== SAMPLES ONLY IN TARGET (Missing Dividends) ===")
        print(merged_div[merged_div['_merge'] == 'right_only'].head(10).to_string())

    # FIFO CALCULATION COMPARISON
    print("\n=== FIFO P&L COMPARISON ===")
    results = calc.get_fiscal_results(2025) # Check 2025 as a sample
    results.extend(calc.get_fiscal_results(2026))
    
    our_fifo = pd.DataFrame([{
        'ISIN': r['isin'],
        'Fecha_Venta': r['sell_date'].date(),
        'Cantidad': r['quantity'],
        'Ganancia': round(r['gain'], 2)
    } for r in results])
    
    # Target FIFO (filter for sales with profit/loss)
    df_target_tx['Fecha_dt'] = pd.to_datetime(df_target_tx['Fecha']).dt.date
    target_fifo = df_target_tx[df_target_tx['Perdida/Ganancia'].notna()].copy()
    target_fifo_simple = target_fifo[['ISIN', 'Fecha_dt', 'Numero', 'Perdida/Ganancia']].copy()
    target_fifo_simple.columns = ['ISIN', 'Fecha_Venta', 'Cantidad', 'Ganancia']
    target_fifo_simple['Ganancia'] = target_fifo_simple['Ganancia'].round(2)

    print(f"Ours FIFO entries: {len(our_fifo)}")
    print(f"Target FIFO entries: {len(target_fifo_simple)}")
    
    merged_fifo = pd.merge(our_fifo, target_fifo_simple, on=['ISIN', 'Fecha_Venta', 'Cantidad', 'Ganancia'], how='outer', indicator=True)
    print(f"Matched FIFO rows: {len(merged_fifo[merged_fifo['_merge'] == 'both'])}")
    print(f"Only in Ours: {len(merged_fifo[merged_fifo['_merge'] == 'left_only'])}")
    print(f"Only in Target: {len(merged_fifo[merged_fifo['_merge'] == 'right_only'])}")

    if not merged_fifo[merged_fifo['_merge'] == 'right_only'].empty:
        print("\n=== SAMPLES ONLY IN TARGET (FIFO Mismatches) ===")
        print(merged_fifo[merged_fifo['_merge'] == 'right_only'].head(10).to_string())

if __name__ == "__main__":
    validate()
