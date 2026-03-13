'use client';

import React from 'react';
import { useParams } from 'next/navigation';

import ExamSessionShell from '@/components/exam/ExamSessionShell';

export default function StudentSessionPage() {
  const params = useParams<{ sessionId: string }>();
  const sessionId = Number(params.sessionId);

  if (!Number.isFinite(sessionId) || sessionId <= 0) {
    return (
      <main className="flex min-h-screen items-center justify-center px-4">
        <div className="rounded-[28px] border border-slate-200 bg-white px-6 py-5 text-center shadow-sm">
          <p className="text-sm font-semibold text-slate-500">Student Runtime</p>
          <h1 className="mt-2 text-2xl font-extrabold text-slate-900">잘못된 세션 경로입니다.</h1>
        </div>
      </main>
    );
  }

  return <ExamSessionShell sessionId={sessionId} />;
}
