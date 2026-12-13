"""The live probe is a fresh caller each UTC day, so a daily check never
spends a monthly free tier (Regulatory Radar gives 20 a month)."""
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import fleet_live_probe  # noqa: E402


def test_probe_ua_names_the_utc_day_and_stays_a_synthetic_probe():
    ua = fleet_live_probe.UA
    assert ua.startswith("viridis-fleet-probe/1.0 (+synthetic health check")
    assert "exclude from usage stats" in ua
    assert time.strftime("day %Y-%m-%d", time.gmtime()) in ua
