"""Store policy provenance for the explicit ME testnet budget profile (eip155:400).

This storage constraint does not authorize a network. AppConfig production
allowlists remain unchanged; BudgetAppConfig selects one test network.
"""
from alembic import op
import sqlalchemy as sa

revision = "20261126_0024"
down_revision = "20261003_0023"
branch_labels = None
depends_on = None

CONSTRAINT = "ck_policy_decision_chain_canonical"
OLD = "chain IS NULL OR chain IN ('eip155:137', 'eip155:8453', 'eip155:80002', 'eip155:10143', 'eip155:31337')"
NEW = (
    "chain IS NULL OR chain IN "
    "('eip155:137', 'eip155:8453', 'eip155:80002', 'eip155:10143', 'eip155:31337', 'eip155:400')"
)


def _replace(expression):
    with op.batch_alter_table("policy_decisions") as batch:
        batch.drop_constraint(CONSTRAINT, type_="check")
        batch.create_check_constraint(CONSTRAINT, expression)


def upgrade():
    _replace(NEW)


def downgrade():
    count = op.get_bind().execute(sa.text(
        "SELECT COUNT(*) FROM policy_decisions WHERE chain = 'eip155:400'"
    )).scalar_one()
    if count:
        raise RuntimeError("archive ME testnet policy records before downgrade; no records were deleted")
    _replace(OLD)
