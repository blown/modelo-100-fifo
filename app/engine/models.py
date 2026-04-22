from dataclasses import dataclass
from datetime import datetime
from enum import Enum
from typing import List, Optional

class TradeSide(Enum):
    BUY = "C"
    SELL = "V"

@dataclass
class Transaction:
    broker: str
    isin: str
    product: str
    side: TradeSide
    date: datetime
    quantity: float
    quantity_after_corp: float
    currency: str
    price_per_share: float
    local_value: float
    eur_value: float
    commission_eur: float
    total_eur: float
    exchange_rate: float
    order_id: Optional[str] = None

@dataclass
class Dividend:
    broker: str
    date: datetime
    country: str
    isin: str
    product: str
    gross_eur: float
    net_eur: float
    withholding_origin_eur: float
    withholding_dest_eur: float
    order_id: Optional[str] = None

@dataclass
class FiscalLot:
    isin: str
    product: str
    purchase_date: datetime
    quantity: float
    total_purchase_cost_eur: float # Total paid (Gross + Costs)
    remaining_quantity: float
    linked_blocked_loss: float = 0.0 # Spanish 2-month rule
    unblocked_loss: float = 0.0
    original_transaction: Optional[Transaction] = None
