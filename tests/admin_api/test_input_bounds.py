import pytest
from sqlalchemy.ext.asyncio import async_sessionmaker

from llm_gateway.admin.cli import execute, parser
from llm_gateway.admin.service.service import AdminService
from llm_gateway.tenants.repository import PostgresKeyRepository


@pytest.mark.parametrize(("amount", "alert"), [("NaN", "0.8"), ("10", "NaN")])
async def test_cli_rejects_nonfinite_budget_before_database_access(amount: str, alert: str) -> None:
    args = parser().parse_args(["set-budget", "org", "team", amount, "--alert-at", alert])
    with pytest.raises(ValueError, match="Budget"):
        await execute(args, PostgresKeyRepository(async_sessionmaker()), b"test")


async def test_unrepresentable_expiry_is_a_validation_error() -> None:
    admin = AdminService(async_sessionmaker(), b"test", "test")
    with pytest.raises(ValueError, match="expires_in_days"):
        await admin.create_key("org", "team", "name", 10**12)
