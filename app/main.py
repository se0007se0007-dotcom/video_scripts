"""영상 내용 요약 & 스크립트 자동 생성 서버.

실행:  uvicorn app.main:app --host 0.0.0.0 --port 8765
"""
import uuid
from pathlib import Path
from urllib.parse import unquote

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from . import config, pipeline, transcriber

app = FastAPI(title="영상 요약 & 스크립트 생성 API", version="1.0")

# 포탈 연동을 위한 CORS 허용 (운영 시 포탈 도메인으로 제한 권장)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

STATIC_DIR = Path(__file__).parent / "static"


@app.get("/api/health")
def health():
    return {
        "status": "ok",
        "ffmpeg": transcriber.check_ffmpeg(),
        "api_key_set": bool(config.ANTHROPIC_API_KEY),
        "whisper_model": config.WHISPER_MODEL,
    }


@app.post("/api/upload")
async def upload(request: Request):
    """대용량(8GB+) 대응 스트리밍 업로드.

    Body: 파일 바이너리 (raw)
    Header: X-Filename: URL인코딩된 파일명
    """
    filename = unquote(request.headers.get("X-Filename", "video.mp4"))
    ext = Path(filename).suffix.lower()
    if ext not in config.ALLOWED_EXT:
        raise HTTPException(400, f"지원하지 않는 형식: {ext}")

    job_id = uuid.uuid4().hex[:12]
    video_path = config.UPLOAD_DIR / f"{job_id}{ext}"

    size = 0
    try:
        with open(video_path, "wb") as f:
            async for chunk in request.stream():
                size += len(chunk)
                if size > config.MAX_UPLOAD_BYTES:
                    raise HTTPException(413, "파일이 최대 허용 크기를 초과했습니다.")
                f.write(chunk)
    except HTTPException:
        video_path.unlink(missing_ok=True)
        raise
    except Exception as e:
        video_path.unlink(missing_ok=True)
        raise HTTPException(500, f"업로드 실패: {e}")

    if size == 0:
        video_path.unlink(missing_ok=True)
        raise HTTPException(400, "빈 파일입니다.")

    pipeline.create_job(job_id, filename, video_path)
    pipeline.start_job_thread(job_id)
    return {"job_id": job_id, "size": size}


@app.get("/api/jobs")
def list_jobs():
    jobs = sorted(pipeline.JOBS.values(),
                  key=lambda j: j["created_at"], reverse=True)
    return [pipeline.public_job(j) for j in jobs]


@app.get("/api/jobs/{job_id}")
def get_job(job_id: str, segments: bool = False):
    job = pipeline.JOBS.get(job_id)
    if not job:
        raise HTTPException(404, "작업을 찾을 수 없습니다.")
    return pipeline.public_job(job, include_segments=segments)


@app.get("/api/jobs/{job_id}/files/{name}")
def download(job_id: str, name: str):
    # 경로 조작 방지
    if "/" in name or "\\" in name or ".." in name:
        raise HTTPException(400, "잘못된 파일명")
    path = config.OUTPUT_DIR / job_id / name
    if not path.exists():
        raise HTTPException(404, "파일이 없습니다.")
    return FileResponse(path, filename=name)


# 웹 UI (루트)
app.mount("/", StaticFiles(directory=STATIC_DIR, html=True), name="static")


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=config.PORT)
