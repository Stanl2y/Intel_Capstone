'use client';

import React, { useEffect, useMemo, useState } from 'react';

import { apiRequest } from '@/lib/api';
import { Exam } from '@/types/dashboard';
import { ExamSession, QuestionAudioAsset, QuestionAudioGenerationResponse, VoiceProfile } from '@/types/runtime';

interface RuntimePanelProps {
  selectedExam: Exam;
  confirmed: boolean;
}

export default function RuntimePanel({ selectedExam, confirmed }: RuntimePanelProps) {
  const [voiceProfiles, setVoiceProfiles] = useState<VoiceProfile[]>([]);
  const [selectedProfileId, setSelectedProfileId] = useState<number | null>(null);
  const [audioAssets, setAudioAssets] = useState<QuestionAudioAsset[]>([]);
  const [launchSession, setLaunchSession] = useState<ExamSession | null>(null);
  const [status, setStatus] = useState('학생 음성 프로필과 응시 세션을 준비하세요.');

  const [studentId, setStudentId] = useState('student-001');
  const [moodValue, setMoodValue] = useState('calm');
  const [referenceText, setReferenceText] = useState('안녕하세요. 저는 음성 클론 테스트를 위한 기준 문장을 읽고 있습니다.');
  const [referenceAudio, setReferenceAudio] = useState<File | null>(null);

  const [busy, setBusy] = useState<string | null>(null);

  const selectedProfile = useMemo(
    () => voiceProfiles.find((profile) => profile.id === selectedProfileId) ?? null,
    [voiceProfiles, selectedProfileId],
  );

  const readyAssetsCount = audioAssets.filter((asset) => asset.status === 'ready').length;

  const loadVoiceProfiles = async (preferredId?: number | null) => {
    const profiles = await apiRequest<VoiceProfile[]>(`/api/students/voice-profiles?exam_id=${selectedExam.id}`);
    setVoiceProfiles(profiles);
    if (profiles.length === 0) {
      setSelectedProfileId(null);
      setAudioAssets([]);
      return;
    }
    const nextId = preferredId ?? selectedProfileId ?? profiles[0].id;
    const exists = profiles.some((profile) => profile.id === nextId);
    setSelectedProfileId(exists ? nextId : profiles[0].id);
  };

  const loadAudioAssets = async (voiceProfileId: number) => {
    if (!confirmed) {
      setAudioAssets([]);
      return;
    }
    try {
      const assets = await apiRequest<QuestionAudioAsset[]>(
        `/api/professor/exams/${selectedExam.id}/tts?voice_profile_id=${voiceProfileId}`,
      );
      setAudioAssets(assets);
    } catch {
      setAudioAssets([]);
    }
  };

  useEffect(() => {
    void loadVoiceProfiles();
    setLaunchSession(null);
  }, [selectedExam.id]);

  useEffect(() => {
    if (selectedProfileId == null) return;
    void loadAudioAssets(selectedProfileId);
  }, [selectedProfileId, confirmed, selectedExam.id]);

  const createProfile = async () => {
    setBusy('create-profile');
    try {
      const created = await apiRequest<VoiceProfile>('/api/students/voice-profiles', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          exam_id: selectedExam.id,
          student_id: studentId,
          mood_value: moodValue,
          tts_style: { rate: 1, pitch: 1 },
          reference_text: referenceText,
        }),
      });
      setStatus(`음성 프로필을 생성했습니다. (ID: ${created.id})`);
      await loadVoiceProfiles(created.id);
    } catch (error) {
      setStatus(`음성 프로필 생성 실패: ${(error as Error).message}`);
    } finally {
      setBusy(null);
    }
  };

  const uploadReferenceAudio = async () => {
    if (!selectedProfile || !referenceAudio) return;
    setBusy('upload-reference');
    try {
      const form = new FormData();
      form.append('reference_audio', referenceAudio);
      form.append('reference_text', referenceText);
      await apiRequest(`/api/students/voice-profiles/${selectedProfile.id}/reference-audio`, {
        method: 'POST',
        body: form,
      });
      setStatus('기준 음성을 업로드했습니다.');
      await loadVoiceProfiles(selectedProfile.id);
    } catch (error) {
      setStatus(`기준 음성 업로드 실패: ${(error as Error).message}`);
    } finally {
      setBusy(null);
    }
  };

  const cloneVoice = async () => {
    if (!selectedProfile) return;
    setBusy('clone-voice');
    try {
      const cloned = await apiRequest<VoiceProfile>(`/api/students/voice-profiles/${selectedProfile.id}/clone`, {
        method: 'POST',
      });
      setStatus(`보이스 준비 완료: ${cloned.provider}`);
      await loadVoiceProfiles(selectedProfile.id);
    } catch (error) {
      setStatus(`보이스 준비 실패: ${(error as Error).message}`);
    } finally {
      setBusy(null);
    }
  };

  const generateTtsAssets = async () => {
    if (!selectedProfile) return;
    setBusy('generate-tts');
    try {
      const response = await apiRequest<QuestionAudioGenerationResponse>(
        `/api/professor/exams/${selectedExam.id}/tts/generate`,
        {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ voice_profile_id: selectedProfile.id }),
        },
      );
      setAudioAssets(response.assets);
      setStatus(`문항 음성 자산을 준비했습니다. (${response.provider})`);
    } catch (error) {
      setStatus(`문항 음성 자산 생성 실패: ${(error as Error).message}`);
    } finally {
      setBusy(null);
    }
  };

  const createSession = async () => {
    if (!selectedProfile) return;
    setBusy('create-session');
    try {
      const session = await apiRequest<ExamSession>('/api/student/exam-sessions', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          exam_id: selectedExam.id,
          voice_profile_id: selectedProfile.id,
        }),
      });
      setLaunchSession(session);
      setStatus(`응시 세션을 발급했습니다. Session #${session.id}`);
    } catch (error) {
      setStatus(`응시 세션 발급 실패: ${(error as Error).message}`);
    } finally {
      setBusy(null);
    }
  };

  return (
    <section className="rounded-[28px] border border-white/80 bg-white p-6 shadow-sm">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <p className="text-sm font-semibold text-slate-500">Runtime Lab</p>
          <h2 className="mt-1 text-xl font-extrabold text-slate-900">Voice / TTS / Session</h2>
          <p className="mt-2 max-w-3xl text-sm leading-relaxed text-slate-500">
            Qwen3-TTS local 구성을 우선으로 사용하고, 현재 환경에 엔진이 없으면 browser speech fallback으로 동작합니다.
          </p>
        </div>
        <div className="rounded-2xl border border-slate-200 bg-slate-50 px-4 py-3 text-right">
          <p className="text-xs font-bold uppercase tracking-[0.18em] text-slate-400">Status</p>
          <p className="mt-1 max-w-[360px] text-sm font-medium text-slate-700">{status}</p>
        </div>
      </div>

      <div className="mt-5 grid gap-5 xl:grid-cols-[1.1fr_0.9fr]">
        <div className="rounded-[24px] border border-slate-200 bg-slate-50 p-5">
          <div className="flex items-center justify-between gap-3">
            <div>
              <h3 className="text-base font-extrabold text-slate-900">1. 학생 음성 프로필</h3>
              <p className="mt-1 text-sm text-slate-500">학생별 기준 음성과 reference text를 등록합니다.</p>
            </div>
            <button
              type="button"
              onClick={() => void loadVoiceProfiles(selectedProfileId)}
              className="rounded-xl border border-slate-200 bg-white px-3 py-2 text-xs font-bold text-slate-600"
            >
              새로고침
            </button>
          </div>

          <div className="mt-4 grid gap-3 md:grid-cols-2">
            <input
              className="rounded-2xl border border-slate-200 bg-white px-4 py-3 text-sm text-slate-900 outline-none"
              value={studentId}
              onChange={(event) => setStudentId(event.target.value)}
              placeholder="student-001"
            />
            <input
              className="rounded-2xl border border-slate-200 bg-white px-4 py-3 text-sm text-slate-900 outline-none"
              value={moodValue}
              onChange={(event) => setMoodValue(event.target.value)}
              placeholder="calm"
            />
          </div>
          <textarea
            className="mt-3 w-full rounded-2xl border border-slate-200 bg-white px-4 py-3 text-sm text-slate-900 outline-none"
            rows={3}
            value={referenceText}
            onChange={(event) => setReferenceText(event.target.value)}
            placeholder="Qwen3-TTS reference text"
          />
          <div className="mt-3 flex flex-wrap items-center gap-3">
            <button
              type="button"
              onClick={createProfile}
              disabled={busy === 'create-profile'}
              className="rounded-2xl bg-slate-900 px-4 py-3 text-sm font-bold text-white disabled:opacity-50"
            >
              {busy === 'create-profile' ? '생성 중...' : '프로필 생성'}
            </button>
            <select
              className="min-w-[220px] rounded-2xl border border-slate-200 bg-white px-4 py-3 text-sm text-slate-900 outline-none"
              value={selectedProfileId ?? ''}
              onChange={(event) => setSelectedProfileId(Number(event.target.value))}
            >
              <option value="" disabled>
                프로필 선택
              </option>
              {voiceProfiles.map((profile) => (
                <option key={profile.id} value={profile.id}>
                  #{profile.id} {profile.student_id} · {profile.cloning_status}
                </option>
              ))}
            </select>
          </div>

          {selectedProfile && (
            <div className="mt-4 rounded-2xl border border-slate-200 bg-white p-4">
              <div className="flex flex-wrap items-center justify-between gap-3">
                <div>
                  <p className="text-sm font-bold text-slate-900">{selectedProfile.student_id}</p>
                  <p className="mt-1 text-xs text-slate-500">
                    provider: {selectedProfile.provider} · status: {selectedProfile.cloning_status}
                  </p>
                </div>
                <span className="rounded-full bg-slate-100 px-3 py-1 text-xs font-bold text-slate-600">
                  mood: {selectedProfile.mood_value}
                </span>
              </div>
              <input
                type="file"
                accept="audio/*"
                className="mt-4 block w-full text-sm text-slate-600"
                onChange={(event) => setReferenceAudio(event.target.files?.[0] ?? null)}
              />
              <div className="mt-3 flex flex-wrap gap-3">
                <button
                  type="button"
                  onClick={uploadReferenceAudio}
                  disabled={!referenceAudio || busy === 'upload-reference'}
                  className="rounded-2xl border border-slate-200 bg-white px-4 py-3 text-sm font-bold text-slate-700 disabled:opacity-50"
                >
                  {busy === 'upload-reference' ? '업로드 중...' : '기준 음성 업로드'}
                </button>
                <button
                  type="button"
                  onClick={cloneVoice}
                  disabled={busy === 'clone-voice' || !selectedProfile.reference_audio_path}
                  className="rounded-2xl border border-sky-200 bg-sky-50 px-4 py-3 text-sm font-bold text-sky-700 disabled:opacity-50"
                >
                  {busy === 'clone-voice' ? '준비 중...' : '보이스 준비'}
                </button>
              </div>
              {selectedProfile.last_error ? (
                <p className="mt-3 rounded-2xl border border-amber-200 bg-amber-50 px-4 py-3 text-sm font-medium text-amber-700">
                  {selectedProfile.last_error}
                </p>
              ) : null}
            </div>
          )}
        </div>

        <div className="rounded-[24px] border border-slate-200 bg-slate-50 p-5">
          <h3 className="text-base font-extrabold text-slate-900">2. TTS 준비 및 응시 세션</h3>
          <p className="mt-1 text-sm text-slate-500">
            확정된 20문항을 음성 자산으로 준비하고, 학생 응시 페이지 링크를 발급합니다.
          </p>

          <div className="mt-4 grid gap-3 sm:grid-cols-2">
            <div className="rounded-2xl border border-slate-200 bg-white p-4">
              <p className="text-xs font-bold uppercase tracking-[0.18em] text-slate-400">Question Set</p>
              <p className="mt-2 text-lg font-extrabold text-slate-900">{confirmed ? 'Confirmed' : 'Not Confirmed'}</p>
              <p className="mt-1 text-sm text-slate-500">확정된 문항 세트만 TTS 준비가 가능합니다.</p>
            </div>
            <div className="rounded-2xl border border-slate-200 bg-white p-4">
              <p className="text-xs font-bold uppercase tracking-[0.18em] text-slate-400">Audio Assets</p>
              <p className="mt-2 text-lg font-extrabold text-slate-900">{readyAssetsCount} / 20 Ready</p>
              <p className="mt-1 text-sm text-slate-500">browser fallback일 경우 오디오 파일 없이 재생 메타데이터만 생성됩니다.</p>
            </div>
          </div>

          <div className="mt-4 flex flex-wrap gap-3">
            <button
              type="button"
              onClick={generateTtsAssets}
              disabled={!selectedProfile || !confirmed || busy === 'generate-tts'}
              className="rounded-2xl bg-slate-900 px-4 py-3 text-sm font-bold text-white disabled:opacity-50"
            >
              {busy === 'generate-tts' ? '준비 중...' : '20문항 TTS 준비'}
            </button>
            <button
              type="button"
              onClick={createSession}
              disabled={!selectedProfile || readyAssetsCount !== 20 || busy === 'create-session'}
              className="rounded-2xl border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm font-bold text-emerald-700 disabled:opacity-50"
            >
              {busy === 'create-session' ? '발급 중...' : '응시 세션 발급'}
            </button>
          </div>

          <div className="mt-4 max-h-[280px] overflow-y-auto rounded-2xl border border-slate-200 bg-white p-4">
            <div className="flex items-center justify-between gap-3">
              <p className="text-sm font-bold text-slate-900">문항 음성 자산</p>
              <span className="text-xs font-medium text-slate-400">{audioAssets.length} items</span>
            </div>
            <div className="mt-3 space-y-2">
              {audioAssets.length === 0 ? (
                <p className="text-sm text-slate-500">아직 준비된 자산이 없습니다.</p>
              ) : (
                audioAssets.map((asset) => (
                  <div key={asset.id} className="rounded-xl border border-slate-200 bg-slate-50 px-4 py-3">
                    <div className="flex items-center justify-between gap-3">
                      <p className="text-sm font-bold text-slate-900">Q{asset.question_number}</p>
                      <span className="text-xs font-bold text-slate-500">{asset.status}</span>
                    </div>
                    <p className="mt-1 text-xs text-slate-500">{asset.provider}</p>
                  </div>
                ))
              )}
            </div>
          </div>

          {launchSession && (
            <a
              href={launchSession.launch_url}
              target="_blank"
              rel="noreferrer"
              className="mt-4 flex items-center justify-between rounded-2xl border border-slate-200 bg-white px-4 py-4 text-sm font-bold text-slate-700 transition hover:border-slate-300"
            >
              <span>시험으로 이동: Session #{launchSession.id}</span>
              <span className="text-xs text-slate-400">학생 응시 페이지</span>
            </a>
          )}
        </div>
      </div>
    </section>
  );
}
