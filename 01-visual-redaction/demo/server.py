"""Optional local FastAPI backend for the Track 01 Live Workbench (adds Python CLI PDF and container screening)."""

from __future__ import annotations

import importlib.util
import io
import tempfile
from pathlib import Path

from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.responses import HTMLResponse, JSONResponse, Response

DEMO_DIR = Path(__file__).resolve().parent
TRACK_DIR = DEMO_DIR.parent
AUDITOR_PATH = TRACK_DIR / "auditor" / "redaction_audit.py"
PDF_LAB_PATH = TRACK_DIR / "02-blackbox-pdf-highlighter" / "pdf_overlay.py"


def _load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, str(path))
    if spec is None or spec.loader is None:
        raise ImportError(f"Unable to load {path}")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


redaction_audit = _load("redaction_audit", AUDITOR_PATH)
pdf_overlay = _load("pdf_overlay", PDF_LAB_PATH)

app = FastAPI(title="Track 01 Visual Redaction Workbench", version="2.0.0")


@app.get("/", response_class=HTMLResponse)
def index() -> HTMLResponse:
    html_path = DEMO_DIR / "index.html"
    return HTMLResponse(html_path.read_text(encoding="utf-8"))


@app.get("/api/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/api/audit/file")
async def audit_uploaded_file(file: UploadFile = File(...)) -> JSONResponse:
    data = await file.read()
    if len(data) > 25 * 1024 * 1024:
        raise HTTPException(status_code=413, detail="File exceeds 25 MB limit")

    suffix = Path(file.filename or "upload.bin").suffix.lower() or ".bin"
    with tempfile.TemporaryDirectory() as tmp:
        tmp_file = Path(tmp) / f"upload{suffix}"
        tmp_file.write_bytes(data)
        try:
            report = redaction_audit.audit_file(tmp_file)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
    return JSONResponse(report)


@app.get("/api/fixture/pdf/{mode}")
def sample_pdf(mode: str) -> Response:
    with tempfile.TemporaryDirectory() as tmp:
        out = Path(tmp) / f"{mode}.pdf"
        if mode == "naive":
            pdf_overlay.generate_naive_redacted_pdf(out)
        elif mode == "safe":
            pdf_overlay.generate_safe_redacted_pdf(out)
        else:
            raise HTTPException(status_code=404, detail="Unknown mode (use naive or safe)")
        return Response(
            content=out.read_bytes(),
            media_type="application/pdf",
            headers={"Content-Disposition": f'attachment; filename="{mode}_redacted.pdf"'},
        )
