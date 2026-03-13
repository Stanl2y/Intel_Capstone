# capstone-ai-eval

중간/기말 대체용 AI 음성 기반 구술·듣기 평가 시스템 저장소입니다.

현재 저장소는 Docker 기반의 로컬 개발 실행을 기본 기준으로 정리되어 있습니다.

## 포함 범위

- 교수자 시험 생성 및 수정
- PDF 업로드와 텍스트 추출
- 문항 생성 및 저장
- 학생 음성 프로필 준비
- TTS 자산 생성 및 학생 세션 실행

## 저장소 구조

```text
capstone-ai-eval/
├─ frontend/
├─ backend/
├─ postgres/
├─ docker-compose.yml
├─ .env.example
└─ README.md
```

## 빠른 시작

```bash
git clone <your-repo-url>
cd capstone-ai-eval
cp .env.example .env
docker compose up -d --build
```

접속 주소:

- Frontend: `http://localhost:3000`
- Backend OpenAPI: `http://localhost:8000/docs`
- Backend Health: `http://localhost:8000/api/health`

로그 확인:

```bash
docker compose logs -f backend
docker compose logs -f frontend
```

종료:

```bash
docker compose down
```

데이터까지 초기화:

```bash
docker compose down -v
```

## 환경 변수

기본 실행에는 아래 값만 맞으면 됩니다.

- `NEXT_PUBLIC_API_BASE_URL=http://localhost:8000`
- `CORS_ORIGINS=http://localhost:3000`
- `DATABASE_URL=postgresql+psycopg://postgres:postgres@db:5432/capstone`

선택 설정:

- `GEMINI_API_KEY`: 문항 생성 품질을 높이기 위한 외부 LLM 사용 시 필요
- `COHERE_API_KEY`: 선택적 외부 모델 사용 시 필요
- `QWEN_TTS_MODEL_PATH`: 로컬 Qwen3-TTS 런타임을 붙일 때 필요
- `WHISPER_MODEL_SIZE`: 로컬 Whisper 계열 STT를 붙일 때 필요

키를 비워 둔 상태에서도 기본 개발 흐름은 실행되도록 구성되어 있습니다.

## Docker 실행 방식

현재 `docker-compose.yml` 은 로컬 개발용 스택입니다.

- 백엔드는 코드 마운트 + `uvicorn --reload`
- 프론트는 코드 마운트 + `next dev`
- DB는 `pgvector/pgvector:pg16`

즉, GitHub에서 클론한 뒤 Docker만 설치되어 있으면 같은 개발 환경으로 다시 띄우는 용도에 맞춰져 있습니다.

## 주요 API

- `GET /api/health`
- `POST /api/professor/exams`
- `GET /api/professor/exams/{exam_id}`
- `POST /api/professor/exams/{exam_id}/materials/pdfs`
- `POST /api/professor/exams/{exam_id}/generate-questions`
- `GET /api/professor/exams/{exam_id}/questions`
- `POST /api/students/voice-profiles`
- `POST /api/students/voice-profiles/{profile_id}/reference-audio`
- `POST /api/students/voice-profiles/{profile_id}/clone`
- `POST /api/student/exam-sessions`

## 현재 제한 사항

- 프론트엔드 `next build` 는 현재 이 환경에서 통과하지 않았습니다.
- 그래서 저장소 기본 실행 기준은 production image가 아니라 development stack 입니다.
- Qwen3-TTS, Whisper 같은 로컬 모델 런타임은 별도 설치가 필요합니다.
