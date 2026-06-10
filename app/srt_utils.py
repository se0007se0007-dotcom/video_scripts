"""SRT / 타임스탬프 텍스트 생성 유틸."""


def fmt_ts_srt(seconds: float) -> str:
    """초 -> SRT 타임스탬프 (HH:MM:SS,mmm)"""
    ms = int(round(seconds * 1000))
    h, ms = divmod(ms, 3600_000)
    m, ms = divmod(ms, 60_000)
    s, ms = divmod(ms, 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def fmt_ts_readable(seconds: float) -> str:
    """초 -> [HH:MM:SS]"""
    s = int(seconds)
    h, s = divmod(s, 3600)
    m, s = divmod(s, 60)
    return f"{h:02d}:{m:02d}:{s:02d}"


def build_srt(segments: list[dict], text_key: str = "text") -> str:
    """segments: [{start, end, text, (translated)}] -> SRT 문자열"""
    lines = []
    for i, seg in enumerate(segments, 1):
        text = (seg.get(text_key) or "").strip()
        if not text:
            continue
        lines.append(str(i))
        lines.append(f"{fmt_ts_srt(seg['start'])} --> {fmt_ts_srt(seg['end'])}")
        lines.append(text)
        lines.append("")
    return "\n".join(lines)


def build_timestamped_txt(segments: list[dict], text_key: str = "text") -> str:
    """[HH:MM:SS] 텍스트 형태의 스크립트"""
    lines = []
    for seg in segments:
        text = (seg.get(text_key) or "").strip()
        if not text:
            continue
        lines.append(f"[{fmt_ts_readable(seg['start'])}] {text}")
    return "\n".join(lines)


def build_bilingual_txt(segments: list[dict]) -> str:
    """원문 + 번역 병기 스크립트"""
    lines = []
    for seg in segments:
        orig = (seg.get("text") or "").strip()
        trans = (seg.get("translated") or "").strip()
        if not orig:
            continue
        lines.append(f"[{fmt_ts_readable(seg['start'])}] {orig}")
        if trans:
            lines.append(f"           → {trans}")
        lines.append("")
    return "\n".join(lines)
