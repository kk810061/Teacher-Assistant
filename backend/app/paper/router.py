"""HTTP endpoints for the question paper generator."""
from __future__ import annotations

from fastapi import APIRouter, File, HTTPException, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import Response

from ..llm.base import AllProvidersFailed
from .extract import ExtractionError, extract_paper
from .images import MAX_PAGES, ImageError, prepare
from .render import file_name, render_docx
from .schema import Paper
from .validate import Issue, check

router = APIRouter(prefix="/paper", tags=["question paper"])

DOCX = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"


@router.post("/extract", response_model=Paper)
async def extract(files: list[UploadFile] = File(...)) -> Paper:
    """Photos of the pages, in order -> the paper as structured data (to be reviewed)."""
    if len(files) > MAX_PAGES:
        raise HTTPException(400, f"Up to {MAX_PAGES} photos at a time.")
    try:
        images = [prepare(await f.read()) for f in files]
        return await run_in_threadpool(extract_paper, images)
    except (ImageError, ExtractionError) as exc:
        raise HTTPException(400, str(exc))
    except AllProvidersFailed as exc:
        raise HTTPException(503, f"The photo reader is busy or failing. Try again shortly. ({exc})")


@router.post("/check", response_model=list[Issue])
async def check_paper(paper: Paper) -> list[Issue]:
    return check(paper)


@router.post("/render")
async def render(paper: Paper) -> Response:
    data = await run_in_threadpool(render_docx, paper)
    return Response(data, media_type=DOCX,
                    headers={"Content-Disposition": f'attachment; filename="{file_name(paper)}"'})
