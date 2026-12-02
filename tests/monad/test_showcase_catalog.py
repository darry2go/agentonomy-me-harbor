"""Without the multi-service opt-in, showcase services are listed and quoted
but Core refuses to pay for anything outside its single-resource allowlist;
the reconciliation service still pays once."""
from __future__ import annotations

import json
import os
from pathlib import Path
import subprocess
import sys

SHOWCASE_IDS = {"cashflow-summary-v1", "anomaly-audit-v1", "category-insights-v1", "cashflow-forecast-v1"}

ROOT = Path(__file__).resolve().parents[2]
RUNNER = Path(__file__).with_name("fixtures") / "showcase_catalog_scenario.py"


def _scenario(tmp_path: Path, mode: str = "deny") -> dict:
    env = {key: value for key, value in os.environ.items() if key in {"PATH", "HOME", "TMPDIR", "LANG", "LC_ALL"}}
    env["PYTHONPATH"] = os.pathsep.join(str(path) for path in (
        ROOT / "apps" / "marketplace", ROOT, ROOT / "apps" / "facilitator", ROOT / "apps" / "core",
        ROOT / "apps" / "node", ROOT / "tests" / "monad" / "fixtures"))
    completed = subprocess.run([sys.executable, str(RUNNER), mode, str(tmp_path)], cwd=ROOT, env=env,
                               capture_output=True, text=True, timeout=240, check=False)
    assert completed.returncode == 0, completed.stderr[-8000:]
    return json.loads(completed.stdout.strip().splitlines()[-1])


def test_outside_mandate_services_are_refused_without_any_payment(tmp_path: Path):
    result = _scenario(tmp_path)
    catalog = result["catalog"]
    assert set(catalog) == SHOWCASE_IDS | {"csv-reconciliation-v1"}
    assert catalog["csv-reconciliation-v1"]["within_mandate"] is True
    assert all(catalog[key]["within_mandate"] is False for key in SHOWCASE_IDS)
    assert all(item["input_format"].startswith("CSV:") for item in catalog.values())
    assert len(result["denied"]) == len(SHOWCASE_IDS)
    for attempt in result["denied"]:
        assert attempt["first"] == ["confirmation_required", "RISK_PROVIDER_DENIED", None], attempt
        assert attempt["again"] == ["confirmation_required", "RISK_PROVIDER_DENIED", True], attempt
    before, after_denied, after_mandated = result["nonce"]
    assert after_denied == before, "a refused purchase must not broadcast anything"
    assert result["used"] == "0.00" and result["reserved"] == "0.00"
    assert result["mandated_state"] in {"payment_submitted", "delivered"}
    assert after_mandated == before + 1


def test_hosted_runtime_does_not_get_the_showcase_catalog(tmp_path: Path):
    assert _scenario(tmp_path, "mro") == {"hosted": False, "showcase": True}


def test_public_market_worker_uses_the_showcase_runtime():
    source = (ROOT / "examples/monad_commerce/public_market_worker.py").read_text()
    assert "ShowcaseCommerceRuntime(" in source and "PublicCommerceRuntime(" not in source
