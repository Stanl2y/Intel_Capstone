# Oral Exam Runtime Plan

## Product Goal

This project now targets the full oral-exam loop, not only professor-side question generation.

1. A professor confirms a 20-question oral exam.
2. A student voice profile is prepared from reference audio plus reference text.
3. The confirmed question set is rendered with local `Qwen3-TTS` voice cloning.
4. A student session auto-plays questions one by one.
5. After each question ends, answer recording starts immediately.
6. Silence detection closes the answer automatically.
7. Answer audio is stored, transcribed, graded, and aggregated.
8. The runtime returns per-question rationale and final score.

## Architecture Goal

The target runtime is:

`confirmed question set -> Qwen3-TTS assets -> student session -> answer audio -> STT -> grading -> final feedback`

The design principle is to preserve the current exam-generation tables and add a runtime layer around them.

## Runtime Data Model

### Existing tables reused

- `exams`
- `exam_questions`
- `question_set_versions`
- `student_voice_profiles`

### Existing table changes

- `student_voice_profiles`
  - add `reference_text`
  - add `provider`
  - add `speaker_asset_path`
  - add `last_error`

### New tables

- `question_audio_assets`
  - one row per confirmed question, voice profile, and version
  - stores local Qwen3-TTS output path or fallback provider metadata
- `exam_sessions`
  - one row per student oral-exam attempt
  - stores current progress, final score, and aggregate feedback
- `exam_session_items`
  - one row per question inside a session
  - stores playback timing, answer audio path, transcript, scoring, and rationale

## Backend Structure

### Models

- `backend/app/models/student.py`
  - extended voice profile metadata
- `backend/app/models/session.py`
  - runtime session and question-audio models

### Services

- `backend/app/services/tts/voice_clone_service.py`
  - local `Qwen3-TTS` clone and synthesis adapter
  - browser speech fallback only if local runtime is unavailable
- `backend/app/services/stt/whisper_service.py`
  - optional offline `faster-whisper` adapter
- `backend/app/services/grading/grading_service.py`
  - Gemini/Cohere grading if configured
  - heuristic fallback if no external grader is available

### Routes

- `backend/app/api/routes/student/voice_profile.py`
  - create/list/get voice profiles
  - upload reference audio
  - prepare local Qwen3-TTS clone prompt
- `backend/app/api/routes/professor/tts.py`
  - generate/list question audio assets for a confirmed version
- `backend/app/api/routes/student/sessions.py`
  - create/start/get student sessions
  - stream generated question audio
  - submit answer audio and transcript
  - return final result

## Frontend Structure

### Professor Console

- `frontend/components/dashboard/RuntimePanel.tsx`
  - create voice profiles
  - upload reference audio and text
  - trigger voice clone preparation
  - prepare 20 question audio assets
  - create and launch student session links

### Student Runtime

- `frontend/app/student/sessions/[sessionId]/page.tsx`
  - student runtime entry route
- `frontend/components/exam/ExamSessionShell.tsx`
  - runtime state machine
  - question playback
  - silence-detected recording
  - upload cycle
  - result rendering
- `frontend/lib/audio/player.ts`
  - browser playback fallback
- `frontend/lib/audio/silenceDetector.ts`
  - RMS-based silence detection
- `frontend/lib/audio/transcript.ts`
  - browser speech-recognition helper

## Runtime State Machine

1. `loading`
2. `ready`
3. `countdown`
4. `playing`
5. `recording`
6. `uploading`
7. `transition`
8. `completed`
9. `error`

## Timing Policy

- intro countdown: `3s`
- between questions: `2s`
- no-response timeout: `8s`
- silence close threshold: `2.5s`
- minimum valid speech window: `1.2s`
- max answer duration:
  - `easy`: `45s`
  - `medium`: `60s`
  - `hard`: `90s`

## API Surface

### Professor preparation

- `GET /api/students/voice-profiles`
- `GET /api/students/voice-profiles/{profile_id}`
- `POST /api/students/voice-profiles`
- `POST /api/students/voice-profiles/{profile_id}/reference-audio`
- `POST /api/students/voice-profiles/{profile_id}/clone`
- `GET /api/professor/exams/{exam_id}/tts`
- `POST /api/professor/exams/{exam_id}/tts/generate`

### Student runtime

- `POST /api/student/exam-sessions`
- `GET /api/student/exam-sessions/{session_id}`
- `POST /api/student/exam-sessions/{session_id}/start`
- `GET /api/student/exam-sessions/{session_id}/items/{question_number}/question-audio`
- `POST /api/student/exam-sessions/{session_id}/items/{question_number}/answer-audio`
- `GET /api/student/exam-sessions/{session_id}/result`

## Local Qwen3-TTS Target

The primary deployment target is a local `Qwen3-TTS` runtime.

Required environment configuration:

- `QWEN_TTS_MODEL_PATH`
- `QWEN_TTS_DEVICE_MAP`
- `QWEN_TTS_DTYPE`
- `QWEN_TTS_ATTN_IMPLEMENTATION`
- `QWEN_TTS_LANGUAGE`
- `QWEN_TTS_X_VECTOR_ONLY_MODE`

The clone flow assumes:

1. reference audio is uploaded
2. reference text is stored
3. local `Qwen3-TTS` creates a reusable clone prompt artifact
4. each confirmed question is synthesized to a local wav file

## Delivery Status

Implemented in code:

- runtime DB models
- voice profile expansion
- local Qwen3-TTS adapter shape
- TTS asset generation route
- student session CRUD and answer submission flow
- automatic student runtime page with silence detection
- plan document in repository root

## Known Limitation

The repository still does not bundle a local `Qwen3-TTS` package, model weights, or an offline whisper model.

Because of that, the code is implemented for the local-Qwen target but remains environment-dependent:

- if local `Qwen3-TTS` is installed and configured, generated wav files are served from the backend
- if it is not installed, browser speech fallback is used only as a safe development fallback
- if offline whisper is not installed, submitted browser transcript text is used first

## Follow-up Tasks

These items are intentionally left for the next implementation step.

### 1. Frontend production build investigation

Current status:

- `next dev` works
- `npx tsc --noEmit` passes
- `next build` fails with `Build failed because of webpack errors`
- the current environment does not emit a more specific webpack stack trace

Next action:

- reproduce the build failure with a verbose or isolated build setup
- identify which module or browser API usage is breaking the production bundle
- fix the production build before deployment packaging

### 2. Local Qwen3-TTS runtime enablement

Current status:

- the code targets local `Qwen3-TTS` first
- runtime validation currently falls back to `browser-speech-synthesis`
- no local Qwen runtime or model weights are installed in this environment

Required next action:

- install local `Qwen3-TTS` runtime dependencies
- provision model weights and set `QWEN_TTS_MODEL_PATH`
- verify `torch`, `qwen_tts`, and `soundfile` are available in the backend runtime
- run clone generation and wav synthesis end-to-end with the real local provider
- disable or reduce browser fallback once local runtime is stable
