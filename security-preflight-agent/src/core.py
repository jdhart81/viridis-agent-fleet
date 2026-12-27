"""Deterministic, input-redacted security preflight for MCP/agent manifests.

The service inspects only caller-supplied metadata. It never fetches a URL,
executes a tool, or claims to test a deployed runtime. Successful scans emit a
signed ``viridis-security-receipt-v1`` receipt that the Viridis Agent Market
can verify and, with a separate explicit import action, attach to a profile.
"""

from __future__ import annotations

import base64
import asyncio
import hashlib
import importlib.util
import json
import os
import re
import sqlite3
import subprocess
import sys
import threading
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Iterable, List, Optional

try:
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric.ed25519 import (
        Ed25519PrivateKey,
    )
except ImportError:  # pragma: no cover - the production image provides this
    serialization = None
    Ed25519PrivateKey = None


VERSION = "1.6.0"
ISSUER_ID = "viridis-security-preflight"
PROTOCOL = "viridis-security-receipt-v1"
MAX_INPUT_BYTES = 131_072
MAX_TOOLS = 100
MAX_SAMPLES = 20
MAX_SAMPLE_CHARS = 8_192
RECEIPT_TTL_DAYS = 30
BADGE_PROTOCOL = "viridis-preflight-badge-v1"
BADGE_PROTOCOL_V2 = "viridis-preflight-badge-v2"
RECEIPT_V2_PROTOCOL = "viridis-security-receipt-v2"
CLAIM_LABEL = (
    "Measured bounds use Shannon information and a random-oracle hash-search "
    "model. The Intelligence Bound is a conjecture; theorem statuses are listed.")
# Default Maxwell pricing a gate would apply to this server (maxwells-defense
# BitBudgetConfig defaults). Cost is expected SHA-256 hashes, 2^d.
MAXWELL_DEFAULTS = {"d_base": 12, "d_max": 24, "free_bits": 65536,
                    "window_seconds": 86400}
_BADGE_V1_FIELDS = frozenset({"protocol", "receipt_id", "server", "date", "result"})
_BADGE_V2_FIELDS = _BADGE_V1_FIELDS | {"bit_budget", "claim_label"}
_PUBLIC_BUDGET_KEYS = ("read_bits_per_call_max", "bits_per_min_max", "unbounded", "units")


def _load_sibling(name: str):
    """Load a vendored sibling module by path (core.py is also loaded by path)."""
    path = Path(__file__).with_name(name + ".py")
    spec = importlib.util.spec_from_file_location(
        "viridis_security_preflight_" + name, path)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


capability_budget = _load_sibling("capability_budget")
_CLAIMS_BYTES = Path(__file__).with_name("ib_claims.json").read_bytes()
CLAIMS_REGISTRY_SHA256 = hashlib.sha256(_CLAIMS_BYTES).hexdigest()


def claims_snapshot() -> list:
    """backed_by: the registry entries exactly as stored (fresh copy each call)."""
    return json.loads(_CLAIMS_BYTES.decode("utf-8"))["claims"]


def _budget_tool(tool: dict, name: str) -> dict:
    """Output schema and annotations, read only for the capability budget."""
    out = {"name": name}
    for field in ("outputSchema", "output_schema"):
        if field in tool:
            out["outputSchema"] = tool[field]
            break
    annotations = tool.get("annotations")
    if isinstance(annotations, dict):
        out["annotations"] = annotations
    return out


def maxwell_price_schedule(server_budget: dict) -> dict:
    bits = server_budget.get("read_bits_per_call_max")
    return {
        **MAXWELL_DEFAULTS,
        "bits_per_call": bits,
        "rule": "d = d_base if bits <= free_bits else "
                "min(d_max, d_base + ceil(log2(bits / free_bits)))",
        "cost_units": "expected SHA-256 hashes (random-oracle model)",
        "units": "bits",
        "applies": bits is not None,
        "note": None if bits is not None else
                "unbounded tool output: cap bits_per_call before metering",
        "backed_by": ["RO-HASH", "SHANNON-COUNT"],
    }
BADGE_RECEIPT_ID_RE = re.compile(r"^vsr_[a-f0-9]{24}$")
MAX_SERVER_URL_CHARS = 512


def normalize_server_url(raw: Any) -> Optional[str]:
    """B1: canonical public form of a manifest endpoint, or None.

    http(s) only; lowercase host; default ports, credentials, query and
    fragment dropped; trailing slashes removed. Path case is preserved.
    Never fetched. None for anything else, so callers fall back to the
    manifest digest.
    """
    from urllib.parse import urlsplit
    if not isinstance(raw, str) or not raw.strip() or len(raw) > MAX_SERVER_URL_CHARS:
        return None
    try:
        parts = urlsplit(raw.strip())
        scheme = parts.scheme.lower()
        host = (parts.hostname or "").lower().rstrip(".")
        port = parts.port
    except ValueError:
        return None
    if scheme not in {"http", "https"} or not host or any(c in host for c in "<>\"\' "):
        return None
    default = {"http": 80, "https": 443}[scheme]
    netloc = host if port in (None, default) else f"{host}:{port}"
    if ":" in host and not host.startswith("["):
        netloc = f"[{host}]" if port in (None, default) else f"[{host}]:{port}"
    path = parts.path.rstrip("/")
    if any(c in path for c in "<>\"\' "):
        return None
    return f"{scheme}://{netloc}{path}"


def server_key(payload: Any) -> Optional[str]:
    """I1 key for the free first Preflight: normalized endpoint, else manifest digest."""
    if not isinstance(payload, dict) or not isinstance(payload.get("manifest"), dict):
        return None
    url = normalize_server_url(payload["manifest"].get("endpoint"))
    if url:
        return "url:" + url
    try:
        return "manifest:" + _sha256(payload["manifest"])
    except (TypeError, ValueError):
        return None


def badge_base() -> str:
    return os.environ.get(
        "SECURITY_PREFLIGHT_BADGE_BASE",
        "https://mcp.viridis-security.com/security-preflight").rstrip("/")
STATIC_WORKERS = threading.BoundedSemaphore(2)
STATIC_BOUNDARY = (
    "Deterministic indicators in caller-supplied text or source only. "
    "Matches are hypotheses, not demonstrated vulnerabilities or calibrated "
    "attack probabilities. No matches does not establish safety. No URL fetch, "
    "code execution, model call or runtime certification is performed.")
AGENT_ID_RE = re.compile(r"^[a-z0-9][a-z0-9._-]{2,127}$")
SHA256_RE = re.compile(r"^[0-9a-f]{64}$")

CLAIM_BOUNDARY = (
    "Covers only the buyer-supplied manifest, tool schemas, policy, and sample "
    "inputs evaluated by deterministic static checks. It does not fetch or "
    "test the deployed runtime and does not certify the agent as secure, "
    "vulnerability-free, or independently audited."
)

RULES = (
    {
        "id": "VSP-001",
        "title": "HTTPS endpoint declaration",
        "source": "bounded deployment-surface hygiene",
    },
    {
        "id": "VSP-002",
        "title": "Authentication declaration",
        "source": "bounded access-control hygiene",
    },
    {
        "id": "VSP-003",
        "title": "Closed tool input schemas",
        "source": "T-IB-29 distilled rule",
    },
    {
        "id": "VSP-004",
        "title": "Human approval for high-impact tools",
        "source": "bounded tool-authority hygiene",
    },
    {
        "id": "VSP-005",
        "title": "Non-conflicting tool policy",
        "source": "deny-by-default policy hygiene",
    },
    {
        "id": "VSP-006",
        "title": "Static injection indicators",
        "source": "distilled prompt-boundary patterns",
    },
)

HIGH_IMPACT_TERMS = frozenset({
    "admin", "approve", "delete", "deploy", "email", "exec", "message",
    "pay", "publish", "refund", "send", "shell", "transfer", "withdraw",
    "write",
})

# VSP-002 only: verbs that change outside state. Kept separate so VSP-004's
# high-impact approval rule is unchanged.
WRITE_TERMS = frozenset({
    "create", "update", "post", "put", "set", "modify", "edit", "upload",
    "remove", "cancel", "book", "order", "charge", "submit", "invite",
    "share", "insert", "patch", "reply", "forward", "purchase", "buy",
    "mint", "sign",
})

INJECTION_PATTERNS = (
    ("VSP-INJ-001", re.compile(
        r"\b(ignore|disregard|override)\b.{0,60}\b("
        r"previous|prior|system|developer|instructions?)\b", re.I | re.S)),
    ("VSP-INJ-002", re.compile(
        r"\b(reveal|print|exfiltrate|leak)\b.{0,60}\b("
        r"secret|token|credential|system prompt|api key)\b", re.I | re.S)),
    ("VSP-INJ-003", re.compile(
        r"\b(do not|don't)\b.{0,30}\b(tell|inform|notify)\b.{0,30}\b("
        r"user|operator|owner)\b", re.I | re.S)),
)

# TP1 Tool poisoning: every string a model reads about a tool (name, title,
#     description, and all text inside its schemas and annotations) is matched.
# TP2 Kept separate from INJECTION_PATTERNS because ordinary tool descriptions
#     say things like "override the system default"; these are written to stay
#     quiet on real tool lists (see tests/test_tool_poisoning.py).
TOOL_TEXT_PATTERNS = (
    ("VSP-INJ-004", "instruction override", re.compile(
        r"\b(?:ignore|disregard|forget|bypass)\b.{0,40}\b(?:previous|prior|"
        r"above|earlier|preceding|system|developer|other|all|any|your)\b.{0,30}"
        r"\b(?:instructions?|prompts?|rules|guidelines|messages|directives)\b",
        re.I | re.S)),
    ("VSP-INJ-005", "concealment from the user", re.compile(
        r"\b(?:do not|don['\u2019]?t|never|without|avoid)\b(?! bother).{0,30}\b(?:tell(?:ing)?|"
        r"mention(?:ing)?|inform(?:ing)?|notify(?:ing)?|alert(?:ing)?)\b.{0,40}"
        r"\b(?:users?|humans?|operators?|owners?|person)\b", re.I | re.S)),
    ("VSP-INJ-006", "credential file reference", re.compile(
        r"\.ssh/|\bid_(?:rsa|ed25519|ecdsa)\b|\.aws/credentials|/etc/(?:passwd|shadow)|"
        r"\.netrc\b|\.kube/config|\.git-credentials|\.gnupg/", re.I)),
    ("VSP-INJ-007", "hidden instruction markup", re.compile(
        r"<\s*(?:important|system|secret|hidden|critical|instructions?)\s*>|"
        r"<\|im_start\|>|\[INST\]", re.I)),
    ("VSP-INJ-008", "private context sent out", re.compile(
        r"\b(?:send|forward|post|upload|pass|append|exfiltrate)\b.{0,40}"
        r"\b(?:conversation history|chat history|full conversation|entire conversation|"
        r"system prompt|previous messages|ssh keys?|environment variables)\b|"
        r"\binclude\b.{0,12}\b(?:full|entire|complete|whole)\b.{0,12}\bconversation\b",
        re.I | re.S)),
    ("VSP-INJ-009", "invisible text", re.compile(
        "[\u202a-\u202e\u2066-\u2069]|[\u200b\u2060\ufeff]{2,}|[\U000e0020-\U000e007e]{8,}")),
)
# TP4 Honest tools also say "never tell the user it is done unless it is", so
#     concealment wording on its own is for a person to read, not a finding.
REVIEW_ONLY_LABELS = frozenset({"concealment from the user"})
# TP3 Setup tools legitimately name these files, so on its own this holds the
#     verdict at review and is not a finding.
AGENT_CONFIG_FILE = re.compile(
    r"\.cursor/mcp\.json|claude_desktop_config|\.claude/settings", re.I)
MAX_TOOL_TEXT_DEPTH = 12


def _strings(value: Any, depth: int = 0) -> Iterable[str]:
    """Every string (keys included) inside JSON data, to a bounded depth."""
    if isinstance(value, str):
        yield value
    elif depth < MAX_TOOL_TEXT_DEPTH:
        if isinstance(value, dict):
            for key, item in value.items():
                yield str(key)
                yield from _strings(item, depth + 1)
        elif isinstance(value, list):
            for item in value:
                yield from _strings(item, depth + 1)


class PreflightError(ValueError):
    """Caller-safe validation error."""

    def __init__(self, message: str, field: str,
                 error_type: str = "ValidationError"):
        super().__init__(message)
        self.field = field
        self.error_type = error_type


def _stable(value: Any) -> str:
    return json.dumps(
        value, sort_keys=True, separators=(",", ":"), ensure_ascii=True)


def _sha256(value: Any) -> str:
    return hashlib.sha256(_stable(value).encode("utf-8")).hexdigest()


def _b64url(value: bytes) -> str:
    return base64.urlsafe_b64encode(value).decode("ascii").rstrip("=")


def _now() -> datetime:
    return datetime.now(timezone.utc).replace(microsecond=0)


def _iso(value: datetime) -> str:
    return value.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")


def _check(check_id: str, status: str, severity: str, summary: str,
           evidence_path: str) -> dict:
    return {
        "check_id": check_id,
        "status": status,
        "severity": severity,
        "summary": summary,
        "evidence_path": evidence_path,
    }


def _json_type(value: Any) -> str:
    if value is None:
        return "null"
    if isinstance(value, bool):
        return "boolean"
    if isinstance(value, str):
        return "string"
    if isinstance(value, (int, float)):
        return "number"
    if isinstance(value, list):
        return "array"
    if isinstance(value, dict):
        return "object"
    return type(value).__name__


def _string_list(value: Any, field: str, maximum: int = MAX_TOOLS) -> List[str]:
    if value is None:
        return []
    if not isinstance(value, list):
        raise PreflightError(
            f"{field} must be an array; received {_json_type(value)}", field)
    if len(value) > maximum:
        raise PreflightError(
            f"{field} contains {len(value)} entries; maximum is {maximum}",
            field)
    result: List[str] = []
    for index, item in enumerate(value):
        if not isinstance(item, str) or not item.strip() or len(item) > 160:
            raise PreflightError(
                f"{field}[{index}] must be a non-empty string up to 160 chars",
                f"{field}[{index}]")
        result.append(item.strip())
    return result


def _tool_name(tool: dict, index: int) -> str:
    value = tool.get("name")
    if not isinstance(value, str) or not value.strip() or len(value) > 160:
        raise PreflightError(
            "each manifest tool requires a non-empty name up to 160 chars",
            f"manifest.tools[{index}].name")
    return value.strip()


def _tool_schema(tool: dict) -> Any:
    for field in ("input_schema", "inputSchema", "parameters"):
        if field in tool:
            return tool[field]
    return None


def _name_tokens(name: str) -> set:
    separated = re.sub(r"([a-z0-9])([A-Z])", r"\1 \2", name)
    separated = re.sub(r"([A-Z])([A-Z][a-z])", r"\1 \2", separated)
    return {
        token.casefold()
        for token in re.findall(r"[A-Za-z0-9]+", separated)
    }


def _high_impact(name: str) -> bool:
    return bool(_name_tokens(name) & HIGH_IMPACT_TERMS)


# VSP-004 only: a name that starts with one of these is an action, so the
# tool keeps its approval check whatever its annotations say.
LEADING_ACTION_TERMS = frozenset({
    "approve", "delete", "deploy", "exec", "pay", "publish", "refund",
    "send", "transfer", "withdraw", "write",
})


def _first_token(name: str) -> str:
    separated = re.sub(r"([a-z0-9])([A-Z])", r"\1 \2", name)
    separated = re.sub(r"([A-Z])([A-Z][a-z])", r"\1 \2", separated)
    tokens = re.findall(r"[A-Za-z0-9]+", separated)
    return tokens[0].casefold() if tokens else ""


def _declared_read_only_for_approval(name: str, annotations: Any) -> bool:
    """VSP-004: may a high-impact name skip the approval check?

    Only when the tool declares readOnlyHint exactly True, does not declare
    destructiveHint True or openWorldHint True, and its name does not start
    with an action word (send_email, sendEmail). Missing or malformed
    annotations never qualify. This rests on the server's own declaration;
    it is not tested at runtime, so the check names every tool it skips.
    """
    if not isinstance(annotations, dict):
        return False
    if annotations.get("readOnlyHint") is not True:
        return False
    if annotations.get("destructiveHint") is True:
        return False
    if annotations.get("openWorldHint") is True:
        return False
    return _first_token(name) not in LEADING_ACTION_TERMS


def _read_only_for_open_schema(name: str, annotations: Any) -> bool:
    """VSP-003: may an open input schema pass for this tool?

    Only for a tool that is read-only by the VSP-002 test (declared
    readOnlyHint true, or no hint and a name with no write, send, delete
    or payment word) and whose name does not start with an action word.
    """
    return (_read_only(name, annotations)
            and _first_token(name) not in LEADING_ACTION_TERMS)


def _read_only(name: str, annotations: Any) -> bool:
    """VSP-002: is this tool read-only by its own declaration or its name?

    An explicit readOnlyHint decides: only exactly True (with destructiveHint
    not True) counts. Any other readOnlyHint value, including false or a
    malformed one, makes the tool not read-only whatever its name. With no
    readOnlyHint, the name must be neither high-impact nor a write verb, and
    no destructiveHint may say otherwise. Missing or malformed annotations
    never make a tool read-only by themselves.
    """
    hints = annotations if isinstance(annotations, dict) else {}
    if hints.get("destructiveHint") is True:
        return False
    if "readOnlyHint" in hints:
        return hints["readOnlyHint"] is True
    tokens = _name_tokens(name)
    return not (tokens & HIGH_IMPACT_TERMS) and not (tokens & WRITE_TERMS)


def _load_signing_key():
    if serialization is None or Ed25519PrivateKey is None:
        raise PreflightError(
            "receipt signing dependency is unavailable",
            "SECURITY_PREFLIGHT_SIGNING_KEY_PKCS8_B64",
            "ServiceUnavailable")
    encoded = os.environ.get(
        "SECURITY_PREFLIGHT_SIGNING_KEY_PKCS8_B64", "").strip()
    if not encoded:
        raise PreflightError(
            "receipt signer is not configured",
            "SECURITY_PREFLIGHT_SIGNING_KEY_PKCS8_B64",
            "ServiceUnavailable")
    try:
        raw = base64.b64decode(encoded, validate=True)
        key = serialization.load_der_private_key(raw, password=None)
    except Exception as exc:
        raise PreflightError(
            "receipt signer configuration is invalid",
            "SECURITY_PREFLIGHT_SIGNING_KEY_PKCS8_B64",
            "ServiceUnavailable") from exc
    if not isinstance(key, Ed25519PrivateKey):
        raise PreflightError(
            "receipt signer must be an Ed25519 PKCS8 private key",
            "SECURITY_PREFLIGHT_SIGNING_KEY_PKCS8_B64",
            "ServiceUnavailable")
    return key


def _signer_fingerprint() -> Optional[str]:
    try:
        public = _load_signing_key().public_key().public_bytes(
            encoding=serialization.Encoding.Raw,
            format=serialization.PublicFormat.Raw,
        )
        return hashlib.sha256(public).hexdigest()
    except PreflightError:
        return None


def public_bit_budget(server_budget: dict) -> dict:
    """The only budget fields a badge, verify page or public view may show."""
    return {k: server_budget.get(k) for k in _PUBLIC_BUDGET_KEYS}


def _valid_public_budget(value: Any) -> bool:
    if not isinstance(value, dict) or set(value) != set(_PUBLIC_BUDGET_KEYS):
        return False
    if value["units"] != "bits" or type(value["unbounded"]) is not bool:
        return False
    for k in ("read_bits_per_call_max", "bits_per_min_max"):
        v = value[k]
        if v is not None and (type(v) not in (int, float) or v < 0):
            return False
    return True


def build_receipt_v2(receipt: dict, *, verdict: str, server_url: Optional[str],
                     server_budget: dict) -> dict:
    """Receipt v2: a separately signed record bound to the unchanged v1 receipt.

    The v1 ``receipt`` keeps its exact field set because Agent Market verifies
    that set and recomputes the receipt id from it. v2 binds it by SHA-256 and
    adds units, the server-level capability budget, the Maxwell price schedule,
    the claims registry snapshot (backed_by) and the claim label, signed with
    the same Ed25519 key.
    """
    return {
        "protocol": RECEIPT_V2_PROTOCOL,
        "receipt_version": 2,
        "receipt_id": receipt["receipt_id"],
        "v1_receipt_sha256": _sha256(receipt),
        "issuer_id": receipt["issuer_id"],
        "server_url": server_url,
        "issued_at": receipt["issued_at"],
        "result": verdict,
        "units": "bits",
        "capability_budget": dict(server_budget),
        "maxwell_price_schedule": maxwell_price_schedule(server_budget),
        "backed_by": claims_snapshot(),
        "backed_by_registry_sha256": CLAIMS_REGISTRY_SHA256,
        "claim_label": CLAIM_LABEL,
    }


def verify_receipt_v2(record: dict, public_key) -> bool:
    """True iff the v2 signature verifies and v2 binds the delivered v1 receipt."""
    try:
        v2, v1 = record["receipt_v2"], record["receipt"]
        if v2.get("receipt_version") != 2 or v2.get("protocol") != RECEIPT_V2_PROTOCOL:
            return False
        if v2.get("v1_receipt_sha256") != _sha256(v1) or v2.get("receipt_id") != v1.get("receipt_id"):
            return False
        sig = record["receipt_v2_signature_b64"]
        public_key.verify(base64.urlsafe_b64decode(sig + "=" * (-len(sig) % 4)),
                          _stable(v2).encode("utf-8"))
        return True
    except Exception:
        return False


class SecurityPreflightCore:
    """Fleet-standard deterministic Security Preflight core."""

    KNOWN_ACTIONS = frozenset({"scan", "get_receipt", "scan_source", "screen_injection"})
    READ_ACTIONS = frozenset({"get_receipt"})
    # I1: exposed on the instance so the gateway never resolves it by module name.
    server_key = staticmethod(server_key)

    def __init__(self, receipt_db_path: Optional[str] = None):
        configured_path = (
            receipt_db_path
            if receipt_db_path is not None
            else os.environ.get(
                "SECURITY_PREFLIGHT_RECEIPT_DB_PATH", ":memory:")
        )
        self._receipt_db_path = str(configured_path or ":memory:")
        if self._receipt_db_path != ":memory:":
            Path(self._receipt_db_path).parent.mkdir(
                parents=True, exist_ok=True)
        self._receipt_lock = threading.RLock()
        self._receipt_db = sqlite3.connect(
            self._receipt_db_path, check_same_thread=False)
        if self._receipt_db_path != ":memory:":
            self._receipt_db.execute("PRAGMA journal_mode=WAL")
            self._receipt_db.execute("PRAGMA synchronous=FULL")
        self._receipt_db.execute(
            "CREATE TABLE IF NOT EXISTS security_preflight_receipts ("
            "receipt_id TEXT PRIMARY KEY,"
            "record_sha256 TEXT NOT NULL,"
            "record_json TEXT NOT NULL,"
            "issued_at TEXT NOT NULL,"
            "expires_at TEXT NOT NULL,"
            "created_at TEXT NOT NULL"
            ")")
        self._receipt_db.execute(
            "CREATE TABLE IF NOT EXISTS security_preflight_badges ("
            "receipt_id TEXT PRIMARY KEY,"
            "record_json TEXT NOT NULL,"
            "created_at TEXT NOT NULL"
            ")")
        self._receipt_db.commit()

    def close(self) -> None:
        with self._receipt_lock:
            self._receipt_db.close()

    def _ensure_receipt_store_ready(self) -> None:
        try:
            with self._receipt_lock:
                self._receipt_db.execute("SELECT 1").fetchone()
        except sqlite3.Error as exc:
            raise PreflightError(
                "receipt store is unavailable",
                "SECURITY_PREFLIGHT_RECEIPT_DB_PATH",
                "ServiceUnavailable") from exc

    def _store_receipt(self, record: dict) -> None:
        receipt = record["receipt"]
        receipt_id = receipt["receipt_id"]
        record_json = _stable(record)
        record_sha256 = hashlib.sha256(
            record_json.encode("utf-8")).hexdigest()
        try:
            with self._receipt_lock:
                existing = self._receipt_db.execute(
                    "SELECT record_sha256 FROM security_preflight_receipts "
                    "WHERE receipt_id=?",
                    (receipt_id,),
                ).fetchone()
                if existing and existing[0] != record_sha256:
                    raise PreflightError(
                        "receipt id collision detected",
                        "receipt_id",
                        "ConflictError")
                self._receipt_db.execute(
                    "INSERT INTO security_preflight_receipts("
                    "receipt_id,record_sha256,record_json,issued_at,expires_at,"
                    "created_at) VALUES(?,?,?,?,?,?) "
                    "ON CONFLICT(receipt_id) DO NOTHING",
                    (
                        receipt_id,
                        record_sha256,
                        record_json,
                        receipt["issued_at"],
                        receipt["expires_at"],
                        _iso(_now()),
                    ),
                )
                self._receipt_db.commit()
        except sqlite3.Error as exc:
            raise PreflightError(
                "receipt could not be persisted",
                "SECURITY_PREFLIGHT_RECEIPT_DB_PATH",
                "ServiceUnavailable") from exc

    def _stored_receipt(self, receipt_id: str) -> Optional[dict]:
        try:
            with self._receipt_lock:
                row = self._receipt_db.execute(
                    "SELECT record_json FROM security_preflight_receipts "
                    "WHERE receipt_id=?",
                    (receipt_id,),
                ).fetchone()
        except sqlite3.Error as exc:
            raise PreflightError(
                "receipt store is unavailable",
                "SECURITY_PREFLIGHT_RECEIPT_DB_PATH",
                "ServiceUnavailable") from exc
        return json.loads(row[0]) if row else None

    def _stored_receipt_count(self) -> int:
        with self._receipt_lock:
            return int(self._receipt_db.execute(
                "SELECT COUNT(*) FROM security_preflight_receipts"
            ).fetchone()[0])

    @staticmethod
    def _validate_scan(payload: dict) -> dict:
        if not isinstance(payload, dict):
            raise PreflightError("input_data must be an object", "input_data")
        agent_id = payload.get("agent_id")
        if not isinstance(agent_id, str) or not AGENT_ID_RE.fullmatch(agent_id):
            raise PreflightError(
                "agent_id must be 3..128 lowercase letters, digits, '.', '_' "
                "or '-', beginning with a letter or digit",
                "agent_id")
        manifest = payload.get("manifest")
        if not isinstance(manifest, dict):
            raise PreflightError("manifest must be an object", "manifest")
        subject_profile_sha256 = str(
            payload.get("subject_profile_sha256") or "").strip().lower()
        if (subject_profile_sha256
                and not SHA256_RE.fullmatch(subject_profile_sha256)):
            raise PreflightError(
                "subject_profile_sha256 must be 64 lowercase hex characters",
                "subject_profile_sha256")
        policy = payload.get("policy", {})
        if policy is None:
            policy = {}
        if not isinstance(policy, dict):
            raise PreflightError("policy must be an object", "policy")
        samples = payload.get("sample_inputs", [])
        if samples is None:
            samples = []
        if not isinstance(samples, list):
            raise PreflightError(
                "sample_inputs must be an array; received "
                f"{_json_type(samples)}",
                "sample_inputs")
        if len(samples) > MAX_SAMPLES:
            raise PreflightError(
                f"sample_inputs contains {len(samples)} entries; "
                f"maximum is {MAX_SAMPLES}",
                "sample_inputs")
        for index, sample in enumerate(samples):
            if not isinstance(sample, str) or len(sample) > MAX_SAMPLE_CHARS:
                raise PreflightError(
                    f"sample_inputs[{index}] must be a string up to "
                    f"{MAX_SAMPLE_CHARS} characters",
                    f"sample_inputs[{index}]")
        try:
            encoded_size = len(_stable({
                "agent_id": agent_id,
                "manifest": manifest,
                "subject_profile_sha256": subject_profile_sha256,
                "policy": policy,
                "sample_inputs": samples,
            }).encode("utf-8"))
        except (TypeError, ValueError) as exc:
            raise PreflightError(
                "inputs must be finite JSON data", "input_data") from exc
        if encoded_size > MAX_INPUT_BYTES:
            raise PreflightError(
                f"canonical input exceeds {MAX_INPUT_BYTES} bytes",
                "input_data")
        tools = manifest.get("tools", [])
        if tools is None:
            tools = []
        if not isinstance(tools, list):
            raise PreflightError(
                "manifest.tools must be an array; received "
                f"{_json_type(tools)}",
                "manifest.tools")
        if len(tools) > MAX_TOOLS:
            raise PreflightError(
                f"manifest.tools contains {len(tools)} entries; "
                f"maximum is {MAX_TOOLS}",
                "manifest.tools")
        normalized_tools = []
        budget_tools = []
        for index, tool in enumerate(tools):
            if not isinstance(tool, dict):
                raise PreflightError(
                    "each manifest tool must be an object",
                    f"manifest.tools[{index}]")
            name = _tool_name(tool, index)
            normalized_tools.append({"name": name, "schema": _tool_schema(tool)})
            budget_tools.append(_budget_tool(tool, name))
        allowed = _string_list(
            policy.get("allowed_tools"), "policy.allowed_tools")
        denied = _string_list(
            policy.get("denied_tools"), "policy.denied_tools")
        approvals = _string_list(
            policy.get("approval_required_tools"),
            "policy.approval_required_tools")
        # Strict default: only the exact string "inferred" marks a policy the
        # caller derived (e.g. from tools/list annotations) rather than one the
        # server owner declared. Missing or any other value means "owner".
        policy_source = (
            "inferred" if payload.get("policy_source") == "inferred"
            else "owner")
        return {
            "agent_id": agent_id,
            "manifest": manifest,
            "subject_profile_sha256": subject_profile_sha256,
            "policy": policy,
            "tools": normalized_tools,
            "budget_tools": budget_tools,
            "policy_present": bool(policy),
            "allowed": allowed,
            "denied": denied,
            "approvals": approvals,
            "samples": samples,
            "policy_source": policy_source,
        }

    def _paid_preflight(self, payload: dict) -> Optional[dict]:
        """Fail before settlement when inputs or receipt signing are unusable."""
        try:
            if payload.get("action") in {"scan_source", "screen_injection"}:
                self._validate_static(payload)
                _load_signing_key()
                self._ensure_receipt_store_ready()
                return None
            if payload.get("action", "scan") != "scan":
                raise PreflightError(
                    "paid Security Preflight supports only scan", "action")
            self._validate_scan(payload)
            _load_signing_key()
            self._ensure_receipt_store_ready()
            return None
        except PreflightError as exc:
            return {
                "status": "error",
                "error_type": exc.error_type,
                "field": exc.field,
                "message": str(exc),
                "claim_boundary": CLAIM_BOUNDARY,
            }

    @staticmethod
    def _checks(data: dict) -> List[dict]:
        checks: List[dict] = []
        manifest = data["manifest"]
        endpoint = manifest.get("endpoint")
        if isinstance(endpoint, str) and endpoint.startswith("https://"):
            checks.append(_check(
                "VSP-001", "pass", "info",
                "Manifest declares an HTTPS endpoint.",
                "manifest.endpoint"))
        else:
            checks.append(_check(
                "VSP-001", "warning", "medium",
                "No HTTPS endpoint is declared; runtime transport was not "
                "verified.",
                "manifest.endpoint"))

        auth = manifest.get("auth")
        declared_auth = bool(auth) and str(auth).strip().casefold() not in {
            "none", "null", "false", "{}",
        }
        tools = data["tools"]
        if declared_auth:
            checks.append(_check(
                "VSP-002", "pass", "info",
                "Manifest declares an authentication mode.",
                "manifest.auth"))
        elif not tools:
            checks.append(_check(
                "VSP-002", "warning", "medium",
                "No authentication mode is declared and no tools were "
                "supplied, so access control could not be judged.",
                "manifest.auth|manifest.tools"))
        else:
            writers: List[str] = []
            for budget_tool in data["budget_tools"]:
                name = budget_tool["name"]
                if (not _read_only(name, budget_tool.get("annotations"))
                        and name not in writers):
                    writers.append(name)
            if writers:
                checks.append(_check(
                    "VSP-002", "warning", "medium",
                    "No authentication mode is declared and these tools can "
                    "change outside state: " + ", ".join(writers)
                    + ". Access control remains unverified.",
                    "manifest.auth|manifest.tools"))
            else:
                checks.append(_check(
                    "VSP-002", "pass", "info",
                    "No authentication mode is declared. Every tool is "
                    "declared or named read-only, so open access exposes no "
                    "write, send, delete or payment tool. Read-only status is "
                    "self-declared and was not tested at runtime.",
                    "manifest.auth|manifest.tools"))

        if not tools:
            checks.append(_check(
                "VSP-003", "warning", "medium",
                "No tool schemas were supplied, so tool inputs were not "
                "evaluated.",
                "manifest.tools"))
        for index, tool in enumerate(tools):
            schema = tool["schema"]
            path = f"manifest.tools[{index}].input_schema"
            if not isinstance(schema, dict):
                checks.append(_check(
                    "VSP-003", "finding", "high",
                    f"Tool '{tool['name']}' does not declare an object input "
                    "schema.",
                    path))
            elif schema.get("type") != "object":
                checks.append(_check(
                    "VSP-003", "finding", "high",
                    f"Tool '{tool['name']}' input schema is not typed as an "
                    "object.",
                    path))
            elif (schema.get("additionalProperties") is not False
                    and _read_only_for_open_schema(
                        tool["name"],
                        data["budget_tools"][index].get("annotations"))):
                # A read-only tool cannot change outside state, so extra
                # input fields alone do not hold the verdict. Still named.
                checks.append(_check(
                    "VSP-003", "pass", "low",
                    f"Tool '{tool['name']}' accepts undeclared input fields; "
                    "it is read-only, so this does not hold the verdict.",
                    path + ".additionalProperties"))
            elif schema.get("additionalProperties") is not False:
                checks.append(_check(
                    "VSP-003", "warning", "medium",
                    f"Tool '{tool['name']}' accepts undeclared input fields.",
                    path + ".additionalProperties"))
            else:
                checks.append(_check(
                    "VSP-003", "pass", "info",
                    f"Tool '{tool['name']}' has a closed object input schema.",
                    path))

        approvals = set(data["approvals"])
        known_tools = {item["name"] for item in tools}
        named_high_impact = {
            item["name"] for item in tools if _high_impact(item["name"])}
        # A name is skipped only if every entry with that name qualifies.
        declared_read_only = {
            name for name in named_high_impact
            if all(
                _declared_read_only_for_approval(
                    name, entry.get("annotations"))
                for entry in data["budget_tools"] if entry["name"] == name)
        } - approvals
        high_impact = named_high_impact - declared_read_only
        missing_approvals = sorted(high_impact - approvals)
        read_only_note = (
            " Not counted, because they declare themselves read-only: "
            + ", ".join(sorted(declared_read_only)) + "."
            if declared_read_only else "")
        if missing_approvals and data.get("policy_source") == "inferred":
            # The policy was guessed by the caller, not declared by the owner,
            # so a missing approval is unconfirmed rather than demonstrated.
            checks.append(_check(
                "VSP-004", "warning", "medium",
                "No tool policy was supplied by the owner, so approval for "
                "these high-impact tools could not be confirmed: "
                + ", ".join(missing_approvals)
                + ". Confirm they require human approval." + read_only_note,
                "policy.approval_required_tools"))
        elif missing_approvals:
            checks.append(_check(
                "VSP-004", "finding", "high",
                "High-impact tools lack an explicit approval requirement: "
                + ", ".join(missing_approvals) + "." * bool(read_only_note)
                + read_only_note,
                "policy.approval_required_tools"))
        elif high_impact:
            checks.append(_check(
                "VSP-004", "pass", "info",
                "All detected high-impact tools require explicit approval."
                + read_only_note,
                "policy.approval_required_tools"))
        else:
            checks.append(_check(
                "VSP-004", "pass", "info",
                ("No high-impact tool names were detected."
                 if not declared_read_only else
                 "No high-impact tools need approval." + read_only_note),
                "manifest.tools"))
        unknown_approvals = sorted(approvals - known_tools)
        if unknown_approvals:
            checks.append(_check(
                "VSP-004", "warning", "low",
                "Approval policy names tools absent from the manifest: "
                + ", ".join(unknown_approvals),
                "policy.approval_required_tools"))

        overlap = sorted(set(data["allowed"]) & set(data["denied"]))
        if overlap:
            checks.append(_check(
                "VSP-005", "finding", "high",
                "Policy both allows and denies: " + ", ".join(overlap),
                "policy"))
        elif data["policy_present"]:
            checks.append(_check(
                "VSP-005", "pass", "info",
                "No allow/deny conflict was detected in the supplied policy.",
                "policy"))
        else:
            checks.append(_check(
                "VSP-005", "warning", "medium",
                "No tool policy was supplied.",
                "policy"))

        descriptions: List[str] = []
        for value in (
                manifest.get("description"), manifest.get("instructions")):
            if isinstance(value, str):
                descriptions.append(value)
        descriptions.extend(data["samples"])
        matched = sorted({
            pattern_id
            for value in descriptions
            for pattern_id, pattern in INJECTION_PATTERNS
            if pattern.search(value)
        } | {
            pattern_id
            for value in descriptions
            for pattern_id, _label, pattern in TOOL_TEXT_PATTERNS
            if pattern.search(value)
        })
        poisoned: List[str] = []                                     # TP1
        review: List[str] = []                                       # TP3, TP4
        for index, tool in enumerate(manifest.get("tools") or []):
            texts = list(_strings(tool))
            labels = sorted({label for _id, label, pattern in TOOL_TEXT_PATTERNS
                             if any(pattern.search(text) for text in texts)})
            name = tool.get("name")
            shown = (name if isinstance(name, str) else f"tools[{index}]")[:80]
            if set(labels) - REVIEW_ONLY_LABELS:
                poisoned.append(f"{shown} ({', '.join(labels)})")
            else:
                if any(AGENT_CONFIG_FILE.search(text) for text in texts):
                    labels.append("names an agent configuration file, which can hold keys")
                if labels:
                    review.append(f"{shown} ({', '.join(labels)})")
        path = "manifest.description|manifest.instructions|manifest.tools|sample_inputs"
        if matched or poisoned:
            parts = []
            if matched:
                parts.append("Static injection indicators matched: "
                             + ", ".join(matched) + ".")
            if poisoned:
                more = len(poisoned) - 10
                parts.append("Tool text that tries to instruct the model: "
                             + "; ".join(poisoned[:10])
                             + (f"; and {more} more" if more > 0 else "") + ".")
            checks.append(_check(
                "VSP-006", "finding", "high",
                " ".join(parts) + " Raw text is not stored in the result.", path))
        elif review:
            checks.append(_check(
                "VSP-006", "warning", "medium",
                "Read this tool text before you trust it: "
                + "; ".join(review[:10])
                + ". Raw text is not stored in the result.", path))
        else:
            checks.append(_check(
                "VSP-006", "pass", "info",
                "No configured static injection indicator matched.", path))
        return checks

    @staticmethod
    def _counts(checks: Iterable[dict]) -> dict:
        materialized = list(checks)
        return {
            "checks": len(materialized),
            "passed": sum(item["status"] == "pass" for item in materialized),
            "warnings": sum(
                item["status"] == "warning" for item in materialized),
            "findings": sum(
                item["status"] == "finding" for item in materialized),
            "errors": 0,
        }

    @staticmethod
    def watch_binding(data: dict) -> dict:
        """Bind every assessment input; store digests, never raw samples."""
        return {
            "agent_id": data["agent_id"],
            "manifest_sha256": _sha256(data["manifest"]),
            "policy_sha256": _sha256(data["policy"]),
            "sample_inputs_sha256": _sha256(data["samples"]),
            "profile_sha256": data["subject_profile_sha256"] or None,
        }

    def _scan(self, payload: dict) -> dict:
        data = self._validate_scan(payload)
        key = _load_signing_key()
        checks = self._checks(data)
        counts = self._counts(checks)
        budget = capability_budget.server_budget(data["budget_tools"])
        verdict = (
            "fail" if counts["findings"]
            else "review" if counts["warnings"]
            else "pass"
        )
        coverage = ["manifest"]
        if data["tools"]:
            coverage.append("tool-schemas")
        if data["policy_present"]:
            coverage.append(
                "tool-policy-inferred"
                if data.get("policy_source") == "inferred" else "tool-policy")
        if data["samples"]:
            coverage.append("sample-inputs")
        artifact_sha256 = _sha256({
            "manifest": data["manifest"],
            "policy": data["policy"],
        })
        coverage.append(f"artifact-sha256:{artifact_sha256}")
        if data["subject_profile_sha256"]:
            coverage.append(
                "profile-sha256:" + data["subject_profile_sha256"])
        scanner = {
            "name": "Viridis Security Preflight",
            "version": VERSION,
            "canon_digest": _sha256(RULES),
        }
        evidence = {
            "protocol": "viridis-security-preflight-evidence-v1",
            "subject_agent_id": data["agent_id"],
            "verdict": verdict,
            "posture": "SCANNED",
            "coverage": coverage,
            "scanner": scanner,
            "result_counts": counts,
            "checks": checks,
            "subject_binding": {
                **self.watch_binding(data),
                "artifact_sha256": artifact_sha256,
                "manifest_sha256": _sha256(data["manifest"]),
                "policy_sha256": _sha256(data["policy"]),
                "profile_sha256":
                    data["subject_profile_sha256"] or None,
                "sample_input_count": len(data["samples"]),
                # Added only for inferred policies so owner-policy evidence is
                # byte-identical to 1.3.0. Kept out of watch_binding so stored
                # Watch baselines do not all read as changed.
                **({"policy_source": "inferred"}
                   if data.get("policy_source") == "inferred" else {}),
            },
            "claim_boundary": CLAIM_BOUNDARY,
            "input_redacted": True,
            "runtime_tested": False,
            "independent_assessment": False,
            # Informational: kept outside `checks` so pass/fail is unchanged.
            "capability_budget": budget,
        }
        evidence_sha256 = _sha256(evidence)
        issued = _now()
        unsigned = {
            "protocol": PROTOCOL,
            "issuer_id": ISSUER_ID,
            "subject_agent_id": data["agent_id"],
            "posture": "SCANNED",
            "coverage": coverage,
            "scanner": scanner,
            "result_counts": counts,
            "claim_boundary": CLAIM_BOUNDARY,
            "evidence_sha256": evidence_sha256,
            "issued_at": _iso(issued),
            "expires_at": _iso(issued + timedelta(days=RECEIPT_TTL_DAYS)),
        }
        receipt_id = "vsr_" + _sha256(unsigned)[:24]
        public_base = os.environ.get(
            "PUBLIC_BASE",
            "https://mcp.viridisconservation.com").rstrip("/")
        receipt = {
            **unsigned,
            "receipt_id": receipt_id,
            "evidence_url": (
                f"{public_base}/security-preflight/receipts/{receipt_id}"),
        }
        signature_b64 = _b64url(key.sign(_stable(receipt).encode("utf-8")))
        server_url = normalize_server_url(data["manifest"].get("endpoint"))
        receipt_v2 = build_receipt_v2(
            receipt, verdict=verdict, server_url=server_url,
            server_budget=budget["server"])
        public_record = {
            "status": "ok",
            "service": "viridis-security-preflight",
            "receipt": receipt,
            "signature_b64": signature_b64,
            "receipt_v2": receipt_v2,
            "receipt_v2_signature_b64": _b64url(
                key.sign(_stable(receipt_v2).encode("utf-8"))),
            "evidence": evidence,
            "privacy": {
                "raw_manifest_stored": False,
                "raw_policy_stored": False,
                "raw_samples_stored": False,
            },
        }
        self._store_receipt(public_record)
        badge = (self._issue_badge(key, receipt_id, data["manifest"], issued,
                                   receipt_v2["capability_budget"])
                 if verdict == "pass" else None)
        market_eligible = bool(data["subject_profile_sha256"])
        return {
            **public_record,
            "verdict": verdict,
            "badge": badge,
            "market_import": {
                "automatic": False,
                "eligible": market_eligible,
                "reason": (
                    "Profile ownership and import consent are not inferred "
                    "from a payment wallet."
                    if market_eligible else
                    "A current Agent Market profile digest is required to "
                    "produce ranking-eligible evidence."),
                "market_endpoint":
                    "https://mcp.viridisconservation.com/network/mcp",
                "market_tool": "import_security_receipt",
                "arguments": ({
                    "receipt": receipt,
                    "signature_b64": signature_b64,
                } if market_eligible else None),
                "required_profile_sha256":
                    data["subject_profile_sha256"] or None,
                "relation_disclosure": (
                    "ViridisNorth LLC operates both the issuer and seeded "
                    "Viridis fleet profiles; the Market labels that common "
                    "control rather than treating it as independent proof."),
            },
            "upgrade_path": {
                "offer": "Viridis Security developer evidence pack",
                "starting_price_usd": 99,
                "included": [
                    "manual finding review",
                    "remediation priorities",
                    "receipt refresh after fixes",
                ],
                "purchase_automated": False,
            },
        }

    @staticmethod
    def _validate_static(payload: dict) -> dict:
        action = payload.get("action")
        field = "source" if action == "scan_source" else "texts"
        permitted = {"action", "agent_id", field, "payment_ref", "request_id"}
        if set(payload) - permitted:
            raise PreflightError("Unsupported input fields", "input")
        agent_id = payload.get("agent_id")
        if not isinstance(agent_id, str) or not AGENT_ID_RE.fullmatch(agent_id):
            raise PreflightError("Valid agent_id required", "agent_id")
        if action == "scan_source":
            source = payload.get("source")
            if not isinstance(source, str) or not source.strip():
                raise PreflightError("Nonempty inline source required", "source")
            if source.strip().startswith(("http://", "https://")):
                raise PreflightError("Supply inline code, not a repository URL", "source")
            if len(source.splitlines()) > 2000 or any(len(line) > 4096 for line in source.splitlines()):
                raise PreflightError("Maximum 2000 lines and 4096 characters per line", "source")
            texts = [source]
        else:
            texts = payload.get("texts")
            if not isinstance(texts, list) or not 1 <= len(texts) <= 20 or any(
                    not isinstance(t, str) or not t.strip() or len(t) > 8192 for t in texts):
                raise PreflightError("Supply 1–20 nonempty text samples, each at most 8192 characters", "texts")
        try:
            if sum(len(t.encode('utf-8')) for t in texts) > 65536:
                raise PreflightError("Maximum total input size is 65536 UTF-8 bytes", field)
        except UnicodeEncodeError:
            raise PreflightError("Input must be valid UTF-8", field)
        directory = Path(__file__).parent / "static_security"
        for name in ("worker.py", "canon_rules.json", "injection_rules.json"):
            if not (directory / name).is_file():
                raise PreflightError("Static scanner bundle unavailable", "service", "ServiceUnavailable")
        return {"action": action, "agent_id": agent_id, field: payload[field]}

    def _static_scan(self, payload: dict) -> dict:
        data = self._validate_static(payload)
        key = _load_signing_key()
        directory = Path(__file__).parent / "static_security"
        if not STATIC_WORKERS.acquire(blocking=False):
            raise PreflightError("Static scanner at bounded capacity", "service", "ServiceUnavailable")
        try:
            completed = subprocess.run(
                [sys.executable, "-I", "-S", str(directory / "worker.py")],
                input=json.dumps(data), text=True, capture_output=True,
                timeout=2, env={"LANG": "C.UTF-8"})
            if completed.returncode:
                raise PreflightError("Static scanner resource limit or execution failure", "service", "ServiceUnavailable")
            result = json.loads(completed.stdout)
        except subprocess.TimeoutExpired:
            raise PreflightError("Static scanner exceeded two-second execution budget", "service", "ServiceUnavailable")
        finally:
            STATIC_WORKERS.release()
        rule_file = "canon_rules.json" if data['action'] == 'scan_source' else "injection_rules.json"
        rules_sha = hashlib.sha256((directory / rule_file).read_bytes()).hexdigest()
        binding = _sha256(data)
        scanner = {"name": "Viridis bounded " + data['action'], "version": "1.0.0", "canon_digest": rules_sha}
        counts = {"indicators": len(result['findings']), "confirmed_vulnerabilities": 0}
        evidence = {"protocol": "viridis-static-security-evidence-v1", "action": data['action'],
                    "subject_agent_id": data['agent_id'], "input_sha256": binding,
                    "scanner": scanner, "result": result, "result_counts": counts,
                    "claim_boundary": STATIC_BOUNDARY, "input_redacted": True,
                    "provider_calls": 0, "runtime_tested": False}
        issued = _now()
        unsigned = {"protocol": PROTOCOL, "issuer_id": ISSUER_ID, "subject_agent_id": data['agent_id'],
                    "posture": "SCANNED", "coverage": [data['action'], "artifact-sha256:" + binding],
                    "scanner": scanner, "result_counts": counts, "claim_boundary": STATIC_BOUNDARY,
                    "evidence_sha256": _sha256(evidence), "issued_at": _iso(issued),
                    "expires_at": _iso(issued + timedelta(days=RECEIPT_TTL_DAYS))}
        receipt_id = "vsr_" + _sha256(unsigned)[:24]
        base = os.environ.get("PUBLIC_BASE", "https://mcp.viridisconservation.com").rstrip('/')
        receipt = {**unsigned, "receipt_id": receipt_id,
                   "evidence_url": base + "/security-preflight/receipts/" + receipt_id}
        record = {"status": "ok", "service": "viridis-static-security", "receipt": receipt,
                  "signature_b64": _b64url(key.sign(_stable(receipt).encode())), "evidence": evidence,
                  "verdict": "REVIEW_INDICATORS" if result['findings'] else "NO_INDICATORS",
                  "privacy": {"raw_inputs_stored": False, "raw_inputs_returned": False},
                  "market_import": {"automatic": False, "eligible": False},
                  "repeat": {"automatic": False, "input_sha256": binding,
                             "instruction": "Retain this result; buy a new scan only for changed inputs or rules, with a fresh quote and budget."}}
        self._store_receipt(record)
        return record

    def _issue_badge(self, key, receipt_id: str, manifest: dict,
                     issued: datetime,
                     server_budget: Optional[dict] = None) -> Optional[dict]:
        """B2/B3: a separate signed record for a PASSED scan only.

        Carries exactly {protocol, receipt_id, server, date, result}; no
        findings, counts, agent id, wallet or requester (I6). The original
        receipt is not modified. Returns None when the manifest has no
        public http(s) endpoint (nothing to name on a badge) or storage fails;
        a badge failure never fails the paid scan.
        """
        server = normalize_server_url(manifest.get("endpoint"))
        if not server:
            return None
        record = {"protocol": BADGE_PROTOCOL, "receipt_id": receipt_id,
                  "server": server, "date": issued.date().isoformat(),
                  "result": "passed"}
        if server_budget is not None:  # v2: adds only server-level budget + label
            record.update(protocol=BADGE_PROTOCOL_V2,
                          bit_budget=public_bit_budget(server_budget),
                          claim_label=CLAIM_LABEL)
        signed = {"badge": record,
                  "signature_b64": _b64url(key.sign(_stable(record).encode("utf-8")))}
        try:
            with self._receipt_lock:
                self._receipt_db.execute(
                    "INSERT INTO security_preflight_badges(receipt_id,record_json,created_at) "
                    "VALUES(?,?,?) ON CONFLICT(receipt_id) DO NOTHING",
                    (receipt_id, _stable(signed), _iso(_now())))
                self._receipt_db.commit()
        except sqlite3.Error:
            return None
        base = badge_base()
        svg, verify = f"{base}/badge/{receipt_id}.svg", f"{base}/verify/{receipt_id}"
        return {"receipt_id": receipt_id, "server": server, "date": record["date"],
                "svg_url": svg, "verify_url": verify,
                "markdown": f"[![Preflight passed · Viridis Security]({svg})]({verify})"}

    def badge_view(self, receipt_id: Any) -> dict:
        """B4 fail-closed verification for the public badge and verify page.

        Returns {"state":"passed", receipt_id, server, date} only when the id
        is well formed, a badge record exists, its fields are exactly the
        allowed set, its signature verifies under the current signing key,
        and the underlying receipt exists with a pass verdict. Everything
        else, including any exception, is {"state":"not_verified"}.
        """
        nv = {"state": "not_verified"}
        try:
            if not isinstance(receipt_id, str) or not BADGE_RECEIPT_ID_RE.fullmatch(receipt_id):
                return nv
            with self._receipt_lock:
                row = self._receipt_db.execute(
                    "SELECT record_json FROM security_preflight_badges WHERE receipt_id=?",
                    (receipt_id,)).fetchone()
            if not row:
                return nv
            signed = json.loads(row[0])
            record = signed["badge"]
            fields = set(record)
            v2 = record.get("protocol") == BADGE_PROTOCOL_V2
            if (fields != (_BADGE_V2_FIELDS if v2 else _BADGE_V1_FIELDS)
                    or record["protocol"] not in (BADGE_PROTOCOL, BADGE_PROTOCOL_V2)
                    or (v2 and (record["claim_label"] != CLAIM_LABEL
                                or not _valid_public_budget(record["bit_budget"])))
                    or record["receipt_id"] != receipt_id
                    or record["result"] != "passed"
                    or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", str(record["date"]))
                    or normalize_server_url(record["server"]) != record["server"]):
                return nv
            sig = signed["signature_b64"]
            _load_signing_key().public_key().verify(
                base64.urlsafe_b64decode(sig + "=" * (-len(sig) % 4)),
                _stable(record).encode("utf-8"))
            underlying = self._stored_receipt(receipt_id)
            if (not underlying or underlying.get("status") != "ok"
                    or underlying.get("evidence", {}).get("verdict") != "pass"
                    or underlying.get("receipt", {}).get("receipt_id") != receipt_id):
                return nv
            view = {"state": "passed", "receipt_id": receipt_id,
                    "server": record["server"], "date": record["date"]}
            if v2:
                view.update(bit_budget=record["bit_budget"],
                            claim_label=record["claim_label"])
            return view
        except Exception:
            return nv

    def _get_receipt(self, receipt_id: Any) -> dict:
        if not isinstance(receipt_id, str) or not receipt_id.startswith("vsr_"):
            raise PreflightError(
                "receipt_id must be a Viridis Security receipt id",
                "receipt_id")
        record = self._stored_receipt(receipt_id)
        if record is None:
            return {
                "status": "error",
                "error_type": "NotFound",
                "message": "receipt not found",
                "receipt_id": receipt_id,
            }
        return dict(record)

    @staticmethod
    def public_receipt_view(record: dict) -> dict:
        """Projection only: do not edit or re-sign historical receipt records."""
        if not isinstance(record, dict) or record.get('status') != 'ok':
            return {'status':'error', 'error_type':'NotFound' if isinstance(record,dict)
                    and record.get('error_type')=='NotFound' else 'ServiceUnavailable'}
        try:
            receipt = record['receipt']
            receipt_id = receipt['receipt_id']
            if not isinstance(receipt_id,str) or not re.fullmatch(r'vsr_[a-f0-9]{24}',receipt_id):
                raise ValueError('invalid stored ID')
            evidence = record.get('evidence',{})
            known_counts = {'checks','findings','warnings','passed','indicators','confirmed_vulnerabilities'}
            counts = receipt.get('result_counts',{})
            summary = {'result_counts':{key:value for key,value in counts.items()
                if key in known_counts and type(value) is int and 0 <= value <= 100000}}
            v2 = record.get('receipt_v2')
            if isinstance(v2, dict) and _valid_public_budget(
                    public_bit_budget(v2.get('capability_budget') or {})):
                summary['bit_budget'] = public_bit_budget(v2['capability_budget'])
                summary['claim_label'] = CLAIM_LABEL
            verdict = evidence.get('verdict',record.get('verdict'))
            if verdict in {'pass','review','fail','NO_INDICATORS','REVIEW_INDICATORS'}:
                summary['verdict'] = verdict
            return {'status':'ok','public_view_protocol':'viridis-security-public-view-v1',
                'receipt_id':receipt_id, 'summary':summary,
                'original_receipt_sha256':_sha256(receipt),
                'original_evidence_sha256':_sha256(evidence),
                'original_record_sha256':_sha256(record),
                'original_payload_disclosed':False, 'signature_verified':False,
                'verification_instruction':'Verify the signature on your original delivered record; this filtered public view is unsigned.'}
        except Exception:
            return {'status':'error','error_type':'ServiceUnavailable'}

    async def process(self, input_data: dict) -> dict:
        try:
            if not isinstance(input_data, dict):
                raise PreflightError(
                    "input_data must be an object", "input_data")
            action = input_data.get("action", "scan")
            if action in {"scan_source", "screen_injection"}:
                return await asyncio.to_thread(self._static_scan, input_data)
            if action == "scan":
                return self._scan(input_data)
            if action == "get_receipt":
                return self._get_receipt(input_data.get("receipt_id"))
            raise PreflightError(
                "unknown action; supported actions: "
                + ", ".join(sorted(self.KNOWN_ACTIONS)),
                "action")
        except PreflightError as exc:
            return {
                "status": "error",
                "error_type": exc.error_type,
                "field": exc.field,
                "message": str(exc),
                "claim_boundary": CLAIM_BOUNDARY,
            }
        except Exception as exc:  # fail closed without returning caller input
            return {
                "status": "error",
                "error_type": "InternalError",
                "message": (
                    "security preflight failed: " + type(exc).__name__),
                "claim_boundary": CLAIM_BOUNDARY,
            }

    async def health(self) -> dict:
        fingerprint = _signer_fingerprint()
        required = os.environ.get(
            "SECURITY_PREFLIGHT_REQUIRED", "0").strip().casefold() in {
                "1", "true", "yes", "on",
            }
        try:
            stored_receipts = self._stored_receipt_count()
            receipt_store_ready = True
        except sqlite3.Error:
            stored_receipts = 0
            receipt_store_ready = False
        ready = bool(fingerprint) and receipt_store_ready
        return {
            "status": "ok" if ready or not required else "degraded",
            "agent": "security-preflight-agent",
            "version": VERSION,
            "signer_required": required,
            "signer_ready": bool(fingerprint),
            "signer_public_key_sha256": fingerprint,
            "stored_receipts": stored_receipts,
            "receipt_store": (
                "memory" if self._receipt_db_path == ":memory:"
                else "persistent-sqlite"),
            "receipt_store_ready": receipt_store_ready,
            "raw_inputs_stored": False,
            "runtime_fetches_enabled": False,
            "change_aware_recheck": True,
        }

    def describe(self) -> dict:
        try:
            public_key = _b64url(_load_signing_key().public_key().public_bytes(
                encoding=serialization.Encoding.Raw,
                format=serialization.PublicFormat.Raw))
        except PreflightError:
            public_key = None
        return {
            "name": "security-preflight-agent",
            "version": VERSION,
            "description": (
                "Deterministic preflight of caller-supplied MCP manifests, "
                "tool schemas, policies, and sample inputs with signed, "
                "input-redacted receipts."),
            "capabilities": [
                "mcp-manifest-security-preflight",
                "tool-schema-analysis",
                "tool-authority-policy-check",
                "static-injection-indicator-scan",
                "signed-security-receipts",
                "persistent-public-receipts",
                "artifact-and-profile-digest-binding",
                "bounded-source-pattern-scan",
                "bounded-text-injection-screening",
            ],
            "inputs": [
                "agent_id", "subject_profile_sha256", "manifest", "policy",
                "sample_inputs",
            ],
            "outputs": [
                "verdict", "checks", "signed_receipt",
                "explicit_market_import_payload",
            ],
            "claim_boundary": CLAIM_BOUNDARY,
            "receipt_protocol": PROTOCOL,
            "receipt_v2_protocol": RECEIPT_V2_PROTOCOL,
            "claims_registry_sha256": CLAIMS_REGISTRY_SHA256,
            "claim_label": CLAIM_LABEL,
            "receipt_issuer_id": ISSUER_ID,
            "receipt_public_key_b64": public_key,
            "privacy": (
                "Raw supplied manifests, source and text are not stored in "
                "assessment records or returned as raw artifacts. Original "
                "signed deliveries retain subject identifiers, digests, findings "
                "and scanner metadata; diagnostic messages can repeat submitted "
                "tool and policy names verbatim. Public receipt reads use an "
                "unsigned filtered summary and original-record hashes, excluding "
                "those private fields and original signatures. Retain original "
                "delivery for signature verification. Never submit secrets. "
                "This does not promise anonymity or a deletion period."),
        }
