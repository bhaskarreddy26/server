import json
import logging
import os
import sys
from datetime import datetime, timezone


def get_build_version():
    """Return the current deployment build version from environment variables."""
    for env_var in ("BUILD_VERSION", "GIT_COMMIT_SHA", "APP_VERSION"):
        value = os.getenv(env_var)
        if value and value.strip():
            return value.strip()
    return "unknown"


class BuildVersionFilter(logging.Filter):
    """Attach build_version to every log record."""

    def filter(self, record):
        record.build_version = get_build_version()
        return True


def extract_webhook_metadata(payload):
    """Extract compact, searchable identifiers from a GitHub webhook payload."""
    if not isinstance(payload, dict):
        return {}

    metadata = {}

    action = payload.get("action")
    if action is not None:
        metadata["action"] = action

    repository = payload.get("repository")
    if isinstance(repository, dict) and repository.get("full_name"):
        metadata["repository"] = repository["full_name"]

    issue = payload.get("issue")
    pull_request = payload.get("pull_request")
    if isinstance(issue, dict) and issue.get("number") is not None:
        metadata["issue_number"] = issue["number"]
    elif isinstance(pull_request, dict) and pull_request.get("number") is not None:
        metadata["pr_number"] = pull_request["number"]

    return metadata


def _build_logger():
    app_logger = logging.getLogger(__name__)
    app_logger.setLevel(logging.INFO)
    app_logger.propagate = False

    if not app_logger.handlers:
        formatter = logging.Formatter(
            '%(asctime)s - %(levelname)s - [build=%(build_version)s] - %(message)s'
        )
        version_filter = BuildVersionFilter()

        # Console handler so logs persist in container/platform log aggregators
        sh = logging.StreamHandler(sys.stdout)
        sh.setLevel(logging.INFO)
        sh.setFormatter(formatter)
        sh.addFilter(version_filter)
        app_logger.addHandler(sh)

        # Retain file handler for local debugging
        fh = logging.FileHandler('app.log')
        fh.setLevel(logging.INFO)
        fh.setFormatter(formatter)
        fh.addFilter(version_filter)
        app_logger.addHandler(fh)

    return app_logger


logger = _build_logger()


def log_webhook_event(
    stage,
    event_type=None,
    delivery_id=None,
    payload=None,
    status=None,
    error=None,
    level=logging.INFO,
    **extra,
):
    """Emit a single-line JSON webhook log mapped to the current build version."""
    entry = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "stage": stage,
        "build_version": get_build_version(),
        "event_type": event_type,
        "delivery_id": delivery_id,
    }
    entry.update(extract_webhook_metadata(payload))
    if status is not None:
        entry["status"] = status
    if error is not None:
        entry["error"] = str(error)
    for key, value in extra.items():
        if value is not None:
            entry[key] = value

    logger.log(level, json.dumps(entry, default=str))
    return entry

