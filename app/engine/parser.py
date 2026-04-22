import pandas as pd
import numpy as np
from datetime import datetime
from typing import List
import os
import re
from .models import Transaction, Dividend, TradeSide

class DegiroParser:
    def __init__(self, broker_name="DeGiro"):
        self.broker_name = broker_name

    def _to_numeric(self, series):
        # 1. Convert to string and strip quotes/whitespace
        s = series.astype(str).str.strip().str.replace('"', '', regex=False)
        # 2. Remove thousands separator (dot)
        s = s.str.replace('.', '', regex=False)
        # 3. Handle European decimal (comma -> dot)
        s = s.str.replace(',', '.', regex=False)
        # 4. Clean any remaining non-numeric chars except hyphen and dot
        s = s.str.replace(r'[^\d.\-]', '', regex=True)
        return pd.to_numeric(s, errors='coerce')

    def _find_col(self, columns: List[str], patterns: List[str]):
        for p in patterns:
            for col in columns:
                if re.search(p, col, re.IGNORECASE):
                    return col
        return None

    def _get_value_col(self, columns: List[str], name_patterns: List[str]):
        col = self._find_col(columns, name_patterns)
        if not col: return None
        idx = columns.index(col)
        # Check if next column is unnamed or empty and has numeric data
        if idx + 1 < len(columns):
            next_col = columns[idx + 1]
            if "Unnamed" in next_col or next_col == "":
                return next_col
        return col

    def parse_transactions(self, file_path: str) -> List[Transaction]:
        # Handle both CSV and XLSX
        if file_path.endswith('.xlsx'):
            df = pd.read_excel(file_path)
        else:
            # Read everything as string initially to avoid premature/wrong conversion
            df = pd.read_csv(file_path, quotechar='"', dtype=str)

        # Normalization
        df_cols = df.columns.tolist()
        
        def get_maybe_shifted_id(col_name):
            col = self._find_col(df_cols, [col_name])
            if not col: return None
            # If the column value is often empty but the next one isn't, 
            # we might need to combine them or check both.
            # For simplicity, we'll return both and join them later if needed.
            idx = df_cols.index(col)
            if idx + 1 < len(df_cols):
                return [col, df_cols[idx+1]]
            return [col]

        order_id_cols = get_maybe_shifted_id('ID Orden')
        
        col_map = {
            'date': self._find_col(df_cols, ['Fecha']),
            'time': self._find_col(df_cols, ['Hora']),
            'product': self._find_col(df_cols, ['Producto']),
            'isin': self._find_col(df_cols, ['ISIN']),
            'quantity': self._find_col(df_cols, ['Nmero', 'Número', 'Amount']), 
            'price': self._get_value_col(df_cols, ['Precio']),
            'local_value': self._get_value_col(df_cols, ['Valor local']),
            'eur_value': self._get_value_col(df_cols, ['Valor EUR']),
            'currency': self._find_col(df_cols, ['Moneda$']), 
            'fx_rate': self._find_col(df_cols, ['Tipo de cambio']),
            'autofx': self._get_value_col(df_cols, ['Comisin AutoFX', 'Comisión AutoFX']),
            'tx_costs': self._get_value_col(df_cols, ['Costes de transaccin', 'Costes de transacción']),
            'total': self._get_value_col(df_cols, ['Total EUR']),
        }

        # Fix encoding-related column names if necessary
        df = df.rename(columns={v: k for k, v in col_map.items() if v})

        # Special handling for order_id which can be shifted
        if order_id_cols:
            def combine_ids(row):
                ids = [str(row[c]).strip() for c in order_id_cols if c in row and pd.notna(row[c])]
                ids = [i for i in ids if i not in ['nan', '', 'None']]
                return ids[0] if ids else np.nan
            df['order_id_clean'] = df.apply(combine_ids, axis=1)
        else:
            df['order_id_clean'] = np.nan

        # Before aggregation, convert strings to numeric
        numeric_cols = ['quantity', 'price', 'local_value', 'eur_value', 'fx_rate', 'autofx', 'tx_costs', 'total']
        for col in numeric_cols:
            if col in df.columns:
                df[col] = self._to_numeric(df[col])
                df[col] = df[col].fillna(0.0)

        # Convert date and time
        df['dt'] = pd.to_datetime(df['date'] + ' ' + df['time'], dayfirst=True)

        # Drop rows without ISIN or ID Orden (could be currency conversions only)
        # Note: DeGiro sometimes has blank ISIN for currency exchange rows
        df = df.dropna(subset=['isin'])

        # Aggregate partial executions
        # We create a grouping key: use order_id_clean if not nan,
        # otherwise fallback to a combination of date and isin.

        # Sort by dt to ensure first row in group is the earliest
        df = df.sort_values(by='dt', ascending=True)

        # For rows with empty order_id_clean, we want to see if they can be merged with others
        # by looking at same minute, product and isin.
        # But for now, let's just use a grouping key that is (order_id if exists else dt+product)
        df['group_key'] = df['order_id_clean'].fillna(df['dt'].astype(str) + "_" + df['isin'])
        group_cols = ['group_key']

        # Handle currency column
        if 'currency' in df.columns and isinstance(df['currency'], pd.DataFrame):
             df['currency'] = df['currency'].iloc[:, 0]

        # Aggregation logic
        def aggregate_group(group):
            # Access grouping keys safely (they might be in the index or group.name)
            def get_group_val(col_name):
                if col_name in group.columns:
                    return group.iloc[0][col_name]
                # If grouped by multiple cols, group.name is a tuple
                if hasattr(group, 'name'):
                    if isinstance(group.name, tuple):
                        # Find index of col_name in group_cols
                        if col_name in group_cols:
                            return group.name[group_cols.index(col_name)]
                    else:
                        # Single group key
                        if col_name == group_cols[0]:
                            return group.name
                return None

            total_qty = group['quantity'].sum()
            total_eur = group['total'].sum()
            total_eur_value = group['eur_value'].sum()
            total_local_value = group['local_value'].sum()
            total_costs = group['tx_costs'].sum() + group['autofx'].sum() if 'tx_costs' in group.columns else 0.0
            
            if abs(total_qty) > 1e-6:
                avg_price = abs(total_eur_value / total_qty)
            else:
                avg_price = group['price'].mean()

            # Retrieve order_id safely
            oid = get_group_val('order_id')
            if not oid and 'order_id' in group.columns:
                oid = group.iloc[0]['order_id']

            return pd.Series({
                'broker': self.broker_name,
                'isin': get_group_val('isin'),
                'product': get_group_val('product'),
                'side': TradeSide.BUY if total_qty > 0 else TradeSide.SELL,
                'date': get_group_val('dt'),
                'quantity': abs(total_qty),
                'quantity_after_corp': abs(total_qty),
                'currency': group.iloc[0]['currency'] if 'currency' in group.columns else 'EUR',
                'price_per_share': avg_price,
                'local_value': abs(total_local_value),
                'eur_value': abs(total_eur_value),
                'commission_eur': total_costs,
                'total_eur': abs(total_eur),
                'exchange_rate': group.iloc[0]['fx_rate'] if 'fx_rate' in group.columns else 1.0,
                'order_id': oid
            })

        agg_df = df.groupby(group_cols, as_index=False).apply(aggregate_group)
        agg_df = agg_df.sort_values(by='date', ascending=True)

        transactions = []
        for _, row in agg_df.iterrows():
            data = row.to_dict()
            # Rename internal 'dt' column to 'date' if necessary
            if 'date' not in data and 'dt' in data:
                data['date'] = data['dt']
            # Remove any keys not in Transaction dataclass
            # (or just pass the ones needed)
            transactions.append(Transaction(
                broker=data['broker'],
                isin=data['isin'],
                product=data['product'],
                side=data['side'],
                date=data['date'],
                quantity=data['quantity'],
                quantity_after_corp=data['quantity_after_corp'],
                currency=data['currency'],
                price_per_share=data['price_per_share'],
                local_value=data['local_value'],
                eur_value=data['eur_value'],
                commission_eur=data['commission_eur'],
                total_eur=data['total_eur'],
                exchange_rate=data['exchange_rate'],
                order_id=data.get('order_id')
            ))
        
        return transactions

    def parse_account_movements(self, file_path: str) -> List[Dividend]:
        if file_path.endswith('.xlsx'):
            df = pd.read_excel(file_path)
        else:
            df = pd.read_csv(file_path, quotechar='"', dtype=str)
            
        df_cols = df.columns.tolist()
        
        col_map = {
            'date_reg': self._find_col(df_cols, ['^Fecha$']), # Registration date
            'date': self._find_col(df_cols, ['Fecha valor']), # Value date (fiscal)
            'description': self._find_col(df_cols, ['Descripcin', 'Descripción']),
            'isin': self._find_col(df_cols, ['ISIN']),
            'product': self._find_col(df_cols, ['Producto']),
            'variation': self._get_value_col(df_cols, ['Variacin', 'Variación']),
            'order_id': self._find_col(df_cols, ['ID Orden'])
        }
        df = df.rename(columns={v: k for k, v in col_map.items() if v})

        # Filter for Dividends and Withholding
        div_df = df[df['description'].str.contains('Dividendo|Retencin|Retención', case=False, na=False)].copy()
        
        if div_df.empty:
            return []

        # Numeric conversion
        div_df['variation'] = self._to_numeric(div_df['variation'])
        div_df['variation'] = div_df['variation'].fillna(0.0)
        
        # Use value date if available, fallback to reg date
        div_df['dt'] = pd.to_datetime(div_df['date'], dayfirst=True)
        div_df['dt_reg'] = pd.to_datetime(div_df['date_reg'], dayfirst=True)
        div_df['dt'] = div_df['dt'].fillna(div_df['dt_reg'])
        
        # Pairing logic: Dividendo + Retención on same ISIN and close date
        # We'll group by ISIN and Date
        parsed_dividends = []
        
        # Sort by date and ISIN
        div_df = div_df.sort_values(['dt', 'isin'])
        
        # Iterate and pair
        # This is a bit simplified; real Degiro exports have one line for "Dividend" and one for "Withholding"
        # with the same "Fecha valor" usually.
        
        # Group by ISIN and a window of days or exact date
        for (isin, dt), group in div_df.groupby(['isin', 'dt']):
            gross = 0.0
            withholding = 0.0
            product = ""
            for _, row in group.iterrows():
                product = row['product']
                if "Retenci" in row['description']:
                    withholding += row['variation']
                else:
                    gross += row['variation']
            
            if gross != 0 or withholding != 0:
                parsed_dividends.append(Dividend(
                    broker=self.broker_name,
                    date=dt,
                    country="ES" if isin.startswith("ES") else "Unknown", # Simple heuristic
                    isin=isin,
                    product=product,
                    gross_eur=gross,
                    net_eur=gross + withholding,
                    withholding_origin_eur=abs(withholding),
                    withholding_dest_eur=0.0, # DeGiro shows total withholding, usually origin
                    order_id=group.iloc[0]['order_id'] if 'order_id' in group.columns else None
                ))
                
        return parsed_dividends
