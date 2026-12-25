import uuid
from dataclasses import replace
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from typing import Literal

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from llm_gateway.catalog import load_catalog
from llm_gateway.schemas.chat import Usage
from llm_gateway.tenants.auth import Principal
from llm_gateway.usage.record import UsageEvent
from llm_gateway.usage.repository import PostgresUsageRepository, UsageRow
from tests.tenants.support import run_admin
from tests.usage.test_writer import sample_record

pytestmark = pytest.mark.db


async def test_insert_round_trips_numeric_exactly_and_preserves_original_price(
    migrated_database: str,
) -> None:
    engine = create_async_engine(migrated_database)
    repository = PostgresUsageRepository(async_sessionmaker(engine, expire_on_commit=False))
    record = await _linked_record(migrated_database)
    priced = replace(
        record,
        cost_usd=Decimal("0.000000000123"),
        attempt=3,
        alias="fast",
        fallback_from="groq/openai/gpt-oss-20b",
    )
    try:
        await repository.insert([priced])
        async with repository.sessions() as session:
            stored = await session.scalar(select(UsageRow).where(UsageRow.id == priced.id))
        assert stored is not None
        assert stored.cost_usd == Decimal("0.000000000123")
        assert stored.catalog_version == priced.catalog_version
        assert stored.organization_id == priced.organization_id
        assert stored.created_at.tzinfo is not None
        assert stored.stream is False
        assert stored.alias == "fast"
        assert stored.attempt == 3
        assert stored.fallback_from == "groq/openai/gpt-oss-20b"

        changed_price = replace(
            priced, id=uuid.uuid4(), catalog_version="next-version", cost_usd=Decimal("0.5")
        )
        await repository.insert([changed_price])
        async with repository.sessions() as session:
            original = await session.scalar(
                select(UsageRow.cost_usd).where(UsageRow.id == priced.id)
            )
        assert original == Decimal("0.000000000123")
    finally:
        await engine.dispose()


async def test_announced_future_rate_does_not_reprice_historical_rows(
    migrated_database: str,
) -> None:
    engine = create_async_engine(migrated_database)
    repository = PostgresUsageRepository(async_sessionmaker(engine, expire_on_commit=False))
    linked = await _linked_record(migrated_database)
    catalog = load_catalog()
    price = catalog.find("gemini", "gemini-3.8-flash", "chat")
    assert price is not None
    principal = Principal(linked.organization_id, linked.team_id, linked.key_id)
    usage = Usage(prompt_tokens=10, completion_tokens=2, total_tokens=12)
    old = UsageEvent(
        principal,
        "old-rate",
        price,
        catalog,
        "chat",
        False,
        requested_at=datetime(2026, 12, 31, 23, 59, 59, tzinfo=UTC),
    )
    new = UsageEvent(
        principal,
        "new-rate",
        price,
        catalog,
        "chat",
        False,
        requested_at=datetime(2027, 1, 1, tzinfo=UTC),
    )
    old.usage = new.usage = usage
    try:
        await repository.insert([old.finish(1, 1)])
        await repository.insert([new.finish(1, 1)])
        async with repository.sessions() as session:
            rows = (
                await session.execute(
                    select(UsageRow.request_id, UsageRow.cost_usd).where(
                        UsageRow.organization_id == linked.organization_id
                    )
                )
            ).all()

        assert dict(rows) == {
            "old-rate": Decimal("0.000015000000"),
            "new-rate": Decimal("0.000030000000"),
        }
    finally:
        await engine.dispose()


async def test_usage_cli_reports_aggregated_cost_and_missing_counts(
    migrated_database: str,
) -> None:
    from llm_gateway.tenants.models import Organization

    engine = create_async_engine(migrated_database)
    repository = PostgresUsageRepository(async_sessionmaker(engine, expire_on_commit=False))
    record = await _linked_record(migrated_database)
    try:
        await repository.insert(
            [
                record,
                replace(record, id=uuid.uuid4(), cost_status="stream_incomplete", cost_usd=None),
            ]
        )
        async with repository.sessions() as session:
            org = await session.scalar(
                select(Organization.name).where(Organization.id == record.organization_id)
            )
        assert org is not None

        report = run_admin(
            migrated_database,
            "usage",
            org,
            "--team",
            "team",
            "--group-by",
            "model",
            "--since",
            record.created_at.date().isoformat(),
            "--until",
            record.created_at.date().isoformat(),
        )

        assert "requests=2" in report
        assert "stream_incomplete=1" in report
        assert "cost_usd=0.000000001234" in report
    finally:
        await engine.dispose()


async def test_usage_cli_reports_cache_hits_and_savings(migrated_database: str) -> None:
    from llm_gateway.tenants.models import Organization

    engine = create_async_engine(migrated_database)
    repository = PostgresUsageRepository(async_sessionmaker(engine, expire_on_commit=False))
    record = await _linked_record(migrated_database)
    cached = replace(
        record,
        outcome="cache_hit",
        cost_status="cached",
        cost_usd=Decimal(0),
        saved_usd=Decimal("0.000000001234"),
    )
    try:
        await repository.insert([cached])
        async with repository.sessions() as session:
            org = await session.scalar(
                select(Organization.name).where(Organization.id == cached.organization_id)
            )
        assert org is not None

        report = run_admin(migrated_database, "usage", org, "--group-by", "team")

        assert "cache_hits=1" in report
        assert "cost_usd=0.000000000000" in report
        assert "0E-12" not in report
        assert "saved_usd=0.000000001234" in report
    finally:
        await engine.dispose()


@pytest.mark.parametrize("group_by", ["team", "key", "model", "day"])
async def test_sql_report_aggregates_by_each_group_and_counts_missing_costs(
    migrated_database: str,
    group_by: Literal["team", "key", "model", "day"],
) -> None:
    engine = create_async_engine(migrated_database)
    repository = PostgresUsageRepository(async_sessionmaker(engine, expire_on_commit=False))
    record = await _linked_record(migrated_database)
    second = replace(
        record,
        id=uuid.uuid4(),
        request_id="next",
        cost_usd=None,
        cost_status="usage_missing",
        prompt_tokens=None,
    )
    try:
        await repository.insert([record, second])
        report = await repository.report(
            record.organization_id.hex,
            None,
            record.created_at.date(),
            record.created_at.date(),
            group_by,
        )
        # report uses organization names, not UUIDs
        assert report == []
        from sqlalchemy import select

        from llm_gateway.tenants.models import Organization

        async with repository.sessions() as session:
            org = await session.scalar(
                select(Organization.name).where(Organization.id == record.organization_id)
            )
        assert org is not None
        report = await repository.report(
            org, None, record.created_at.date(), record.created_at.date(), group_by
        )

        assert len(report) == 1
        assert report[0]["requests"] == 2
        assert report[0]["usage_missing"] == 1
        assert report[0]["tokens_incomplete"] is True
        assert report[0]["cost_usd"] == record.cost_usd
        assert report[0]["prompt_tokens"] == record.prompt_tokens
        assert await repository.report(org, "not-this-team", None, None, group_by) == []
        assert (
            await repository.report(
                org, None, record.created_at.date() + timedelta(days=1), None, group_by
            )
            == []
        )
    finally:
        await engine.dispose()


async def test_unpriced_receipt_round_trips_and_is_counted_separately(
    migrated_database: str,
) -> None:
    from llm_gateway.tenants.models import Organization

    linked = await _linked_record(migrated_database)
    receipt = replace(
        linked, provider="nvidia", model="moonshotai/kimi-k3", cost_status="unpriced", cost_usd=None
    )
    engine = create_async_engine(migrated_database)
    repository = PostgresUsageRepository(async_sessionmaker(engine, expire_on_commit=False))
    try:
        await repository.insert([receipt])
        async with repository.sessions() as session:
            stored = await session.scalar(select(UsageRow).where(UsageRow.id == receipt.id))
            org = await session.scalar(
                select(Organization.name).where(Organization.id == receipt.organization_id)
            )
        assert stored is not None
        assert stored.cost_usd is None
        assert stored.prompt_tokens == 2
        assert org is not None
        rows = await repository.report(org, None, None, None, "model")
        assert rows[0]["unpriced"] == 1
        assert rows[0]["usage_missing"] == 0
        assert rows[0]["cost_usd"] is None
    finally:
        await engine.dispose()


async def test_grouped_embedding_savings_and_cursor_pages(migrated_database: str) -> None:
    from llm_gateway.tenants.models import Organization

    record = await _linked_record(migrated_database)
    engine = create_async_engine(migrated_database)
    repo = PostgresUsageRepository(async_sessionmaker(engine, expire_on_commit=False))
    hit = replace(
        record,
        outcome="cache_hit",
        endpoint="embeddings",
        completion_tokens=None,
        cost_usd=Decimal(0),
        cost_status="cached",
        saved_usd=Decimal("1.23"),
    )
    try:
        await repo.insert(
            [
                hit,
                replace(hit, id=uuid.uuid4(), saved_usd=None),
                replace(
                    hit,
                    id=uuid.uuid4(),
                    model="Älpha",
                    created_at=hit.created_at + timedelta(days=1),
                ),
            ]
        )
        async with repo.sessions() as session:
            org = await session.scalar(
                select(Organization.name).where(Organization.id == record.organization_id)
            )
        assert org is not None
        team = (await repo.report(org, None, None, date.max, "team"))[0]
        assert (team["cache_hits"], team["unpriced_cache_hits"], team["saved_usd"]) == (
            3,
            1,
            Decimal("2.46"),
        )
        assert team["tokens_incomplete"] is False
        for group in ("model", "day"):
            all_rows = await repo.report(org, None, None, date.max, group)
            first = await repo.report(org, None, None, date.max, group, limit=1)
            second = await repo.report(
                org, None, None, date.max, group, cursor=str(first[0]["group"]), limit=1
            )
            assert len(all_rows) == 2
            assert first + second == all_rows
    finally:
        await engine.dispose()


async def _linked_record(database_url: str):
    from llm_gateway.tenants.repository import PostgresKeyRepository

    engine = create_async_engine(database_url)
    try:
        keys = PostgresKeyRepository(async_sessionmaker(engine, expire_on_commit=False))
        name = f"usage-{uuid.uuid4().hex}"
        key_id = uuid.uuid4().hex[:12]
        org = await keys.create_org(name)
        team = await keys.create_team(name, "team")
        await keys.create_key(name, "team", "key", key_id, b"x" * 32, None)
        return replace(
            sample_record(),
            organization_id=org.id,
            team_id=team.id,
            key_id=key_id,
            cost_usd=Decimal("0.000000001234"),
            cost_status="priced",
            prompt_tokens=2,
            completion_tokens=3,
            created_at=datetime.now(UTC),
        )
    finally:
        await engine.dispose()
