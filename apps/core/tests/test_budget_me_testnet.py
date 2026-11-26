"""Core budget profile for the explicit ME testnet (chain 400)."""
from __future__ import annotations

from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import text

from services.action_policy_repository import ActionPolicyRepository
from services.funding_service.budget_service import expected_budget_finality_kind
from shared.budget_config import BudgetAppConfig

TOKEN = "0x" + "11" * 20
CONTRACT = "0x" + "22" * 20
PAYEE = "0x" + "33" * 20
ME_EVM = "http://118.175.0.249:8545"
ME_COMET = "https://beta-hub-26657.explorer-testnet.me"


def _me_config(**changes):
    values = dict(
        budget_mode="me_testnet",
        budget_network="eip155:400",
        budget_chain_id=400,
        budget_rpc_urls=(ME_EVM, ME_COMET),
        budget_token_address=TOKEN,
        budget_contract_address=CONTRACT,
        budget_payee_address=PAYEE,
        budget_allowed_merchant_ids=("merchant_1",),
        budget_allowed_resources=("https://merchant.example/api",),
        clink_receipt_signing_key="budget-receipt-signing-key-012345678901234567890",
    )
    return BudgetAppConfig(**(values | changes))


def test_me_testnet_profile_keeps_evm_and_cometbft_urls_in_order():
    config = _me_config()
    assert config.budget_mode == "me_testnet"
    assert config.allowed_evm_networks == ("eip155:400",)
    assert config.budget_rpc_urls == (ME_EVM, ME_COMET)
    # Reads that use a single URL go to the EVM JSON-RPC, never to CometBFT.
    assert config.rpc_url_for("eip155:400") == ME_EVM


@pytest.mark.parametrize("changes", [
    {"budget_chain_id": 10143, "budget_network": "eip155:10143"},
    {"budget_network": "eip155:10143"},
    {"budget_rpc_urls": (ME_EVM,)},
    {"budget_rpc_urls": ()},
    {"budget_rpc_urls": (ME_EVM, ME_COMET, "https://third.example")},
])
def test_me_testnet_profile_fails_closed(changes):
    with pytest.raises(ValueError):
        _me_config(**changes)


def test_existing_modes_are_unchanged():
    with pytest.raises(ValueError):
        _me_config(budget_mode="monad_testnet")  # still requires chain 10143
    with pytest.raises(ValueError):
        _me_config(budget_mode="mainnet")


def test_each_mode_expects_its_own_finality_kind():
    assert expected_budget_finality_kind("local_anvil") == "local"
    assert expected_budget_finality_kind("monad_testnet") == "monad_verified"
    assert expected_budget_finality_kind("me_testnet") == "me_cometbft"
    with pytest.raises(ValueError):
        expected_budget_finality_kind("mainnet")


def _payload(identifier, chain):
    return dict(policy_decision_id=identifier, action_id="act", user_id="user", agent_id="agent",
                action_type="marketplace_purchase", decision="approved", target_address="0x" + "11" * 20,
                chain=chain, evaluated_at="2026-11-26T00:00:00Z")


def test_policy_storage_accepts_me_testnet_but_not_arbitrary_chains(tmp_path):
    repo = ActionPolicyRepository(f'sqlite+pysqlite:///{tmp_path / "core.sqlite3"}')
    repo.create_policy_decision(_payload("me", "eip155:400"))
    assert repo.policy_decision("me")["chain"] == "eip155:400"
    with pytest.raises(ValueError):
        repo.create_policy_decision(_payload("wrong", "eip155:4000"))


def test_me_migration_refuses_downgrade_that_would_orphan_me_records(tmp_path):
    root = Path(__file__).resolve().parents[1]
    database = tmp_path / "migrate.sqlite3"
    cfg = Config(str(root / "alembic.ini"))
    cfg.set_main_option("script_location", str(root / "migrations"))
    cfg.set_main_option("sqlalchemy.url", f"sqlite+pysqlite:///{database}")
    command.upgrade(cfg, "20261003_0023")
    repo = ActionPolicyRepository(f"sqlite+pysqlite:///{database}")
    repo.create_policy_decision(_payload("monad", "eip155:10143"))
    with pytest.raises(ValueError):
        repo.create_policy_decision(_payload("too_early", "eip155:400"))
    command.upgrade(cfg, "head")
    repo.create_policy_decision(_payload("me", "eip155:400"))
    with pytest.raises(RuntimeError, match="ME testnet policy records"):
        command.downgrade(cfg, "20261003_0023")
    assert repo.policy_decision("me")["chain"] == "eip155:400"
    with repo.engine.begin() as connection:
        connection.execute(text("DELETE FROM policy_decisions WHERE policy_decision_id='me'"))
    command.downgrade(cfg, "20261003_0023")
    assert repo.policy_decision("monad")["chain"] == "eip155:10143"
