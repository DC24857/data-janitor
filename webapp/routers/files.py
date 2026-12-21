"""Endpoints to upload a file, inspect it, clean it and download the result."""

from __future__ import annotations

import io
import re
import uuid
import zipfile
from datetime import UTC, datetime
from pathlib import Path
from typing import Annotated, Any

from fastapi import APIRouter, File, HTTPException, Query, Response, UploadFile, status
from fastapi.responses import FileResponse

from ..access import check_download
from ..dependencies import (
    AppSettings,
    EntitlementStoreDep,
    JobStoreDep,
    VisitorId,
)
from ..jobs import Job
from ..schemas import (
    AnalysisModel,
    CellModel,
    CleanRequestModel,
    CleanResponseModel,
    ColumnTypeModel,
    DownloadsModel,
    IssueModel,
    JobResponseModel,
    TablePreviewModel,
)
from ..services.cleaning import (
    CleanOptions,
    UnsupportedFileError,
    analyze_frame,
    clean_frame,
    load_uploaded_frame,
)
from ..storage import current_period

router = APIRouter(prefix="/api", tags=["files"])

ALLOWED_SUFFIXES = (".csv", ".xlsx", ".xls")
CONTENT_TYPES = {
    "csv": "text/csv",
    "parquet": "application/octet-stream",
    "report": "text/markdown",
    "bundle": "application/zip",
}
UNSAFE_NAME = re.compile(r"[^A-Za-z0-9._-]+")


def _safe_stem(filename: str) -> str:
    """Return a file name that is safe to write to disk."""
    stem = Path(filename).stem or "data"
    cleaned = UNSAFE_NAME.sub("_", stem).strip("._") or "data"
    return cleaned[:80]


def _issue_models(issues: list[Any]) -> list[IssueModel]:
    """Convert the service issues into their API representation."""
    return [
        IssueModel(
            code=issue.code,
            severity=issue.severity,
            title=issue.title,
            description=issue.description,
            count=issue.count,
            column=issue.column,
            examples=issue.examples,
            rows_affected=issue.affected_rows,
            cells=[CellModel(row=cell.row, column=cell.column) for cell in issue.cells],
        )
        for issue in issues
    ]


def _analysis_model(analysis: dict[str, Any]) -> AnalysisModel:
    """Rebuild the analysis returned to the browser."""
    return AnalysisModel(
        filename=analysis["filename"],
        row_count=analysis["row_count"],
        column_count=analysis["column_count"],
        total_issues=analysis["total_issues"],
        issues=[
            IssueModel(
                code=issue["code"],
                severity=issue["severity"],
                title=issue["title"],
                description=issue["description"],
                count=issue["count"],
                column=issue["column"],
                examples=issue["examples"],
                rows_affected=issue["rows_affected"],
                cells=[
                    CellModel(row=cell["row"], column=cell["column"])
                    for cell in issue["cells"]
                ],
            )
            for issue in analysis["issues"]
        ],
        preview=TablePreviewModel(
            columns=analysis["preview"]["columns"], rows=analysis["preview"]["rows"]
        ),
        column_types=[
            ColumnTypeModel(
                name=column["name"],
                dtype=column["dtype"],
                nulls=column["nulls"],
                null_percentage=column["null_percentage"],
                unique=column["unique"],
            )
            for column in analysis["column_types"]
        ],
    )


def _downloads_model(decision: Any) -> DownloadsModel:
    """Convert a paywall decision into its API representation."""
    return DownloadsModel(
        available=decision.allowed,
        downloads_used=decision.downloads_used,
        downloads_limit=decision.downloads_limit,
        downloads_remaining=decision.downloads_remaining,
        formats=list(decision.formats),
        blocked_reason=decision.reason,
    )


@router.post("/analyze", response_model=JobResponseModel)
async def analyze_file(
    file: Annotated[UploadFile, File(description="CSV or Excel file to analyse")],
    visitor_id: VisitorId,
    job_store: JobStoreDep,
    settings: AppSettings,
) -> JobResponseModel:
    """Upload a file and return the data quality problems we found in it."""
    filename = Path(file.filename or "data.csv").name
    suffix = Path(filename).suffix.lower()
    if suffix not in ALLOWED_SUFFIXES:
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail="Solo se admiten archivos .csv, .xlsx y .xls.",
        )

    content = await file.read()
    if not content:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail="El archivo está vacío."
        )
    max_bytes = settings.max_upload_mb * 1024 * 1024
    if len(content) > max_bytes:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=f"El archivo supera el límite de {settings.max_upload_mb} MB.",
        )

    job_id = uuid.uuid4().hex
    job_dir = job_store.job_dir(job_id)
    job_dir.mkdir(parents=True, exist_ok=True)
    source_path = job_dir / f"source{suffix}"
    source_path.write_bytes(content)

    try:
        frame = load_uploaded_frame(source_path)
    except UnsupportedFileError as err:
        job_store.delete(job_id)
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail=str(err)
        ) from err

    analysis = analyze_frame(
        frame,
        filename,
        max_cells=settings.max_flagged_cells,
        preview_rows=settings.preview_rows,
    )

    job = Job(
        job_id=job_id,
        visitor_id=visitor_id,
        filename=filename,
        source_path=str(source_path),
        created_at=datetime.now(UTC).isoformat(),
        analysis=_analysis_to_dict(analysis),
    )
    job_store.save(job)

    return JobResponseModel(
        job_id=job_id,
        filename=filename,
        analysis=_analysis_model(job.analysis),
        cleaned=False,
    )


def _analysis_to_dict(analysis: Any) -> dict[str, Any]:
    """Serialise an analysis result so it can be stored as JSON."""
    return {
        "filename": analysis.filename,
        "row_count": analysis.row_count,
        "column_count": analysis.column_count,
        "total_issues": analysis.total_issues,
        "issues": [
            {
                "code": issue.code,
                "severity": issue.severity,
                "title": issue.title,
                "description": issue.description,
                "count": issue.count,
                "column": issue.column,
                "examples": issue.examples,
                "rows_affected": issue.affected_rows,
                "cells": [
                    {"row": cell.row, "column": cell.column} for cell in issue.cells
                ],
            }
            for issue in analysis.issues
        ],
        "preview": {
            "columns": analysis.preview.columns,
            "rows": analysis.preview.rows,
        },
        "column_types": analysis.column_types,
    }


@router.post("/jobs/{job_id}/clean", response_model=CleanResponseModel)
def clean_job(
    job_id: str,
    payload: CleanRequestModel,
    visitor_id: VisitorId,
    job_store: JobStoreDep,
    store: EntitlementStoreDep,
    settings: AppSettings,
) -> CleanResponseModel:
    """Clean an uploaded file with the chosen options."""
    job = job_store.get(job_id)
    if job is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="El archivo ya no está disponible."
        )
    if job.visitor_id != visitor_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, detail="Este archivo no es tuyo."
        )

    options = CleanOptions(
        null_strategy=payload.options.null_strategy,
        fill_value=payload.options.fill_value,
        keep_duplicates=payload.options.keep_duplicates,
        dayfirst=payload.options.dayfirst,
        trim_whitespace=payload.options.trim_whitespace,
        empty_as_null=payload.options.empty_as_null,
        extra_date_formats=tuple(payload.options.extra_date_formats),
    )

    source_path = Path(job.source_path)
    try:
        frame = load_uploaded_frame(source_path)
        outcome = clean_frame(
            frame,
            job.filename,
            options,
            job_store.artifact_dir(job_id),
            max_cells=settings.max_flagged_cells,
            preview_rows=settings.preview_rows,
        )
    except UnsupportedFileError as err:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail=str(err)
        ) from err

    job.cleaned = True
    job.options = payload.options.model_dump()
    job.summary = outcome.summary
    job.artifacts = {key: str(value) for key, value in outcome.artifacts.items()}
    job_store.update(job)

    entitlement = store.get_entitlement(visitor_id)
    used = store.count_downloads(visitor_id, current_period())
    decision = check_download(entitlement, used, "csv", settings)

    return CleanResponseModel(
        job_id=job_id,
        summary=outcome.summary,
        issues=_issue_models(outcome.analysis.issues),
        preview=TablePreviewModel(
            columns=outcome.cleaned_preview.columns,
            rows=outcome.cleaned_preview.rows,
        ),
        downloads=_downloads_model(decision),
    )


@router.get("/jobs/{job_id}/download")
def download_artifact(
    job_id: str,
    fmt: Annotated[str, Query(pattern="^(csv|parquet|report|bundle)$")],
    visitor_id: VisitorId,
    job_store: JobStoreDep,
    store: EntitlementStoreDep,
    settings: AppSettings,
) -> Response:
    """Download a cleaned artifact, enforcing the paywall rules."""
    job = job_store.get(job_id)
    if job is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="El archivo ya no está disponible."
        )
    if job.visitor_id != visitor_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, detail="Este archivo no es tuyo."
        )
    if not job.cleaned:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Primero hay que limpiar el archivo.",
        )

    entitlement = store.get_entitlement(visitor_id)
    used = store.count_downloads(visitor_id, current_period())
    decision = check_download(entitlement, used, fmt, settings)
    if not decision.allowed:
        raise HTTPException(status_code=status.HTTP_402_PAYMENT_REQUIRED, detail=decision.reason)

    stem = _safe_stem(job.filename)
    if fmt == "bundle":
        payload = _build_bundle(job.artifacts)
        store.record_download(visitor_id, current_period())
        return Response(
            content=payload,
            media_type=CONTENT_TYPES["bundle"],
            headers={
                "Content-Disposition": f'attachment; filename="{stem}_clean.zip"',
            },
        )

    path = Path(job.artifacts.get(fmt, ""))
    if not path.exists():
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Ese formato no está disponible para este archivo.",
        )

    store.record_download(visitor_id, current_period())
    return FileResponse(
        path,
        media_type=CONTENT_TYPES.get(fmt, "application/octet-stream"),
        filename=f"{stem}_clean.{'md' if fmt == 'report' else fmt}",
    )


def _build_bundle(artifacts: dict[str, str]) -> bytes:
    """Zip every generated artifact into a single download."""
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as bundle:
        for path in artifacts.values():
            artifact = Path(path)
            if artifact.exists():
                bundle.write(artifact, arcname=artifact.name)
    return buffer.getvalue()
