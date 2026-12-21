"""Job storage: the files a user uploaded and the artifacts we generated."""

from __future__ import annotations

import json
import shutil
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

JOB_FILE = "job.json"


@dataclass
class Job:
    """Everything the API needs to know about one uploaded file."""

    job_id: str
    visitor_id: str
    filename: str
    source_path: str
    created_at: str
    analysis: dict[str, Any] = field(default_factory=dict)
    options: dict[str, Any] = field(default_factory=dict)
    summary: dict[str, Any] = field(default_factory=dict)
    artifacts: dict[str, str] = field(default_factory=dict)
    cleaned: bool = False

    def to_dict(self) -> dict[str, Any]:
        """Return the job as a plain dictionary."""
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Job:
        """Rebuild a job from its stored representation."""
        return cls(
            job_id=data["job_id"],
            visitor_id=data["visitor_id"],
            filename=data["filename"],
            source_path=data["source_path"],
            created_at=data["created_at"],
            analysis=data.get("analysis", {}),
            options=data.get("options", {}),
            summary=data.get("summary", {}),
            artifacts=data.get("artifacts", {}),
            cleaned=data.get("cleaned", False),
        )


class JobStore:
    """Persist jobs on disk so uploads survive a restart."""

    def __init__(self, uploads_dir: Path, artifacts_dir: Path) -> None:
        """Store the directories that hold uploads and artifacts."""
        self.uploads_dir = Path(uploads_dir)
        self.artifacts_dir = Path(artifacts_dir)
        self.uploads_dir.mkdir(parents=True, exist_ok=True)
        self.artifacts_dir.mkdir(parents=True, exist_ok=True)

    def job_dir(self, job_id: str) -> Path:
        """Return the directory that holds a job."""
        return self.uploads_dir / job_id

    def artifact_dir(self, job_id: str) -> Path:
        """Return the directory that holds the artifacts of a job."""
        return self.artifacts_dir / job_id

    def save(self, job: Job) -> None:
        """Write the job metadata to disk."""
        directory = self.job_dir(job.job_id)
        directory.mkdir(parents=True, exist_ok=True)
        (directory / JOB_FILE).write_text(
            json.dumps(job.to_dict(), ensure_ascii=False, indent=2), encoding="utf-8"
        )

    def get(self, job_id: str) -> Job | None:
        """Return a stored job, or None when it does not exist."""
        path = self.job_dir(job_id) / JOB_FILE
        if not path.exists():
            return None
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            return None
        return Job.from_dict(data)

    def update(self, job: Job) -> None:
        """Persist the changes made to a job."""
        self.save(job)

    def delete(self, job_id: str) -> None:
        """Remove a job and everything it produced."""
        shutil.rmtree(self.job_dir(job_id), ignore_errors=True)
        shutil.rmtree(self.artifact_dir(job_id), ignore_errors=True)

    def cleanup_expired(self, ttl_hours: int) -> int:
        """Delete jobs older than the time to live and return how many were removed."""
        if ttl_hours <= 0:
            return 0
        deadline = datetime.now(UTC) - timedelta(hours=ttl_hours)
        removed = 0
        for directory in self.uploads_dir.iterdir():
            if not directory.is_dir():
                continue
            path = directory / JOB_FILE
            if not path.exists():
                continue
            try:
                created = datetime.fromisoformat(
                    json.loads(path.read_text(encoding="utf-8"))["created_at"]
                )
            except (json.JSONDecodeError, OSError, KeyError, ValueError):
                created = datetime.fromtimestamp(directory.stat().st_mtime, tz=UTC)
            if created.tzinfo is None:
                created = created.replace(tzinfo=UTC)
            if created < deadline:
                self.delete(directory.name)
                removed += 1
        return removed
