"""ffmpeg 오디오 추출 + faster-whisper 음성인식(타임스탬프 포함)."""
import shutil
import subprocess
import threading
from pathlib import Path

from . import config

_model = None
_model_lock = threading.Lock()


def check_ffmpeg() -> bool:
    return shutil.which("ffmpeg") is not None


def extract_audio(video_path: Path, out_dir: Path) -> Path:
    """대용량 영상에서 16kHz 모노 오디오만 추출 (8GB 영상도 오디오는 수백 MB 수준)."""
    audio_path = out_dir / "audio.wav"
    cmd = [
        "ffmpeg", "-y", "-i", str(video_path),
        "-vn",                # 비디오 제거
        "-ac", "1",           # 모노
        "-ar", "16000",       # 16kHz (Whisper 권장)
        "-c:a", "pcm_s16le",
        str(audio_path),
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True,
                          encoding="utf-8", errors="replace")
    if proc.returncode != 0 or not audio_path.exists():
        raise RuntimeError(f"ffmpeg 오디오 추출 실패: {proc.stderr[-1000:]}")
    return audio_path


def _get_model():
    """Whisper 모델 lazy 로딩 (전역 1회)."""
    global _model
    with _model_lock:
        if _model is None:
            from faster_whisper import WhisperModel
            device = config.WHISPER_DEVICE
            compute = "float16" if device == "cuda" else "int8"
            if device == "auto":
                try:
                    _model = WhisperModel(config.WHISPER_MODEL,
                                          device="cuda", compute_type="float16")
                    return _model
                except Exception:
                    pass
                _model = WhisperModel(config.WHISPER_MODEL,
                                      device="cpu", compute_type="int8")
            else:
                _model = WhisperModel(config.WHISPER_MODEL,
                                      device=device, compute_type=compute)
    return _model


def transcribe(audio_path: Path, progress_cb=None) -> tuple[list[dict], str, float]:
    """음성인식 실행.

    Returns:
        (segments, language, duration)
        segments: [{"start": float, "end": float, "text": str}]
    """
    model = _get_model()
    seg_iter, info = model.transcribe(
        str(audio_path),
        vad_filter=True,
        vad_parameters={"min_silence_duration_ms": 500},
        beam_size=5,
    )
    duration = float(info.duration or 0)
    segments = []
    for seg in seg_iter:
        segments.append({
            "start": round(seg.start, 3),
            "end": round(seg.end, 3),
            "text": seg.text.strip(),
        })
        if progress_cb and duration > 0:
            progress_cb(min(seg.end / duration, 1.0))
    return segments, info.language, duration
