"""영상 처리 파이프라인: 오디오 추출 → STT → 요약 → 번역 → 파일 저장."""
import json
import threading
import traceback
from datetime import datetime
from pathlib import Path

from . import config, llm, srt_utils, transcriber

# 작업 저장소 (단일 프로세스용 in-memory + 파일 영속화)
JOBS: dict[str, dict] = {}
_jobs_lock = threading.Lock()
_pipeline_lock = threading.Lock()  # Whisper 동시 실행 방지 (1건씩 처리)


def create_job(job_id: str, filename: str, video_path: Path) -> dict:
    job = {
        "id": job_id,
        "filename": filename,
        "video_path": str(video_path),
        "status": "queued",        # queued → extracting → transcribing → summarizing → translating → done / error
        "progress": 0.0,
        "message": "대기 중",
        "created_at": datetime.now().isoformat(timespec="seconds"),
        "language": None,
        "duration": None,
        "error": None,
        "files": {},
    }
    with _jobs_lock:
        JOBS[job_id] = job
    return job


def _update(job: dict, **kwargs):
    with _jobs_lock:
        job.update(kwargs)


def run_pipeline(job_id: str):
    """백그라운드 스레드에서 실행."""
    job = JOBS[job_id]
    out_dir = config.OUTPUT_DIR / job_id
    out_dir.mkdir(parents=True, exist_ok=True)
    video_path = Path(job["video_path"])

    try:
        with _pipeline_lock:
            # 1. 오디오 추출
            _update(job, status="extracting", message="오디오 추출 중 (ffmpeg)", progress=0.05)
            audio_path = transcriber.extract_audio(video_path, out_dir)

            # 2. 음성인식
            _update(job, status="transcribing", message="음성인식 중 (Whisper)", progress=0.1)

            def stt_progress(p):
                _update(job, progress=0.1 + p * 0.45,
                        message=f"음성인식 중 (Whisper) {int(p * 100)}%")

            segments, language, duration = transcriber.transcribe(audio_path, stt_progress)
            _update(job, language=language, duration=round(duration, 1))

            if not segments:
                raise RuntimeError("음성을 인식하지 못했습니다. (무음 영상이거나 오디오 트랙 없음)")

            full_text = "\n".join(s["text"] for s in segments)

            # 3. 요약
            _update(job, status="summarizing", message="내용 요약 중 (Claude)", progress=0.6)
            summary = llm.summarize(full_text, language)

            # 4. 번역
            _update(job, status="translating", message="스크립트 번역 중 (Claude)", progress=0.7)

            def tr_progress(p):
                _update(job, progress=0.7 + p * 0.25,
                        message=f"스크립트 번역 중 (Claude) {int(p * 100)}%")

            segments = llm.translate_segments(segments, language, tr_progress)
            tgt = llm.target_lang(language)

            # 5. 결과 파일 저장
            _update(job, message="결과 저장 중", progress=0.97)
            files = {}

            def save(name: str, content: str) -> str:
                p = out_dir / name
                p.write_text(content, encoding="utf-8")
                return name

            files["summary"] = save("summary.md", summary)
            files["transcript_txt"] = save(
                f"script_{language}.txt", srt_utils.build_timestamped_txt(segments))
            files["transcript_srt"] = save(
                f"subtitle_{language}.srt", srt_utils.build_srt(segments))
            files["translated_txt"] = save(
                f"script_{tgt}.txt", srt_utils.build_timestamped_txt(segments, "translated"))
            files["translated_srt"] = save(
                f"subtitle_{tgt}.srt", srt_utils.build_srt(segments, "translated"))
            files["bilingual_txt"] = save(
                "script_bilingual.txt", srt_utils.build_bilingual_txt(segments))
            save("segments.json", json.dumps(segments, ensure_ascii=False, indent=1))

            # 임시 파일 정리 (원본 영상/추출 오디오 삭제로 디스크 절약)
            try:
                audio_path.unlink(missing_ok=True)
                video_path.unlink(missing_ok=True)
            except OSError:
                pass

            _update(job, status="done", message="완료", progress=1.0,
                    files=files, summary=summary,
                    segments=segments, target_language=tgt)
    except Exception as e:
        traceback.print_exc()
        _update(job, status="error", message="오류 발생", error=str(e))


def start_job_thread(job_id: str):
    t = threading.Thread(target=run_pipeline, args=(job_id,), daemon=True)
    t.start()


def public_job(job: dict, include_segments: bool = False) -> dict:
    """API 응답용 (대용량 segments는 요청 시에만 포함)."""
    keys = ["id", "filename", "status", "progress", "message", "created_at",
            "language", "target_language", "duration", "error", "files", "summary"]
    data = {k: job.get(k) for k in keys if k in job or k in ("error",)}
    if include_segments:
        data["segments"] = job.get("segments", [])
    return data
