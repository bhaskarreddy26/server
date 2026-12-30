import asyncio
import json
import logging
import sys

from utils.dispatcher import dispatch_event
from utils.logging_file import (
    extract_webhook_metadata,
    get_build_version,
    log_webhook_event,
    logger,
)


def test_get_build_version_precedence(monkeypatch):
    for var in ("BUILD_VERSION", "GIT_COMMIT_SHA", "APP_VERSION"):
        monkeypatch.delenv(var, raising=False)
    assert get_build_version() == "unknown"

    monkeypatch.setenv("APP_VERSION", "1.0.0")
    assert get_build_version() == "1.0.0"

    monkeypatch.setenv("GIT_COMMIT_SHA", "abc1234")
    assert get_build_version() == "abc1234"

    monkeypatch.setenv("BUILD_VERSION", "2026.07.08-1")
    assert get_build_version() == "2026.07.08-1"


def test_extract_webhook_metadata_issue_and_pr():
    issue_payload = {
        "action": "opened",
        "repository": {"full_name": "CodeForGoodTech/server"},
        "issue": {"number": 230},
    }
    assert extract_webhook_metadata(issue_payload) == {
        "action": "opened",
        "repository": "CodeForGoodTech/server",
        "issue_number": 230,
    }

    pr_payload = {
        "action": "closed",
        "repository": {"full_name": "CodeForGoodTech/server"},
        "pull_request": {"number": 360},
    }
    assert extract_webhook_metadata(pr_payload) == {
        "action": "closed",
        "repository": "CodeForGoodTech/server",
        "pr_number": 360,
    }

    assert extract_webhook_metadata(None) == {}
    assert extract_webhook_metadata({}) == {}


def test_logger_has_stdout_stream_handler():
    assert any(
        isinstance(h, logging.StreamHandler) and getattr(h, "stream", None) is sys.stdout
        for h in logger.handlers
    )


def test_log_webhook_event_emits_searchable_json(monkeypatch):
    monkeypatch.setenv("BUILD_VERSION", "build-42")
    captured = []

    class CaptureHandler(logging.Handler):
        def emit(self, record):
            captured.append(self.format(record))

    handler = CaptureHandler()
    handler.setFormatter(logging.Formatter("%(message)s"))
    logger.addHandler(handler)
    try:
        log_webhook_event(
            "webhook_received",
            event_type="issues",
            delivery_id="deliv-123",
            payload={
                "action": "opened",
                "repository": {"full_name": "CodeForGoodTech/server"},
                "issue": {"number": 230},
            },
            status="ok",
        )
    finally:
        logger.removeHandler(handler)

    assert len(captured) == 1
    parsed = json.loads(captured[0])
    assert parsed["stage"] == "webhook_received"
    assert parsed["build_version"] == "build-42"
    assert parsed["event_type"] == "issues"
    assert parsed["delivery_id"] == "deliv-123"
    assert parsed["repository"] == "CodeForGoodTech/server"
    assert parsed["action"] == "opened"
    assert parsed["issue_number"] == 230
    assert parsed["status"] == "ok"


def test_dispatch_event_logs_error_for_unknown_event(monkeypatch):
    monkeypatch.setenv("BUILD_VERSION", "build-99")
    captured = []

    class CaptureHandler(logging.Handler):
        def emit(self, record):
            captured.append((record.levelno, record.getMessage()))

    handler = CaptureHandler()
    logger.addHandler(handler)
    try:
        result = asyncio.run(
            dispatch_event(
                "nonexistent_event",
                {"action": "ping", "repository": {"full_name": "org/repo"}},
                None,
                delivery_id="deliv-err-1",
            )
        )
    finally:
        logger.removeHandler(handler)

    assert result == "Import Error"
    assert len(captured) == 1
    level, message = captured[0]
    assert level == logging.ERROR
    parsed = json.loads(message)
    assert parsed["stage"] == "dispatch_failed"
    assert parsed["build_version"] == "build-99"
    assert parsed["event_type"] == "nonexistent_event"
    assert parsed["delivery_id"] == "deliv-err-1"
    assert parsed["status"] == "error"
