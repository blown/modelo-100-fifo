from datetime import timedelta
from typing import List, Dict
from dataclasses import dataclass
from .models import Transaction, Dividend, FiscalLot, TradeSide

class FiscalCalculator:
    def __init__(self):
        self.portfolio: Dict[str, List[FiscalLot]] = {}
        self.sales_audit = []
        self._all_txs = []
        self._all_lots = []

    def process_transactions(self, transactions: List[Transaction]):
        self._all_txs = sorted(transactions, key=lambda x: x.date)
        
        # Pre-populate all lots (without consuming them) to allow future lookahead for 2-month rule
        self._all_lots = []
        for tx in self._all_txs:
            if tx.side == TradeSide.BUY:
                lot = FiscalLot(
                    isin=tx.isin,
                    product=tx.product,
                    purchase_date=tx.date,
                    quantity=tx.quantity,
                    total_purchase_cost_eur=tx.total_eur,
                    remaining_quantity=tx.quantity,
                    original_transaction=tx
                )
                lot.shares_used_for_blocking = 0.0
                lot.blocked_losses_attached = []
                self._all_lots.append(lot)
                
                if tx.isin not in self.portfolio:
                    self.portfolio[tx.isin] = []
                self.portfolio[tx.isin].append(lot)

        # Now simulate chronologically processing only SELLS
        # Buys are already in portfolio, but wait! FIFO means we consume portfolio chronologically
        # That's perfectly fine since portfolio was populated chronologically above.
        
        for tx in self._all_txs:
            if tx.side == TradeSide.BUY:
                pass # Already handled
            else:
                audit_entry = self._handle_sell(tx)
                if audit_entry:
                    self._unblock_from_sale(audit_entry)
                    self._block_losses_from_sale(audit_entry)

    def _handle_sell(self, tx: Transaction):
        if tx.isin not in self.portfolio or not self.portfolio[tx.isin]:
            return None

        shares_to_sell = tx.quantity
        if tx.quantity == 0: return None

        sell_price_per_share = tx.eur_value / tx.quantity 
        sell_costs = abs(tx.commission_eur)
        
        lots_consumed = []
        lots = self.portfolio[tx.isin]
        
        while shares_to_sell > 1e-6 and lots:
            lot = lots[0]
            qty_from_lot = min(shares_to_sell, lot.remaining_quantity)
            
            cost_per_share = lot.total_purchase_cost_eur / lot.quantity
            total_purchase_cost = qty_from_lot * cost_per_share
            
            total_sell_value_gross = qty_from_lot * sell_price_per_share
            pro_rata_sell_costs = (qty_from_lot / tx.quantity) * sell_costs
            
            net_proceeds = total_sell_value_gross - pro_rata_sell_costs
            gain_loss = net_proceeds - total_purchase_cost
            
            lot_entry = {
                'purchase_date': lot.purchase_date,
                'quantity': qty_from_lot,
                'purchase_cost': total_purchase_cost,
                'sell_value_gross': total_sell_value_gross,
                'sell_costs': pro_rata_sell_costs,
                'gain_loss': gain_loss,
                'lot_ref': lot,
                'blocked_amount': 0.0,
                'unblocked_amount_from_others': 0.0 # Will hold new synthesized blocks
            }
            lots_consumed.append(lot_entry)
            
            lot.remaining_quantity -= qty_from_lot
            shares_to_sell -= qty_from_lot
            
            if lot.remaining_quantity < 1e-6:
                lots.pop(0)

        entry = {
            'sell_tx': tx,
            'lots_consumed': lots_consumed,
            'unblocked_amount_from_others': 0.0
        }
        self.sales_audit.append(entry)
        return entry

    def _unblock_from_sale(self, audit: Dict):
        sell_tx = audit['sell_tx']
        sell_year = sell_tx.date.year
        
        total_unblocked = 0.0
        for lot_entry in audit['lots_consumed']:
            lot = lot_entry['lot_ref']
            if hasattr(lot, 'blocked_losses_attached') and lot.blocked_losses_attached:
                fraction_sold = lot_entry['quantity'] / lot.quantity
                for attached in lot.blocked_losses_attached:
                    unblocked_val = attached['amount'] * fraction_sold
                    
                    if attached['source_year'] == sell_year:
                         if 'original_lot_entry' in attached:
                             attached['original_lot_entry']['blocked_amount'] -= unblocked_val
                    else:
                        lot_entry['unblocked_amount_from_others'] += unblocked_val
                        total_unblocked += unblocked_val
                        
        audit['unblocked_amount_from_others'] = total_unblocked

    def _block_losses_from_sale(self, audit: Dict):
        sell_tx = audit['sell_tx']
        sell_year = sell_tx.date.year
        
        window_start = sell_tx.date - timedelta(days=60)
        window_end = sell_tx.date + timedelta(days=60)
        
        for lot_entry in audit['lots_consumed']:
            # We must block BOTH the new gain_loss (if negative)
            # AND the unblocked amounts from previous years (which act as synthetic losses)
            
            total_loss_to_block = 0.0
            if lot_entry['gain_loss'] < -1e-6:
                total_loss_to_block += lot_entry['gain_loss']
            if lot_entry['unblocked_amount_from_others'] < -1e-6:
                total_loss_to_block += lot_entry['unblocked_amount_from_others']
                
            if total_loss_to_block >= -1e-6:
                continue
                
            loss_per_share = total_loss_to_block / lot_entry['quantity']
            shares_needing_block = lot_entry['quantity']
            
            blocking_lots = [
                l for l in self._all_lots
                if l.isin == sell_tx.isin
                and l.purchase_date >= window_start 
                and l.purchase_date <= window_end
                and l != lot_entry['lot_ref']
            ]
            
            for blot in blocking_lots:
                if shares_needing_block < 1e-6:
                    break
                
                available_blocking = blot.quantity - blot.shares_used_for_blocking
                if available_blocking < 1e-6:
                    continue
                    
                shares_to_block = min(shares_needing_block, available_blocking)
                blocked_value = shares_to_block * loss_per_share # negative
                
                # Apply block
                lot_entry['blocked_amount'] += blocked_value
                blot.shares_used_for_blocking += shares_to_block
                
                blot.blocked_losses_attached.append({
                    'amount': blocked_value,
                    'source_year': sell_year,
                    'original_lot_entry': lot_entry
                })
                
                shares_needing_block -= shares_to_block

    def get_fiscal_results(self, year: int) -> List[Dict]:
        results = []
        isin_map = {}
        
        for audit in self.sales_audit:
            sell_tx = audit['sell_tx']
            if sell_tx.date.year != year:
                continue
                
            isin = sell_tx.isin
            if isin not in isin_map:
                isin_map[isin] = {
                    'year': year,
                    'isin': isin,
                    'product': sell_tx.product,
                    'gain': 0.0,
                    'loss_imputable': 0.0,
                    'loss_unblocked': 0.0,
                    'loss_blocked': 0.0,
                    'raw_sales': []
                }
                
            stats = isin_map[isin]
            
            for lot_entry in audit['lots_consumed']:
                gain = lot_entry['gain_loss']
                blocked = lot_entry['blocked_amount']
                unblocked = lot_entry['unblocked_amount_from_others']
                
                if gain > 0:
                    stats['gain'] += gain
                else:
                    imputable = gain - blocked # both negative
                    stats['loss_imputable'] += imputable
                    stats['loss_blocked'] += blocked
                    
                if unblocked < -1e-6:
                    # We might have re-blocked this unblocked amount!
                    # The `blocked` variable above contains the TOTAL block (for `gain` + `unblocked`).
                    # So the `loss_imputable` already correctly absorbs everything!
                    # BUT we must report the `loss_unblocked` for the PDF correctly.
                    # Wait, if `unblocked` was re-blocked, it is inside `blocked_amount`.
                    # Let's just track the unblocked pool exactly as Hacienda does:
                    # 'loss_unblocked' is the GROSS unblocked amount.
                    # 'loss_imputable' = 'gain' + 'loss_unblocked' - 'loss_blocked'.
                    # We'll adjust at the end to ensure math holds.
                    stats['loss_unblocked'] += unblocked
                
                stats['raw_sales'].append({
                    'gain': gain,
                    'blocked': blocked,
                    'unblocked': unblocked
                })

        # Fix accounting identity: Loss_Imputable = Negative(Gain) + Unblocked - Blocked
        for isin, stats in isin_map.items():
            net_loss_raw = 0.0
            for r in stats['raw_sales']:
                if r['gain'] < 0:
                    net_loss_raw += r['gain']
                
            stats['loss_imputable'] = net_loss_raw + stats['loss_unblocked'] - stats['loss_blocked']
            
        return [isin_map[k] for k in sorted(isin_map.keys())]
