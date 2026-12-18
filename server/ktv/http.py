from pathlib import Path

from fastapi import Header, HTTPException
from fastapi.responses import FileResponse


def require_write_request(x_ktv_request: str = Header(default="")) -> None:
    if x_ktv_request != "1":
        raise HTTPException(403, "Missing KTV request header.")


def asset(path: Path, media_type: str | None = None) -> FileResponse:
    if not path.is_file():
        raise HTTPException(404, "File not found.")
    return FileResponse(path, media_type=media_type, headers={"Cache-Control": "no-cache"})
