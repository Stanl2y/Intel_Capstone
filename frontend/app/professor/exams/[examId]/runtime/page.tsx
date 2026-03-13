'use client';

import Link from 'next/link';
import { useParams } from 'next/navigation';
import React, { useEffect, useState } from 'react';

import RuntimePanel from '@/components/dashboard/RuntimePanel';
import { apiRequest } from '@/lib/api';
import { Exam, QuestionResponse } from '@/types/dashboard';

export default function ProfessorRuntimePage() {
  const params = useParams<{ examId: string }>();
  const examId = Number(params.examId);

  const [exam, setExam] = useState<Exam | null>(null);
  const [confirmed, setConfirmed] = useState(false);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  useEffect(() => {
    if (!Number.isFinite(examId) || examId <= 0) {
      setLoading(false);
      setError('잘못된 시험 경로입니다.');
      return;
    }

    const loadRuntimeContext = async () => {
      setLoading(true);
      setError('');
      try {
        const [loadedExam, questionResponse] = await Promise.all([
          apiRequest<Exam>(`/api/professor/exams/${examId}`),
          apiRequest<QuestionResponse>(`/api/professor/exams/${examId}/questions`),
        ]);
        setExam(loadedExam);
        setConfirmed(questionResponse.confirmed);
      } catch (loadError) {
        setError(`Runtime Lab 조회 실패: ${(loadError as Error).message}`);
      } finally {
        setLoading(false);
      }
    };

    void loadRuntimeContext();
  }, [examId]);

  if (loading) {
    return (
      <main className="min-h-screen px-4 py-6 md:px-6">
        <div className="mx-auto max-w-6xl rounded-[36px] border border-white/80 bg-[rgba(249,247,244,0.86)] p-8 shadow-[0_28px_80px_rgba(71,66,60,0.14)] backdrop-blur-xl">
          <p className="text-sm font-semibold text-slate-500">Voice Session</p>
          <h1 className="mt-2 text-3xl font-extrabold text-slate-900">Runtime Lab을 불러오는 중입니다.</h1>
        </div>
      </main>
    );
  }

  if (error || !exam) {
    return (
      <main className="min-h-screen px-4 py-6 md:px-6">
        <div className="mx-auto max-w-4xl rounded-[36px] border border-white/80 bg-[rgba(249,247,244,0.86)] p-8 shadow-[0_28px_80px_rgba(71,66,60,0.14)] backdrop-blur-xl">
          <p className="text-sm font-semibold text-slate-500">Voice Session</p>
          <h1 className="mt-2 text-3xl font-extrabold text-slate-900">Runtime Lab을 열 수 없습니다.</h1>
          <p className="mt-3 text-sm text-slate-500">{error || '시험 정보를 찾지 못했습니다.'}</p>
          <Link
            href="/"
            className="mt-6 inline-flex items-center rounded-2xl border border-slate-200 bg-white px-4 py-3 text-sm font-bold text-slate-700"
          >
            대시보드로 돌아가기
          </Link>
        </div>
      </main>
    );
  }

  return (
    <main className="min-h-screen px-4 py-6 md:px-6">
      <div className="mx-auto max-w-6xl rounded-[36px] border border-white/80 bg-[rgba(249,247,244,0.86)] p-5 shadow-[0_28px_80px_rgba(71,66,60,0.14)] backdrop-blur-xl md:p-7">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div>
            <p className="text-sm font-semibold text-slate-500">Voice Session</p>
            <h1 className="mt-1 text-3xl font-extrabold text-slate-900">{exam.title}</h1>
            <p className="mt-2 max-w-3xl text-sm leading-relaxed text-slate-500">
              문항 확정 이후 단계입니다. 여기서 voice profile, TTS 20문항, 응시 세션을 준비한 뒤 시험으로 넘어갑니다.
            </p>
          </div>
          <Link
            href="/"
            className="inline-flex items-center rounded-2xl border border-slate-200 bg-white px-4 py-3 text-sm font-bold text-slate-700"
          >
            대시보드로 돌아가기
          </Link>
        </div>

        <div className="mt-5 grid gap-4 md:grid-cols-3">
          <div className="rounded-[24px] border border-slate-200 bg-white p-5 shadow-sm">
            <p className="text-xs font-bold uppercase tracking-[0.18em] text-slate-400">Step 1</p>
            <p className="mt-2 text-lg font-extrabold text-slate-900">문항 확정</p>
            <p className="mt-1 text-sm text-slate-500">{confirmed ? '완료' : '아직 확정되지 않음'}</p>
          </div>
          <div className="rounded-[24px] border border-slate-200 bg-white p-5 shadow-sm">
            <p className="text-xs font-bold uppercase tracking-[0.18em] text-slate-400">Step 2</p>
            <p className="mt-2 text-lg font-extrabold text-slate-900">Voice Session 준비</p>
            <p className="mt-1 text-sm text-slate-500">학생 음성, TTS, 세션을 구성합니다.</p>
          </div>
          <div className="rounded-[24px] border border-slate-200 bg-white p-5 shadow-sm">
            <p className="text-xs font-bold uppercase tracking-[0.18em] text-slate-400">Step 3</p>
            <p className="mt-2 text-lg font-extrabold text-slate-900">시험 진행</p>
            <p className="mt-1 text-sm text-slate-500">세션 발급 후 학생 응시 화면으로 이동합니다.</p>
          </div>
        </div>

        {!confirmed ? (
          <section className="mt-6 rounded-[28px] border border-amber-200 bg-amber-50 p-6">
            <h2 className="text-xl font-extrabold text-amber-900">문항 확정이 먼저 필요합니다.</h2>
            <p className="mt-2 text-sm leading-relaxed text-amber-800">
              Question Editor에서 문항 검토를 마친 뒤 `문항 세트 확정`을 실행해야 Voice Session 단계로 넘어갈 수 있습니다.
            </p>
          </section>
        ) : (
          <div className="mt-6">
            <RuntimePanel selectedExam={exam} confirmed={confirmed} />
          </div>
        )}
      </div>
    </main>
  );
}
