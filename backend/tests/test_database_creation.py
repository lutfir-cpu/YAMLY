import pytest
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.exc import IntegrityError

from app.models import database


EXPECTED_TABLES = {
    "repositories",
    "scan_runs",
    "findings",
    "recommendations",
    "pr_reviews",
    "polling_settings",
    "attack_attempts",
    "patch_attempts",
}


def test_init_db_creates_complete_schema(monkeypatch):
    engine = create_engine("sqlite:///:memory:")
    monkeypatch.setattr(database, "engine", engine)

    database.init_db()

    inspector = inspect(engine)
    assert EXPECTED_TABLES == set(inspector.get_table_names())
    repository_columns = {
        column["name"] for column in inspector.get_columns("repositories")
    }
    assert {
        "github_repository_id",
        "default_branch",
        "validated_at",
        "configured_workflow_scanners",
        "workflow_configured_at",
    } <= repository_columns
    scan_columns = {
        column["name"] for column in inspector.get_columns("scan_runs")
    }
    assert {"workflow_run_id", "workflow_run_attempt"} <= scan_columns

    with engine.begin() as connection:
        connection.execute(
            text(
                "INSERT INTO repositories "
                "(name, github_url, github_repository_id, polling_enabled) "
                "VALUES ('one', 'https://github.com/owner/one', 123, 1)"
            )
        )
        with pytest.raises(IntegrityError):
            connection.execute(
                text(
                    "INSERT INTO repositories "
                    "(name, github_url, github_repository_id, polling_enabled) "
                    "VALUES ('two', 'https://github.com/owner/two', 123, 1)"
                )
            )
