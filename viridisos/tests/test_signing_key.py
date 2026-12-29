"""The mark cannot be forged from public source, and an attestation is never a certification."""
import os
import stat
import subprocess
import sys
from dataclasses import asdict
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from certification import attestation as att  # noqa: E402
from integration.certifier_bridge import _REQUIRED_CLAIM_FIELDS  # noqa: E402
from integration.mark import ATTESTATION_MARK, MARK  # noqa: E402
from integration.mcp_tools import call_tool  # noqa: E402
from integration.trust_root import TrustRoot  # noqa: E402

CLAIM = {name: "x" for name in _REQUIRED_CLAIM_FIELDS}


@pytest.fixture(autouse=True)
def clean(monkeypatch):
    monkeypatch.delenv(att.SECRET_ENV, raising=False)
    monkeypatch.delenv(att.SECRET_FILE_ENV, raising=False)


def verify(root, env, **kw):
    return call_tool("viridis_verify_mark", {"envelope": env, **kw}, root=root)


def test_the_old_public_key_forges_nothing():
    forger = TrustRoot(signer=att.HmacSigner(secret=b"viridisos-dev-key", key_id=TrustRoot().key_id))
    for profile, mark in (("conservation-claim", MARK), ("agent-attestation", ATTESTATION_MARK)):
        from integration.mark import issue_envelope
        assert verify(TrustRoot(), asdict(issue_envelope(forger, profile, CLAIM)))["valid"] is False
    assert "viridisos-dev-key" not in (ROOT / "certification/attestation.py").read_text()


def test_an_attested_event_cannot_be_relabelled_as_a_certificate():
    root = TrustRoot()
    env = call_tool("viridis_agent_attestation", {"event": CLAIM}, root=root)["envelope"]
    assert env["mark"] == ATTESTATION_MARK != MARK
    good = verify(root, env)
    assert good["valid"] is True and "not checked" in good["meaning"]
    assert verify(root, env, profile="conservation-claim")["valid"] is False
    for change in ({"mark": MARK}, {"profile": "conservation-claim"},
                   {"mark": MARK, "profile": "conservation-claim"}, {"profile": "nope"}):
        assert verify(root, {**env, **change}, profile="")["valid"] is False, change
        assert verify(root, {**env, **change}, profile="conservation-claim")["valid"] is False, change


def test_no_configuration_gives_each_process_its_own_key():
    code = "from certification.attestation import HmacSigner as H; print(H().key_id, H().key_id)"
    ids = [subprocess.run([sys.executable, "-c", code], cwd=ROOT, capture_output=True, text=True, check=True)
           .stdout.split() for _ in range(2)]
    assert ids[0][0] == ids[0][1] and ids[0][0] != ids[1][0]


def test_key_file_is_private_created_once_and_survives_a_restart(tmp_path, monkeypatch):
    path = tmp_path / "k"
    monkeypatch.setenv(att.SECRET_FILE_ENV, str(path))
    first = att.HmacSigner()
    assert stat.S_IMODE(os.stat(path).st_mode) == 0o600 and len(path.read_text()) == 64
    assert att.HmacSigner().verify(b"p", first.sign(b"p"))
    assert path.read_text() not in first.key_id


def test_unusable_key_is_an_error_not_a_fallback(tmp_path, monkeypatch):
    path = tmp_path / "k"; path.write_text("short")
    monkeypatch.setenv(att.SECRET_FILE_ENV, str(path))
    with pytest.raises(ValueError):
        att.HmacSigner()
    monkeypatch.setenv(att.SECRET_ENV, "short")
    with pytest.raises(ValueError):
        att.HmacSigner()
