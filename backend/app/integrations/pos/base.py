from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import datetime, timezone
import hashlib
import hmac


@dataclass
class NormalizedPosTransaction:
    external_tx_id: str
    gross_amount: float
    refunded_amount: float
    net_amount: float
    currency: str
    payment_method: str
    status: str
    occurred_at: datetime


class BasePosAdapter(ABC):
    provider_key: str = "generic"

    @abstractmethod
    def normalize_transaction(self, raw: dict) -> NormalizedPosTransaction:
        """Convert provider-specific payload into normalized BillGuard schema."""

    def verify_signature(self, raw_body: bytes, signature_header: str | None, secret: str | None) -> bool:
        if not secret:
            return True
        if not signature_header:
            return False
        expected = hmac.new(secret.encode("utf-8"), raw_body, hashlib.sha256).hexdigest()
        provided = signature_header.replace("sha256=", "").strip()
        return hmac.compare_digest(expected, provided)

    @staticmethod
    def compute_net_amount(gross: float, refunded: float, status: str) -> float:
        if status in ("cancelled", "voided"):
            return 0.0
        if status == "refunded":
            return round(max(0.0, gross - (refunded or gross)), 2)
        return round(max(0.0, gross - refunded), 2)

    @staticmethod
    def parse_timestamp(val: datetime | str | None) -> datetime:
        if isinstance(val, datetime):
            return val if val.tzinfo else val.replace(tzinfo=timezone.utc)
        if isinstance(val, str):
            dt = datetime.fromisoformat(val.replace("Z", "+00:00"))
            return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
        return datetime.now(timezone.utc)
