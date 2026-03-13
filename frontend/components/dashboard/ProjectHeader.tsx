import React from 'react';
import { Exam } from '@/types/dashboard';
import { difficultyBadgeClass, difficultyDotClass, difficultyLabel, formatDate } from '@/utils/helpers';

interface ProjectHeaderProps {
    selectedExam: Exam | null;
    confirmed: boolean;
    selectedProjectUpdatedAt: string | null;
    activeOperation: string;
    validationSummary: { valid: number; invalid: number; unvalidated: number };
    generatorUsed: string | null;
    statusMessage: string;
}

export default function ProjectHeader({
    selectedExam,
    confirmed,
    selectedProjectUpdatedAt,
    activeOperation,
    validationSummary,
    generatorUsed,
    statusMessage,
}: ProjectHeaderProps) {
    if (!selectedExam) {
        return (
            <div className="flex flex-col items-center justify-center rounded-[30px] border border-white/80 bg-white/90 p-10 text-center shadow-sm backdrop-blur-md">
                <p className="text-[11px] font-bold uppercase tracking-widest text-slate-400">Selected Project</p>
                <h1 className="mt-2 text-2xl font-extrabold tracking-tight text-slate-900">프로젝트를 선택하세요</h1>
                <p className="mt-2 text-sm text-slate-500">왼쪽에서 프로젝트를 선택하면 상세 설정과 자료 관리 패널이 열립니다.</p>
            </div>
        );
    }

    const workflowStages = [
        { key: 'draft', label: 'Draft' },
        { key: 'materials_ready', label: 'PDF Ready' },
        { key: 'analysis_ready', label: 'Analysis' },
        { key: 'blueprint_ready', label: 'Blueprint' },
        { key: 'questions_generated', label: 'Generated' },
        { key: 'questions_validated', label: 'Validated' },
        { key: 'questions_confirmed', label: 'Confirmed' },
    ];

    const currentStageIndex = workflowStages.findIndex((item) => item.key === selectedExam.status);
    const progressPercent = currentStageIndex >= 0 ? Math.round(((currentStageIndex + 1) / workflowStages.length) * 100) : 0;

    return (
        <div className="flex flex-col gap-4 rounded-[30px] border border-white/80 bg-white/90 p-5 shadow-sm backdrop-blur-md transition-shadow hover:shadow-md">
            <div className="flex flex-wrap items-start justify-between gap-4">
                <div className="max-w-xl">
                    <p className="text-[10px] font-bold uppercase tracking-widest text-slate-400">Selected Project</p>
                    <div className="mt-1 flex items-center gap-3">
                        <h1 className="text-xl font-extrabold tracking-tight text-slate-900 line-clamp-1">
                            {selectedExam.title}
                        </h1>
                        <span className={`shrink-0 inline-flex items-center gap-1.5 rounded-full px-3 py-1.5 text-[11px] font-black shadow-sm ${difficultyBadgeClass(selectedExam.difficulty)}`}>
                            <span className={`h-2 w-2 rounded-full ${difficultyDotClass(selectedExam.difficulty)}`}></span>
                            {difficultyLabel(selectedExam.difficulty)}
                        </span>
                        <span
                            className={`shrink-0 inline-flex items-center gap-1.5 rounded-full px-2.5 py-1 text-[10px] font-bold shadow-sm ${confirmed
                                ? 'border border-emerald-200 bg-emerald-50 text-emerald-700'
                                : 'border border-amber-200 bg-amber-50 text-amber-700'
                                }`}
                        >
                            {confirmed && <span className="h-1.5 w-1.5 rounded-full bg-emerald-500" />}
                            {confirmed ? '확정됨' : '미확정'}
                        </span>
                    </div>
                </div>

                <div className="flex shrink-0 items-center gap-2">
                    {activeOperation !== '대기 중' && (
                        <span className="flex h-2.5 w-2.5">
                            <span className="absolute inline-flex h-2.5 w-2.5 animate-ping rounded-full bg-emerald-400 opacity-75"></span>
                            <span className="relative inline-flex h-2.5 w-2.5 rounded-full bg-emerald-500"></span>
                        </span>
                    )}
                    <span className={`rounded-full px-3 py-1.5 text-[11px] font-bold shadow-sm transition-colors ${activeOperation === '대기 중' ? 'bg-slate-100 text-slate-600 border border-slate-200/60' : 'bg-emerald-100 text-emerald-800 border border-emerald-200'}`}>
                        {activeOperation}
                    </span>
                </div>
            </div>

            {/* Compact Workflow Progress */}
            <div className="flex flex-col gap-3 rounded-[20px] bg-slate-50/70 p-4 border border-slate-100/80">
                <div className="flex flex-wrap items-center justify-between gap-4">
                    <div className="flex items-center gap-2">
                        <p className="text-[11px] font-extrabold text-slate-700">진행률 <span className="text-emerald-600 font-black">{progressPercent}%</span></p>
                    </div>

                    <div className="flex flex-wrap gap-1.5 align-middle">
                        {validationSummary.valid > 0 && <span className="inline-flex py-1 px-2.5 text-[10px] font-bold rounded-lg bg-emerald-50 text-emerald-600 border border-emerald-100/80 shadow-sm">통과 {validationSummary.valid}</span>}
                        {validationSummary.invalid > 0 && <span className="inline-flex py-1 px-2.5 text-[10px] font-bold rounded-lg bg-amber-50 text-amber-600 border border-amber-100/80 shadow-sm">검토 {validationSummary.invalid}</span>}
                        {validationSummary.unvalidated > 0 && <span className="inline-flex py-1 px-2.5 text-[10px] font-bold rounded-lg bg-slate-100 text-slate-500 border border-slate-200/80 shadow-sm">미검증 {validationSummary.unvalidated}</span>}
                    </div>
                </div>

                {/* Stepper */}
                <div className="flex items-center gap-1.5 mt-0.5">
                    {workflowStages.map((stage, index) => {
                        const isPast = index <= currentStageIndex;
                        const isCurrent = index === currentStageIndex;
                        return (
                            <div key={stage.key} className="flex-1 flex flex-col gap-1.5">
                                <div className={`h-1.5 w-full rounded-full transition-all duration-300 ${isCurrent ? 'bg-emerald-500 shadow-[0_0_8px_rgba(16,185,129,0.4)]' : isPast ? 'bg-emerald-300' : 'bg-slate-200'}`}></div>
                                <p className={`text-[9px] font-bold uppercase truncate transition-colors ${isCurrent ? 'text-emerald-700' : isPast ? 'text-emerald-500/80' : 'text-slate-400'}`}>
                                    {stage.label}
                                </p>
                            </div>
                        );
                    })}
                </div>

                {/* System Log Mini */}
                {statusMessage && (
                    <div className="mt-1 flex items-center justify-between gap-3 text-[10px] text-slate-500 border-t border-slate-200/60 pt-2.5">
                        <div className="flex items-center gap-1.5 min-w-0">
                            <svg className="h-3 w-3 text-slate-400 shrink-0" fill="none" viewBox="0 0 24 24" stroke="currentColor"><path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M13 16h-1v-4h-1m1-4h.01M21 12a9 9 0 11-18 0 9 9 0 0118 0z" /></svg>
                            <p className="truncate font-medium">{statusMessage}</p>
                        </div>
                        {(selectedProjectUpdatedAt || generatorUsed) && (
                            <div className="flex items-center gap-2 shrink-0 border-l border-slate-200 pl-2">
                                {generatorUsed && <span className="text-slate-400 font-semibold">{generatorUsed}</span>}
                                {selectedProjectUpdatedAt && <span className="text-slate-400">{formatDate(selectedProjectUpdatedAt)}</span>}
                            </div>
                        )}
                    </div>
                )}
            </div>
        </div>
    );
}
