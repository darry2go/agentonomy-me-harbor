"""End to end on local Anvil: with the multi-service opt-in each allowlisted
service is paid once at its own price and delivers its own result; the
outside service is refused with nothing broadcast; replays never pay again."""
from __future__ import annotations

import json
import os
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
RUNNER = Path(__file__).with_name("fixtures") / "multi_service_scenario.py"
PRICES = {"csv-reconciliation-v1": "1000", "cashflow-summary-v1": "2000", "anomaly-audit-v1": "3000",
          "category-insights-v1": "5000"}


def _scenario(tmp_path: Path) -> dict:
    env = {key: value for key, value in os.environ.items() if key in {"PATH", "HOME", "TMPDIR", "LANG", "LC_ALL"}}
    env["PYTHONPATH"] = os.pathsep.join(str(path) for path in (
        ROOT / "apps" / "marketplace", ROOT, ROOT / "apps" / "facilitator", ROOT / "apps" / "core",
        ROOT / "apps" / "node", ROOT / "tests" / "monad" / "fixtures"))
    completed = subprocess.run([sys.executable, str(RUNNER), str(tmp_path)], cwd=ROOT, env=env,
                               capture_output=True, text=True, timeout=300, check=False)
    assert completed.returncode == 0, completed.stderr[-8000:]
    return json.loads(completed.stdout.strip().splitlines()[-1])


def test_every_allowlisted_service_pays_once_and_delivers(tmp_path: Path):
    result = _scenario(tmp_path)
    assert result["catalog"] == {**{key: True for key in PRICES}, "cashflow-forecast-v1": False}

    assert result["outside"] == [["confirmation_required", "RISK_PROVIDER_DENIED", None]]
    before, after_outside, after_buys, after_replays = result["nonce"]
    assert after_outside == before, "the refused service must not broadcast"

    bought = result["bought"]
    assert set(bought) == set(PRICES)
    for offering_id, item in bought.items():
        assert item["amount"] == item["paid"] == PRICES[offering_id], item
        assert item["submitted"] == "payment_submitted" and item["state"] == "delivered", item
        assert item["verified"] is True
    assert len({item["tx"] for item in bought.values()}) == 4
    assert after_buys == before + 4

    assert "net_totals" in bought["csv-reconciliation-v1"]["result_keys"]
    assert bought["cashflow-summary-v1"]["result"]["totals"]["net"] == "-1360.00"
    audit = bought["anomaly-audit-v1"]["result"]
    assert audit["possible_double_charges"][0]["transaction_ids"] == ["2", "3"]
    assert [item["transaction_id"] for item in audit["large_amounts"]] == ["4"]
    assert bought["category-insights-v1"]["result"]["categories"][0]["category"] == "equipment"
    for item in bought.values():
        assert item["result"]["settlement_mode"] == "local_anvil" and item["result"]["real_funds"] is False

    assert result["replays"] == {key: ["delivered", item["tx"]] for key, item in bought.items()}
    assert after_replays == after_buys, "replaying delivered orders must not pay again"
    assert result["owner_spent"] == 11000
    assert result["used"] == "0.011" and result["reserved"] == "0.00"
    assert result["deliveries"] == 4
