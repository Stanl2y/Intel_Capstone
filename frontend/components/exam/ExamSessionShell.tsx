'use client';

import React, { useEffect, useMemo, useRef, useState } from 'react';

import { apiRequest, buildApiUrl } from '@/lib/api';
import { speakQuestionText, stopSpeechPlayback } from '@/lib/audio/player';
import { createSilenceDetector, SilenceDetectorController } from '@/lib/audio/silenceDetector';
import { createTranscriptController, TranscriptController } from '@/lib/audio/transcript';
import { ExamSession, ExamSessionAnswerResponse, ExamSessionItem } from '@/types/runtime';

type SessionStage =
  | 'loading'
  | 'ready'
  | 'countdown'
  | 'playing'
  | 'recording'
  | 'uploading'
  | 'transition'
  | 'completed'
  | 'error';

const TIMING_POLICY = {
  introCountdownSeconds: 3,
  transitionSeconds: 2,
  noResponseMs: 8000,
  silenceMs: 2500,
  minSpeechMs: 1200,
  maxDurationMsByDifficulty: {
    easy: 45000,
    medium: 60000,
    hard: 90000,
  },
} as const;

function getActiveItem(session: ExamSession | null): ExamSessionItem | null {
  if (!session) return null;
  return (
    session.items.find((item) => item.question_number === session.current_question_number) ??
    session.items.find((item) => item.status !== 'graded') ??
    session.items[0] ??
    null
  );
}

function pickRecordingMimeType(): string {
  if (typeof window === 'undefined' || typeof MediaRecorder === 'undefined') return '';
  const candidates = ['audio/webm;codecs=opus', 'audio/webm', 'audio/mp4'];
  return candidates.find((candidate) => MediaRecorder.isTypeSupported(candidate)) ?? '';
}

interface ExamSessionShellProps {
  sessionId: number;
}

export default function ExamSessionShell({ sessionId }: ExamSessionShellProps) {
  const [session, setSession] = useState<ExamSession | null>(null);
  const [stage, setStage] = useState<SessionStage>('loading');
  const [statusMessage, setStatusMessage] = useState('세션을 불러오는 중입니다.');
  const [countdown, setCountdown] = useState(0);
  const [level, setLevel] = useState(0);
  const [liveTranscript, setLiveTranscript] = useState('');
  const [transcriptSupported, setTranscriptSupported] = useState(false);

  const sessionRef = useRef<ExamSession | null>(null);
  const currentItemRef = useRef<ExamSessionItem | null>(null);
  const streamRef = useRef<MediaStream | null>(null);
  const mediaRecorderRef = useRef<MediaRecorder | null>(null);
  const detectorRef = useRef<SilenceDetectorController | null>(null);
  const transcriptControllerRef = useRef<TranscriptController | null>(null);
  const audioRef = useRef<HTMLAudioElement | null>(null);
  const intervalRef = useRef<number | null>(null);
  const timeoutRef = useRef<number | null>(null);
  const chunksRef = useRef<BlobPart[]>([]);
  const answerStartedAtRef = useRef('');
  const answerEndedAtRef = useRef('');
  const stopReasonRef = useRef('');
  const playbackWindowRef = useRef({ startedAt: '', endedAt: '' });
  const liveTranscriptRef = useRef('');
  const mountedRef = useRef(true);

  const recordingMimeType = useMemo(() => pickRecordingMimeType(), []);
  const activeItem = useMemo(() => getActiveItem(session), [session]);
  const answeredCount = useMemo(
    () => session?.items.filter((item) => item.answer_audio_path || item.status === 'graded').length ?? 0,
    [session],
  );
  const maxDurationMs = useMemo(() => {
    const difficulty = session?.exam_difficulty ?? 'medium';
    if (difficulty === 'easy') return TIMING_POLICY.maxDurationMsByDifficulty.easy;
    if (difficulty === 'hard') return TIMING_POLICY.maxDurationMsByDifficulty.hard;
    return TIMING_POLICY.maxDurationMsByDifficulty.medium;
  }, [session?.exam_difficulty]);

  useEffect(() => {
    sessionRef.current = session;
  }, [session]);

  useEffect(() => {
    liveTranscriptRef.current = liveTranscript;
  }, [liveTranscript]);

  useEffect(() => {
    mountedRef.current = true;
    const loadSession = async () => {
      setStage('loading');
      setStatusMessage('세션을 불러오는 중입니다.');
      try {
        const loaded = await apiRequest<ExamSession>(`/api/student/exam-sessions/${sessionId}`);
        if (!mountedRef.current) return;
        setSession(loaded);
        if (loaded.status === 'completed') {
          setStage('completed');
          setStatusMessage('이미 완료된 세션입니다.');
        } else {
          setStage('ready');
          setStatusMessage('시작 버튼을 누르면 자동 진행이 시작됩니다.');
        }
      } catch (error) {
        if (!mountedRef.current) return;
        setStage('error');
        setStatusMessage(`세션 조회 실패: ${(error as Error).message}`);
      }
    };

    void loadSession();

    return () => {
      mountedRef.current = false;
      clearRuntimeTimers();
      stopPlayback();
      stopDetector();
      stopTranscriptController();
      releaseMediaStream();
    };
  }, [sessionId]);

  function clearRuntimeTimers(): void {
    if (intervalRef.current !== null) {
      window.clearInterval(intervalRef.current);
      intervalRef.current = null;
    }
    if (timeoutRef.current !== null) {
      window.clearTimeout(timeoutRef.current);
      timeoutRef.current = null;
    }
  }

  function stopPlayback(): void {
    stopSpeechPlayback();
    if (audioRef.current) {
      audioRef.current.pause();
      audioRef.current.src = '';
      audioRef.current = null;
    }
  }

  function stopDetector(): void {
    detectorRef.current?.stop();
    detectorRef.current = null;
  }

  function stopTranscriptController(clear = true): void {
    try {
      transcriptControllerRef.current?.stop();
    } catch {
      // Browser speech recognition throws if stop is called after implicit close.
    }
    if (clear) {
      transcriptControllerRef.current = null;
    }
  }

  function releaseMediaStream(): void {
    if (!streamRef.current) return;
    streamRef.current.getTracks().forEach((track) => track.stop());
    streamRef.current = null;
  }

  async function ensureMediaStream(): Promise<MediaStream> {
    if (streamRef.current && streamRef.current.active) return streamRef.current;
    if (!navigator.mediaDevices?.getUserMedia) {
      throw new Error('이 브라우저는 마이크 입력을 지원하지 않습니다.');
    }
    const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
    streamRef.current = stream;
    return stream;
  }

  function runCountdown(nextStage: 'countdown' | 'transition', seconds: number, message: string, onComplete: () => void): void {
    clearRuntimeTimers();
    setStage(nextStage);
    setCountdown(seconds);
    setStatusMessage(message);

    intervalRef.current = window.setInterval(() => {
      setCountdown((current) => {
        if (current <= 1) {
          if (intervalRef.current !== null) {
            window.clearInterval(intervalRef.current);
            intervalRef.current = null;
          }
          timeoutRef.current = window.setTimeout(() => {
            onComplete();
          }, 0);
          return 0;
        }
        return current - 1;
      });
    }, 1000);
  }

  async function playQuestionAudioFile(targetSession: ExamSession, item: ExamSessionItem): Promise<{ startedAt: string; endedAt: string }> {
    return new Promise((resolve, reject) => {
      const audio = new Audio(
        buildApiUrl(`/api/student/exam-sessions/${targetSession.id}/items/${item.question_number}/question-audio`),
      );
      audioRef.current = audio;
      let startedAt = '';

      audio.onplay = () => {
        startedAt = new Date().toISOString();
      };
      audio.onended = () => {
        audioRef.current = null;
        resolve({
          startedAt: startedAt || new Date().toISOString(),
          endedAt: new Date().toISOString(),
        });
      };
      audio.onerror = () => {
        audioRef.current = null;
        reject(new Error('생성된 문제 오디오 재생에 실패했습니다.'));
      };

      void audio.play().catch((error) => {
        audioRef.current = null;
        reject(error);
      });
    });
  }

  async function playCurrentQuestion(targetSession?: ExamSession): Promise<void> {
    const nextSession = targetSession ?? sessionRef.current;
    const nextItem = getActiveItem(nextSession ?? null);
    if (!nextSession || !nextItem) {
      setStage('error');
      setStatusMessage('다음 문항을 찾을 수 없습니다.');
      return;
    }

    currentItemRef.current = nextItem;
    stopPlayback();
    setLiveTranscript('');
    setLevel(0);
    setCountdown(0);
    setStage('playing');
    setStatusMessage(`Q${nextItem.question_number}. 문제를 재생하는 중입니다.`);

    try {
      try {
        if (nextSession.voice_profile.provider === 'qwen3-tts-local') {
          playbackWindowRef.current = await playQuestionAudioFile(nextSession, nextItem);
        } else {
          playbackWindowRef.current = await speakQuestionText(nextItem.question.prompt, {
            moodValue: nextSession.voice_profile.mood_value,
            ttsStyle: nextSession.voice_profile.tts_style,
          });
        }
      } catch {
        playbackWindowRef.current = await speakQuestionText(nextItem.question.prompt, {
          moodValue: nextSession.voice_profile.mood_value,
          ttsStyle: nextSession.voice_profile.tts_style,
        });
      }
      await beginRecording(nextItem);
    } catch (error) {
      setStage('error');
      setStatusMessage(`문제 재생 실패: ${(error as Error).message}`);
    }
  }

  async function beginRecording(item: ExamSessionItem): Promise<void> {
    try {
      const stream = await ensureMediaStream();
      if (typeof MediaRecorder === 'undefined') {
        throw new Error('이 브라우저는 녹음을 지원하지 않습니다.');
      }

      setStage('recording');
      setStatusMessage(`Q${item.question_number}. 답변을 시작하세요. 침묵 2.5초 후 자동 종료됩니다.`);
      setLiveTranscript('');
      setLevel(0);
      answerStartedAtRef.current = new Date().toISOString();
      answerEndedAtRef.current = '';
      stopReasonRef.current = '';
      chunksRef.current = [];

      const transcriptController = createTranscriptController((value) => {
        setLiveTranscript(value);
      });
      setTranscriptSupported(transcriptController.supported);
      transcriptControllerRef.current = transcriptController;
      if (transcriptController.supported) {
        try {
          transcriptController.start();
        } catch {
          // SpeechRecognition start may fail if the browser denies it for the current turn.
        }
      }

      const recorder = recordingMimeType
        ? new MediaRecorder(stream, { mimeType: recordingMimeType })
        : new MediaRecorder(stream);
      mediaRecorderRef.current = recorder;
      recorder.ondataavailable = (event: BlobEvent) => {
        if (event.data.size > 0) {
          chunksRef.current.push(event.data);
        }
      };
      recorder.onstop = () => {
        void finalizeRecording();
      };
      recorder.start(250);

      const detector = createSilenceDetector(stream, {
        noResponseMs: TIMING_POLICY.noResponseMs,
        silenceMs: TIMING_POLICY.silenceMs,
        minSpeechMs: TIMING_POLICY.minSpeechMs,
        maxDurationMs,
        onLevel: (value) => setLevel(Math.min(1, value * 18)),
        onSpeechStart: () => {
          setStatusMessage(`Q${item.question_number}. 답변을 인식하는 중입니다.`);
        },
        onNoResponse: () => {
          stopRecording('no_response');
        },
        onSilenceTimeout: () => {
          stopRecording('silence_timeout');
        },
        onMaxDuration: () => {
          stopRecording('max_duration');
        },
      });
      detectorRef.current = detector;
      detector.start();
    } catch (error) {
      setStage('error');
      setStatusMessage(`녹음 시작 실패: ${(error as Error).message}`);
    }
  }

  function stopRecording(reason: string): void {
    if (stopReasonRef.current) return;
    stopReasonRef.current = reason;
    answerEndedAtRef.current = new Date().toISOString();
    stopDetector();
    stopTranscriptController(false);
    setStage('uploading');
    setStatusMessage(reason === 'no_response' ? '무응답으로 저장 중입니다.' : '답변을 저장하는 중입니다.');

    const recorder = mediaRecorderRef.current;
    if (recorder && recorder.state !== 'inactive') {
      recorder.stop();
      return;
    }
    void finalizeRecording();
  }

  async function finalizeRecording(): Promise<void> {
    const nextSession = sessionRef.current;
    const nextItem = currentItemRef.current;
    if (!nextSession || !nextItem) return;

    mediaRecorderRef.current = null;
    const answerStartedAt = answerStartedAtRef.current || new Date().toISOString();
    const answerEndedAt = answerEndedAtRef.current || new Date().toISOString();
    const durationMs = Math.max(0, new Date(answerEndedAt).getTime() - new Date(answerStartedAt).getTime());
    const finalTranscript = (
      transcriptControllerRef.current?.getTranscript() ||
      liveTranscriptRef.current ||
      ''
    ).trim();
    stopTranscriptController();
    setLevel(0);

    const mimeType = recordingMimeType || 'audio/webm';
    const extension = mimeType.includes('mp4') ? 'mp4' : 'webm';
    const blob = new Blob(chunksRef.current, { type: mimeType });
    chunksRef.current = [];

    const form = new FormData();
    form.append(
      'answer_audio',
      new File([blob], `q${String(nextItem.question_number).padStart(2, '0')}.${extension}`, { type: mimeType }),
    );
    form.append('answer_transcript', finalTranscript);
    form.append('end_reason', stopReasonRef.current || 'manual_finish');
    form.append('answer_started_at', answerStartedAt);
    form.append('answer_ended_at', answerEndedAt);
    form.append('answer_duration_ms', String(durationMs));
    form.append('playback_started_at', playbackWindowRef.current.startedAt);
    form.append('playback_ended_at', playbackWindowRef.current.endedAt);

    try {
      const submitted = await apiRequest<ExamSessionAnswerResponse>(
        `/api/student/exam-sessions/${nextSession.id}/items/${nextItem.question_number}/answer-audio`,
        {
          method: 'POST',
          body: form,
        },
      );
      if (!mountedRef.current) return;
      setSession(submitted.session);
      if (submitted.completed) {
        setStage('completed');
        setStatusMessage('응시와 채점이 완료되었습니다.');
        releaseMediaStream();
        return;
      }

      runCountdown('transition', TIMING_POLICY.transitionSeconds, '다음 문항을 준비합니다.', () => {
        void playCurrentQuestion(submitted.session);
      });
    } catch (error) {
      if (!mountedRef.current) return;
      setStage('error');
      setStatusMessage(`답변 저장 실패: ${(error as Error).message}`);
    } finally {
      stopReasonRef.current = '';
    }
  }

  async function startExam(): Promise<void> {
    if (!session) return;
    try {
      setStage('loading');
      setStatusMessage('마이크 권한을 확인하고 있습니다.');
      await ensureMediaStream();
      const started = await apiRequest<ExamSession>(`/api/student/exam-sessions/${session.id}/start`, {
        method: 'POST',
      });
      if (!mountedRef.current) return;
      setSession(started);
      runCountdown('countdown', TIMING_POLICY.introCountdownSeconds, '곧 첫 문항이 재생됩니다.', () => {
        void playCurrentQuestion(started);
      });
    } catch (error) {
      setStage('error');
      setStatusMessage(`시험 시작 실패: ${(error as Error).message}`);
    }
  }

  const resultSummary = session?.final_feedback?.summary ?? '';
  const competencyBreakdown = Object.entries(session?.final_feedback?.competency_breakdown ?? {});

  return (
    <main className="min-h-screen px-4 py-6 md:px-6">
      <div className="mx-auto max-w-5xl rounded-[36px] border border-white/80 bg-[rgba(249,247,244,0.86)] p-5 shadow-[0_28px_80px_rgba(71,66,60,0.14)] backdrop-blur-xl md:p-7">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div>
            <p className="text-sm font-semibold text-slate-500">Student Runtime</p>
            <h1 className="mt-1 text-3xl font-extrabold text-slate-900">
              {session?.exam_title ?? `Session #${sessionId}`}
            </h1>
            <p className="mt-2 text-sm text-slate-500">
              자동 재생, 침묵 감지 녹음, STT, 자동 채점까지 한 번에 진행됩니다.
            </p>
          </div>

          <div className="rounded-[28px] border border-slate-200 bg-white px-5 py-4 text-right shadow-sm">
            <p className="text-xs font-bold uppercase tracking-[0.18em] text-slate-400">Stage</p>
            <p className="mt-2 text-lg font-extrabold text-slate-900">{stage}</p>
            <p className="mt-2 max-w-[280px] text-sm text-slate-500">{statusMessage}</p>
          </div>
        </div>

        <div className="mt-6 grid gap-5 lg:grid-cols-[1.2fr_0.8fr]">
          <section className="rounded-[30px] border border-slate-200 bg-white p-6 shadow-sm">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div>
                <p className="text-sm font-semibold text-slate-500">Progress</p>
                <h2 className="mt-1 text-2xl font-extrabold text-slate-900">
                  {activeItem ? `Q${activeItem.question_number} / ${session?.items.length ?? 20}` : '준비 중'}
                </h2>
              </div>
              <div className="rounded-2xl border border-slate-200 bg-slate-50 px-4 py-3">
                <p className="text-xs font-bold uppercase tracking-[0.18em] text-slate-400">Answered</p>
                <p className="mt-1 text-lg font-extrabold text-slate-900">
                  {answeredCount} / {session?.items.length ?? 20}
                </p>
              </div>
            </div>

            <div className="mt-5 h-3 overflow-hidden rounded-full bg-slate-100">
              <div
                className="h-full rounded-full bg-slate-900 transition-all duration-500"
                style={{ width: `${session?.items.length ? (answeredCount / session.items.length) * 100 : 0}%` }}
              />
            </div>

            <div className="mt-6 rounded-[28px] border border-slate-200 bg-slate-50 p-5">
              <div className="flex items-center justify-between gap-3">
                <p className="text-sm font-bold text-slate-900">현재 문항</p>
                {countdown > 0 ? (
                  <span className="rounded-full bg-slate-900 px-3 py-1 text-xs font-bold text-white">
                    {countdown}s
                  </span>
                ) : null}
              </div>
              <p className="mt-4 text-lg leading-relaxed text-slate-900">
                {activeItem?.question.prompt ?? '시작 버튼을 누르면 첫 문항이 재생됩니다.'}
              </p>
              <p className="mt-4 text-sm text-slate-500">
                문제 재생이 끝나면 답변 녹음이 자동으로 시작되고, 침묵 2.5초 후 자동 종료됩니다.
              </p>
            </div>

            <div className="mt-5 grid gap-4 md:grid-cols-2">
              <div className="rounded-[24px] border border-slate-200 bg-slate-50 p-5">
                <p className="text-xs font-bold uppercase tracking-[0.18em] text-slate-400">Microphone Level</p>
                <div className="mt-4 h-4 overflow-hidden rounded-full bg-white">
                  <div
                    className="h-full rounded-full bg-emerald-500 transition-all duration-150"
                    style={{ width: `${Math.min(level * 100, 100)}%` }}
                  />
                </div>
                <p className="mt-3 text-sm text-slate-500">
                  발화가 감지되면 자동으로 계속 듣고, 무음이 길어지면 제출합니다.
                </p>
              </div>

              <div className="rounded-[24px] border border-slate-200 bg-slate-50 p-5">
                <p className="text-xs font-bold uppercase tracking-[0.18em] text-slate-400">Transcript</p>
                <p className="mt-3 text-sm font-medium text-slate-700">
                  {transcriptSupported ? '브라우저 STT 활성화' : '브라우저 STT 미지원, 서버 STT 의존'}
                </p>
                <p className="mt-3 min-h-[84px] text-sm leading-relaxed text-slate-500">
                  {liveTranscript || '답변 중 전사 텍스트가 여기에 표시됩니다.'}
                </p>
              </div>
            </div>

            <div className="mt-5 flex flex-wrap gap-3">
              <button
                type="button"
                onClick={() => void startExam()}
                disabled={stage !== 'ready' && stage !== 'error'}
                className="rounded-2xl bg-slate-900 px-5 py-3 text-sm font-bold text-white disabled:opacity-50"
              >
                {session?.status === 'in_progress' ? '응시 재개' : '응시 시작'}
              </button>
              <button
                type="button"
                onClick={() => stopRecording('manual_finish')}
                disabled={stage !== 'recording'}
                className="rounded-2xl border border-slate-200 bg-white px-5 py-3 text-sm font-bold text-slate-700 disabled:opacity-50"
              >
                답변 완료
              </button>
            </div>
          </section>

          <aside className="space-y-5">
            <section className="rounded-[30px] border border-slate-200 bg-white p-5 shadow-sm">
              <p className="text-xs font-bold uppercase tracking-[0.18em] text-slate-400">Session</p>
              <div className="mt-4 space-y-3 text-sm text-slate-600">
                <div className="flex items-center justify-between gap-3">
                  <span>Session ID</span>
                  <span className="font-bold text-slate-900">#{sessionId}</span>
                </div>
                <div className="flex items-center justify-between gap-3">
                  <span>Student</span>
                  <span className="font-bold text-slate-900">{session?.student_id ?? '-'}</span>
                </div>
                <div className="flex items-center justify-between gap-3">
                  <span>Voice Provider</span>
                  <span className="font-bold text-slate-900">{session?.voice_profile.provider ?? '-'}</span>
                </div>
                <div className="flex items-center justify-between gap-3">
                  <span>Difficulty</span>
                  <span className="font-bold text-slate-900">{session?.exam_difficulty ?? '-'}</span>
                </div>
                <div className="flex items-center justify-between gap-3">
                  <span>Max Answer</span>
                  <span className="font-bold text-slate-900">{Math.round(maxDurationMs / 1000)}s</span>
                </div>
              </div>
            </section>

            <section className="rounded-[30px] border border-slate-200 bg-white p-5 shadow-sm">
              <p className="text-xs font-bold uppercase tracking-[0.18em] text-slate-400">Policy</p>
              <ul className="mt-4 space-y-2 text-sm leading-relaxed text-slate-600">
                <li>문제는 자동 재생됩니다.</li>
                <li>문제 종료 직후 답변 녹음이 자동 시작됩니다.</li>
                <li>무응답 8초면 해당 문항은 빈 답변으로 저장됩니다.</li>
                <li>침묵 2.5초 또는 최대 시간 도달 시 자동 제출됩니다.</li>
              </ul>
            </section>
          </aside>
        </div>

        {stage === 'completed' && session ? (
          <section className="mt-6 rounded-[30px] border border-slate-200 bg-white p-6 shadow-sm">
            <div className="flex flex-wrap items-start justify-between gap-4">
              <div>
                <p className="text-sm font-semibold text-slate-500">Result</p>
                <h2 className="mt-1 text-3xl font-extrabold text-slate-900">
                  총점 {session.total_score}점
                </h2>
                <p className="mt-3 text-sm leading-relaxed text-slate-500">
                  {resultSummary || '문항별 채점 결과와 종합 피드백을 확인하세요.'}
                </p>
              </div>
              <div className="rounded-[24px] border border-slate-200 bg-slate-50 px-4 py-4">
                <p className="text-xs font-bold uppercase tracking-[0.18em] text-slate-400">Strengths</p>
                <p className="mt-2 text-sm font-medium text-slate-700">
                  {(session.final_feedback.strengths ?? []).join(', ') || '집계 중'}
                </p>
                <p className="mt-4 text-xs font-bold uppercase tracking-[0.18em] text-slate-400">Weaknesses</p>
                <p className="mt-2 text-sm font-medium text-slate-700">
                  {(session.final_feedback.weaknesses ?? []).join(', ') || '집계 중'}
                </p>
              </div>
            </div>

            {competencyBreakdown.length > 0 ? (
              <div className="mt-5 grid gap-3 md:grid-cols-3">
                {competencyBreakdown.map(([name, values]) => (
                  <div key={name} className="rounded-2xl border border-slate-200 bg-slate-50 p-4">
                    <p className="text-sm font-bold text-slate-900">{name}</p>
                    <p className="mt-2 text-sm text-slate-500">
                      {values.score} / {values.max_score}
                    </p>
                  </div>
                ))}
              </div>
            ) : null}

            <div className="mt-5 space-y-3">
              {session.items.map((item) => (
                <article key={item.id} className="rounded-[24px] border border-slate-200 bg-slate-50 p-5">
                  <div className="flex flex-wrap items-center justify-between gap-3">
                    <h3 className="text-lg font-extrabold text-slate-900">Q{item.question_number}</h3>
                    <span className="rounded-full bg-white px-3 py-1 text-xs font-bold text-slate-600">
                      {item.score} / {item.max_score}
                    </span>
                  </div>
                  <p className="mt-3 text-sm leading-relaxed text-slate-900">{item.question.prompt}</p>
                  <p className="mt-3 text-sm text-slate-500">
                    전사: {item.answer_transcript || '전사 텍스트 없음'}
                  </p>
                  <p className="mt-3 text-sm text-slate-700">{item.rationale || '채점 근거 없음'}</p>
                  <div className="mt-3 flex flex-wrap gap-2">
                    {item.matched_keywords.map((keyword) => (
                      <span key={`${item.id}-${keyword}`} className="rounded-full bg-emerald-100 px-3 py-1 text-xs font-bold text-emerald-700">
                        {keyword}
                      </span>
                    ))}
                    {item.missing_keywords.map((keyword) => (
                      <span key={`${item.id}-missing-${keyword}`} className="rounded-full bg-amber-100 px-3 py-1 text-xs font-bold text-amber-700">
                        {keyword}
                      </span>
                    ))}
                  </div>
                </article>
              ))}
            </div>
          </section>
        ) : null}
      </div>
    </main>
  );
}
