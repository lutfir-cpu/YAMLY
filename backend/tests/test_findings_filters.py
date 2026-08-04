from datetime import datetime, timedelta

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.controllers.findings import list_findings
from app.controllers.repositories import _severity_breakdown
from app.models import Base, Finding, Repository, ScanRun


def test_filters_findings_by_repository_and_scan():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    db = sessionmaker(bind=engine)()
    repos = [
        Repository(name="one", github_url="https://github.com/o/one"),
        Repository(name="two", github_url="https://github.com/o/two"),
    ]
    db.add_all(repos)
    db.flush()
    scans = [
        ScanRun(repository_id=repos[0].id, scanner_name="semgrep", pull_number=3),
        ScanRun(repository_id=repos[1].id, scanner_name="trivy", pull_number=4),
    ]
    db.add_all(scans)
    db.flush()
    db.add_all(
        [
            Finding(
                scan_run_id=scans[0].id,
                tool="semgrep",
                severity="HIGH",
                confidence="HIGH",
                description="first",
            ),
            Finding(
                scan_run_id=scans[1].id,
                tool="trivy",
                severity="LOW",
                confidence="HIGH",
                description="second",
            ),
        ]
    )
    db.commit()

    results = list_findings(
        repo_id=repos[0].id,
        scan_run_id=scans[0].id,
        pull_number=3,
        severity=None,
        status=None,
        tool=None,
        cwe=None,
        limit=100,
        offset=0,
        keyword=None,
        db=db,
    )
    assert [finding.description for finding in results.items] == ["first"]
    assert results.total == 1
    assert results.available_tools == ["semgrep"]
    assert results.severity_breakdown["high"] == 1

    empty = list_findings(
        repo_id=repos[0].id,
        scan_run_id=None,
        pull_number=4,
        severity=None,
        status=None,
        tool=None,
        cwe=None,
        limit=100,
        offset=0,
        keyword=None,
        db=db,
    )
    assert empty.items == []
    assert empty.total == 0


def test_findings_pagination_returns_every_item_without_duplicates():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    db = sessionmaker(bind=engine)()
    repo = Repository(name="repo", github_url="https://github.com/o/repo")
    db.add(repo)
    db.flush()
    scan = ScanRun(repository_id=repo.id, scanner_name="semgrep", pull_number=5)
    db.add(scan)
    db.flush()
    db.add_all([
        Finding(
            scan_run_id=scan.id,
            tool="semgrep" if index % 2 == 0 else "trivy",
            severity="MEDIUM" if index % 2 == 0 else "HIGH",
            confidence="HIGH",
            description=f"finding-{index}",
        )
        for index in range(128)
    ])
    db.commit()

    first = list_findings(repo.id, None, 5, None, None, None, None, 100, 0, None, db)
    second = list_findings(repo.id, None, 5, None, None, None, None, 100, 100, None, db)

    assert first.total == 128
    assert len(first.items) == 100
    assert first.has_more is True
    assert len(second.items) == 28
    assert second.has_more is False
    assert len({item.id for item in first.items + second.items}) == 128

    filtered = list_findings(repo.id, None, 5, "HIGH", None, "trivy", None, 100, 0, None, db)
    assert filtered.total == 64
    assert len(filtered.items) == 64
    assert filtered.available_tools == ["semgrep", "trivy"]
    assert filtered.severity_breakdown == {"critical": 0, "high": 64, "medium": 64, "low": 0}

    keyword = list_findings(repo.id, None, 5, None, None, None, None, 100, 0, "finding-127", db)
    assert keyword.total == 1
    assert keyword.items[0].description == "finding-127"

    excluded_tool = list_findings(repo.id, None, 5, None, None, None, None, 100, 0, "trivy", db)
    assert excluded_tool.total == 0


def test_latest_findings_use_workflow_run_and_attempt():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    db = sessionmaker(bind=engine)()
    repo = Repository(
        name="repo",
        github_url="https://github.com/o/repo",
        last_selected_pull_number=5,
    )
    db.add(repo)
    db.flush()
    now = datetime.utcnow()
    scans = [
        ScanRun(repository_id=repo.id, scanner_name="semgrep", pull_number=5,
                workflow_run_id=10, workflow_run_attempt=1, created_at=now),
        ScanRun(repository_id=repo.id, scanner_name="trivy", pull_number=5,
                workflow_run_id=20, workflow_run_attempt=1, created_at=now + timedelta(seconds=1)),
        ScanRun(repository_id=repo.id, scanner_name="semgrep", pull_number=5,
                workflow_run_id=20, workflow_run_attempt=2, created_at=now + timedelta(seconds=2)),
        ScanRun(repository_id=repo.id, scanner_name="zap", pull_number=5,
                workflow_run_id=20, workflow_run_attempt=2, created_at=now + timedelta(seconds=2)),
    ]
    db.add_all(scans)
    db.flush()
    db.add_all([
        Finding(scan_run_id=scan.id, tool=scan.scanner_name, severity="HIGH",
                confidence="HIGH", description=f"finding-{index}")
        for index, scan in enumerate(scans)
    ])
    db.commit()

    params = dict(
        repo_id=repo.id,
        scan_run_id=None,
        pull_number=5,
        severity=None,
        status=None,
        tool=None,
        cwe=None,
        limit=100,
        offset=0,
        keyword=None,
        db=db,
    )
    latest = list_findings(**params, latest_only=True)
    assert {item.description for item in latest.items} == {"finding-2", "finding-3"}
    assert latest.available_tools == ["semgrep", "zap"]
    assert latest.severity_breakdown["high"] == 2
    assert _severity_breakdown(repo)["high"] == 2

    history = list_findings(**params, latest_only=False)
    assert history.total == 4
    exact = list_findings(
        repo_id=repo.id,
        scan_run_id=scans[0].id,
        pull_number=5,
        severity=None,
        status=None,
        tool=None,
        cwe=None,
        limit=100,
        offset=0,
        keyword=None,
        latest_only=True,
        db=db,
    )
    assert [item.description for item in exact.items] == ["finding-0"]


def test_latest_findings_fall_back_to_head_sha_for_legacy_rows():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    db = sessionmaker(bind=engine)()
    repo = Repository(name="repo", github_url="https://github.com/o/repo")
    db.add(repo)
    db.flush()
    old = ScanRun(repository_id=repo.id, scanner_name="semgrep", pull_number=5, head_sha="old")
    latest = ScanRun(repository_id=repo.id, scanner_name="trivy", pull_number=5, head_sha="new")
    db.add_all([old, latest])
    db.flush()
    db.add_all([
        Finding(scan_run_id=old.id, tool="semgrep", severity="LOW", confidence="HIGH", description="old"),
        Finding(scan_run_id=latest.id, tool="trivy", severity="HIGH", confidence="HIGH", description="new"),
    ])
    db.commit()

    result = list_findings(
        repo_id=repo.id,
        scan_run_id=None,
        pull_number=5,
        severity=None,
        status=None,
        tool=None,
        cwe=None,
        limit=100,
        offset=0,
        keyword=None,
        latest_only=True,
        db=db,
    )
    assert [item.description for item in result.items] == ["new"]
