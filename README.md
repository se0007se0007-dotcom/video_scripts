# 영상 내용 요약 & 스크립트 자동 생성 솔루션

영상(최대 8GB+)을 업로드하면 자동으로:

1. **내용 요약** — 영상에 어떤 내용이 있는지 한국어 요약 (핵심 요약 / 주요 내용 / 키워드)
2. **타임스탬프 스크립트** — 시간별 음성 스크립트 자동 생성
3. **한↔영 자동 번역** — 원문이 영어면 한국어로, 한국어면 영어로 번역 (언어 자동 감지)
4. **파일 저장** — 요약(MD), 스크립트(TXT), 자막(SRT), 원문+번역 병기본 다운로드

## 구조

- **음성인식**: 로컬 Whisper(faster-whisper) — 영상이 외부로 나가지 않음, 무료
- **요약·번역**: Claude API
- **형태**: 웹 서버(FastAPI) + 웹 UI — 지금은 PC에서 실행, 추후 포탈 서버에 그대로 배포 가능

## 설치 (Windows)

1. **Python 3.10+** 설치: https://www.python.org/downloads/ ("Add to PATH" 체크)
2. **ffmpeg** 설치 (오디오 추출용):
   - `winget install ffmpeg` (또는 https://ffmpeg.org 에서 다운로드 후 PATH 등록)
3. **`run.bat` 더블클릭** — 첫 실행 시 자동으로 가상환경 생성 + 패키지 설치 + `.env` 파일 생성
4. 열린 `.env` 파일에 **ANTHROPIC_API_KEY** 입력 (https://console.anthropic.com 에서 발급) 후 저장
5. `run.bat` 다시 실행 → 브라우저에서 http://localhost:8765 자동 열림

> 첫 영상 처리 시 Whisper 모델(수백 MB)이 자동 다운로드됩니다.

## 사용법

브라우저에서 영상을 끌어다 놓으면 업로드 → 음성인식 → 요약 → 번역이 자동 진행되고,
완료 후 화면에서 요약/스크립트 확인 및 파일 다운로드가 가능합니다.

## 처리 속도 참고

- 8GB 영상이어도 **오디오만 추출**해 처리하므로 문제없음 (2시간 영상 → 오디오 약 220MB)
- CPU만 있는 PC: 1시간 영상 기준 Whisper `small` 모델로 약 20~40분
- NVIDIA GPU(CUDA) 있는 PC: `.env`에서 `WHISPER_MODEL=large-v3` 권장, 수 분 내 처리
- 정확도를 높이려면 `WHISPER_MODEL=medium` 또는 `large-v3` (느려짐)

## 포탈 연동 (REST API)

UI 없이 포탈에서 직접 API 호출 가능:

| 메서드 | 경로 | 설명 |
|---|---|---|
| POST | `/api/upload` | 영상 업로드 (body=파일 바이너리, 헤더 `X-Filename`=URL인코딩 파일명) → `{job_id}` |
| GET | `/api/jobs/{id}` | 작업 상태/진행률/요약 조회 (`?segments=true`로 전체 스크립트 포함) |
| GET | `/api/jobs/{id}/files/{name}` | 결과 파일 다운로드 (SRT/TXT/MD) |
| GET | `/api/jobs` | 전체 작업 목록 |
| GET | `/api/health` | 서버/ffmpeg/API키 상태 확인 |

서버 배포 시: 리눅스 서버에 동일하게 설치 후
`uvicorn app.main:app --host 0.0.0.0 --port 8765` 실행.
포탈에서 위 API를 호출하거나 iframe으로 UI를 임베드하면 됩니다.
운영 시 `main.py`의 CORS `allow_origins`를 포탈 도메인으로 제한하세요.

## 파일 구성

```
video-summary-app/
├── run.bat              # Windows 원클릭 실행
├── requirements.txt
├── .env.example         # 환경설정 템플릿
├── app/
│   ├── main.py          # FastAPI 서버 (업로드/작업/다운로드 API)
│   ├── pipeline.py      # 처리 파이프라인 (추출→STT→요약→번역→저장)
│   ├── transcriber.py   # ffmpeg + faster-whisper
│   ├── llm.py           # Claude API 요약/번역
│   ├── srt_utils.py     # SRT/스크립트 포맷
│   ├── config.py
│   └── static/index.html  # 웹 UI
└── data/                # 업로드/결과 (자동 생성)
```
