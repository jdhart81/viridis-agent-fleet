"""viridis-eco-funding: value, verify and model pooled funding for ecosystem complexity.

Read-only and deterministic. No money movement: no payments, wallets, keys or tokens.
The intelligence-bound term is a conjecture and is labelled as such in every output.
"""

from .constants import CONJECTURE_LABEL, METHOD_VERSION, RECEIPT_VERSION
from .explain import describe_method, explain_valuation
from .inputs import SiteInputError, normalize_site_inputs
from .ledger import (
    CLAIM_NOTICE,
    LEDGER_NOTICE,
    ClaimSpecError,
    LedgerSpecError,
    distinct_complexity,
    flow_diagnostics,
    replacement_periods_from_bound,
    screen_claim,
    simulate_ledger,
)
from .pool import LEGAL_NOTICE, PoolSpecError, simulate_pool
from .receipt import make_receipt, receipt_text, verify_receipt
from .valuation import value_site

__version__ = "0.3.0"

__all__ = [
    "CLAIM_NOTICE",
    "CONJECTURE_LABEL",
    "LEDGER_NOTICE",
    "LEGAL_NOTICE",
    "METHOD_VERSION",
    "RECEIPT_VERSION",
    "ClaimSpecError",
    "LedgerSpecError",
    "PoolSpecError",
    "SiteInputError",
    "__version__",
    "describe_method",
    "distinct_complexity",
    "explain_valuation",
    "flow_diagnostics",
    "make_receipt",
    "normalize_site_inputs",
    "receipt_text",
    "replacement_periods_from_bound",
    "screen_claim",
    "simulate_ledger",
    "simulate_pool",
    "value_site",
    "verify_receipt",
]
