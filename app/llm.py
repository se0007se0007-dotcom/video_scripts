"""Claude API 기반 요약 + 한↔영 번역."""
import json
import re

import anthropic

from . import config

LANG_NAMES = {"ko": "한국어", "en": "영어(English)", "ja": "일본어", "zh": "중국어"}


def _client() -> anthropic.Anthropic:
    if not config.ANTHROPIC_API_KEY:
        raise RuntimeError("ANTHROPIC_API_KEY가 설정되지 않았습니다. .env 파일을 확인하세요.")
    return anthropic.Anthropic(api_key=config.ANTHROPIC_API_KEY)


def _ask(prompt: str, max_tokens: int = 4096) -> str:
    client = _client()
    resp = client.messages.create(
        model=config.CLAUDE_MODEL,
        max_tokens=max_tokens,
        messages=[{"role": "user", "content": prompt}],
    )
    return "".join(b.text for b in resp.content if b.type == "text")


def target_lang(source_lang: str) -> str:
    """원문이 한국어면 영어로, 그 외(영어 등)는 한국어로 번역."""
    return "en" if source_lang == "ko" else "ko"


# ---------- 요약 ----------

CHUNK_CHARS = 12000


def _split_chunks(text: str, size: int = CHUNK_CHARS) -> list[str]:
    chunks = []
    while text:
        chunks.append(text[:size])
        text = text[size:]
    return chunks


def summarize(full_text: str, source_lang: str) -> str:
    """영상 전체 내용 요약 (한국어 출력). 긴 영상은 분할 요약 후 통합."""
    lang_name = LANG_NAMES.get(source_lang, source_lang)
    chunks = _split_chunks(full_text)

    if len(chunks) == 1:
        return _ask(
            f"다음은 영상의 음성 스크립트({lang_name})입니다. "
            "이 영상에 어떤 내용이 담겨 있는지 한국어로 요약해 주세요.\n"
            "형식:\n"
            "## 핵심 요약\n(3~5문장)\n\n"
            "## 주요 내용\n(항목별 정리)\n\n"
            "## 키워드\n(쉼표로 구분)\n\n"
            f"--- 스크립트 ---\n{full_text}"
        )

    partials = []
    for i, ch in enumerate(chunks, 1):
        partials.append(_ask(
            f"다음은 영상 스크립트의 {i}/{len(chunks)} 부분({lang_name})입니다. "
            f"주요 내용을 한국어로 상세히 정리해 주세요.\n\n{ch}",
            max_tokens=2048,
        ))
    merged = "\n\n".join(partials)
    return _ask(
        "다음은 한 영상을 여러 부분으로 나눠 정리한 내용입니다. "
        "전체를 통합해 한국어로 최종 요약해 주세요.\n"
        "형식:\n"
        "## 핵심 요약\n(3~5문장)\n\n"
        "## 주요 내용\n(항목별 정리)\n\n"
        "## 키워드\n(쉼표로 구분)\n\n"
        f"--- 부분 정리 ---\n{merged}"
    )


# ---------- 번역 ----------

BATCH_SIZE = 40  # 한 번에 번역할 세그먼트 수


def translate_segments(segments: list[dict], source_lang: str,
                       progress_cb=None) -> list[dict]:
    """세그먼트 단위 번역. 각 segment에 'translated' 키 추가."""
    tgt = target_lang(source_lang)
    tgt_name = LANG_NAMES.get(tgt, tgt)
    src_name = LANG_NAMES.get(source_lang, source_lang)

    total = len(segments)
    for batch_start in range(0, total, BATCH_SIZE):
        batch = segments[batch_start:batch_start + BATCH_SIZE]
        numbered = json.dumps(
            [{"i": j, "t": s["text"]} for j, s in enumerate(batch)],
            ensure_ascii=False,
        )
        prompt = (
            f"다음 JSON 배열의 각 항목 't'는 영상 자막({src_name})입니다. "
            f"각 항목을 {tgt_name}로 자연스럽게 번역하세요. "
            "반드시 같은 구조의 JSON 배열만 출력하세요 "
            '(예: [{"i":0,"t":"번역문"}, ...]). 다른 텍스트는 출력하지 마세요.\n\n'
            f"{numbered}"
        )
        raw = _ask(prompt, max_tokens=8000)
        translated = _parse_json_array(raw)
        tmap = {item.get("i"): item.get("t", "") for item in translated}
        for j, seg in enumerate(batch):
            seg["translated"] = tmap.get(j, "")
        if progress_cb:
            progress_cb(min((batch_start + len(batch)) / total, 1.0))
    return segments


def _parse_json_array(raw: str) -> list[dict]:
    """Claude 응답에서 JSON 배열을 견고하게 추출."""
    raw = raw.strip()
    m = re.search(r"\[.*\]", raw, re.DOTALL)
    if not m:
        return []
    try:
        data = json.loads(m.group(0))
        return data if isinstance(data, list) else []
    except json.JSONDecodeError:
        return []
