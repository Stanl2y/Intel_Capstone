import React from 'react';
import { ProjectFormState } from '@/types/dashboard';
import { difficultyDotClass, difficultyFieldClass, difficultyLabel, difficultyPanelClass, formatDate, TrashIcon } from '@/utils/helpers';

interface ProjectControlProps {
    projectForm: ProjectFormState;
    setProjectForm: React.Dispatch<React.SetStateAction<ProjectFormState>>;
    onSaveProject: () => void;
    savingProject: boolean;
    confirmedAt: string | null;
    questionsCount: number;
    materialsCount: number;
    onGenerateQuestions: () => void;
    generatingQuestions: boolean;
    onRefreshQuestions: () => void;
    refreshingQuestions: boolean;
    onSaveQuestions: () => void;
    savingQuestions: boolean;
    onConfirmQuestions: () => void;
    confirmingQuestions: boolean;
    validationInvalidCount: number;
    onDeleteProject: () => void;
    deletingProject: boolean;
}

export default function ProjectControl({
    projectForm,
    setProjectForm,
    onSaveProject,
    savingProject,
    confirmedAt,
    questionsCount,
    materialsCount,
    onGenerateQuestions,
    generatingQuestions,
    onRefreshQuestions,
    refreshingQuestions,
    onSaveQuestions,
    savingQuestions,
    onConfirmQuestions,
    confirmingQuestions,
    validationInvalidCount,
    onDeleteProject,
    deletingProject,
}: ProjectControlProps) {
    return (
        <section className="rounded-[30px] border border-white/80 bg-white p-6 shadow-sm transition-shadow hover:shadow-md">
            <div className="flex flex-wrap items-center justify-between gap-3">
                <div>
                    <h2 className="text-lg font-extrabold text-slate-900">Project Control</h2>
                    <p className="mt-1 text-sm text-slate-500">기본 정보 수정과 문항 액션을 관리합니다.</p>
                </div>
            </div>

            <div className="mt-6 grid gap-5 md:grid-cols-2">
                <div className="space-y-2 md:col-span-2">
                    <label className="text-sm font-bold text-slate-700">프로젝트 이름</label>
                    <input
                        className="w-full rounded-2xl border-2 border-slate-100 bg-slate-50/50 px-4 py-3 text-sm font-medium outline-none transition-all placeholder:text-slate-400 focus:border-slate-300 focus:bg-white focus:ring-4 focus:ring-slate-100"
                        value={projectForm.title}
                        onChange={(e) => setProjectForm((current) => ({ ...current, title: e.target.value }))}
                    />
                </div>
                <div className="space-y-2 md:col-span-2">
                    <label className="text-sm font-bold text-slate-700">설명</label>
                    <textarea
                        className="w-full rounded-2xl border-2 border-slate-100 bg-slate-50/50 px-4 py-3 text-sm font-medium outline-none transition-all placeholder:text-slate-400 focus:border-slate-300 focus:bg-white focus:ring-4 focus:ring-slate-100 custom-scrollbar"
                        rows={3}
                        value={projectForm.description}
                        onChange={(e) => setProjectForm((current) => ({ ...current, description: e.target.value }))}
                    />
                </div>
                <div className="space-y-2">
                    <label className="text-sm font-bold text-slate-700">난이도</label>
                    <div className={`rounded-[24px] p-3 ${difficultyPanelClass(projectForm.difficulty)}`}>
                        <div className="mb-3 flex items-center justify-between gap-3">
                            <span className="text-xs font-black uppercase tracking-[0.22em] opacity-70">Difficulty</span>
                            <span className="inline-flex items-center gap-1.5 rounded-full bg-white/80 px-3 py-1 text-[11px] font-black shadow-sm">
                                <span className={`h-2 w-2 rounded-full ${difficultyDotClass(projectForm.difficulty)}`}></span>
                                {difficultyLabel(projectForm.difficulty)}
                            </span>
                        </div>
                        <div className="relative">
                        <select
                            className={`w-full appearance-none rounded-2xl border-2 px-4 py-3 pr-10 text-sm font-medium outline-none transition-all focus:ring-4 ${difficultyFieldClass(projectForm.difficulty)}`}
                            value={projectForm.difficulty}
                            onChange={(e) => setProjectForm((current) => ({ ...current, difficulty: e.target.value }))}
                        >
                            <option value="easy">Easy (쉬움)</option>
                            <option value="medium">Medium (보통)</option>
                            <option value="hard">Hard (어려움)</option>
                        </select>
                        <div className="pointer-events-none absolute right-4 top-1/2 -translate-y-1/2 text-slate-400">
                            <svg width="16" height="16" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" viewBox="0 0 24 24"><path d="M6 9l6 6 6-6" /></svg>
                        </div>
                        </div>
                    </div>
                </div>
                <div className="space-y-2">
                    <label className="text-sm font-bold text-slate-700">문항 수</label>
                    <div className="flex w-full items-center rounded-2xl border-2 border-slate-100 bg-slate-50 px-4 py-3 text-sm font-medium text-slate-500">
                        20문항 고정
                    </div>
                </div>
            </div>

            <div className="mt-6 flex flex-wrap items-center gap-4">
                <button
                    onClick={onSaveProject}
                    disabled={savingProject}
                    className="rounded-2xl bg-slate-900 px-6 py-3.5 text-sm font-bold text-white shadow-lg shadow-slate-900/20 transition-all hover:scale-[1.02] hover:bg-slate-800 disabled:opacity-50 disabled:hover:scale-100"
                >
                    {savingProject ? '저장 중...' : '프로젝트 수정 저장'}
                </button>
                <div className="flex items-center gap-2 rounded-2xl border border-slate-200 bg-white px-5 py-3.5 text-sm shadow-sm">
                    <span className="font-semibold text-slate-500">최근 확정:</span>
                    <span className="font-bold text-slate-900">{formatDate(confirmedAt)}</span>
                </div>
            </div>

            <div className="mt-8 rounded-[24px] border border-slate-200 bg-slate-50 p-5">
                <div className="flex flex-wrap items-center justify-between gap-3 mb-5">
                    <div>
                        <h3 className="text-base font-extrabold text-slate-900">문항 액션</h3>
                        <p className="mt-1 text-xs font-medium text-slate-500">생성, 조회, 저장은 보조 액션이고 확정이 마지막 단계입니다.</p>
                    </div>
                    <div className="flex items-center gap-2 rounded-full border border-slate-200 bg-white px-4 py-1.5 shadow-sm">
                        <span className="text-xs font-bold text-slate-700">현재 문항:</span>
                        <span className="text-sm font-black text-slate-900">{questionsCount}/20</span>
                    </div>
                </div>

                <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
                    <button
                        onClick={onGenerateQuestions}
                        disabled={materialsCount === 0 || generatingQuestions}
                        className="flex items-center justify-center rounded-2xl border-2 border-slate-200 bg-white px-4 py-3.5 text-sm font-bold text-slate-700 shadow-sm transition-all hover:border-slate-300 hover:bg-slate-50 active:scale-[0.98] disabled:opacity-50 disabled:hover:border-slate-200 disabled:hover:bg-white"
                    >
                        {generatingQuestions ? '문항 생성 중...' : '문항 20개 생성'}
                    </button>
                    <button
                        onClick={onRefreshQuestions}
                        disabled={refreshingQuestions}
                        className="flex items-center justify-center rounded-2xl border-2 border-slate-200 bg-white px-4 py-3.5 text-sm font-bold text-slate-700 shadow-sm transition-all hover:border-slate-300 hover:bg-slate-50 active:scale-[0.98] disabled:opacity-50 disabled:hover:border-slate-200 disabled:hover:bg-white"
                    >
                        {refreshingQuestions ? '조회 중...' : '저장 문항 조회'}
                    </button>
                    <button
                        onClick={onSaveQuestions}
                        disabled={questionsCount !== 20 || savingQuestions}
                        className="flex items-center justify-center rounded-2xl border-2 border-slate-200 bg-white px-4 py-3.5 text-sm font-bold text-slate-700 shadow-sm transition-all hover:border-slate-300 hover:bg-slate-50 active:scale-[0.98] disabled:opacity-50 disabled:hover:border-slate-200 disabled:hover:bg-white"
                    >
                        {savingQuestions ? '저장 중...' : '문항 수정 저장'}
                    </button>
                    <button
                        onClick={onConfirmQuestions}
                        disabled={questionsCount !== 20 || confirmingQuestions || validationInvalidCount > 0}
                        className="flex items-center justify-center rounded-2xl bg-emerald-400 px-4 py-3.5 text-sm font-black text-slate-900 shadow-lg shadow-emerald-400/30 transition-all hover:scale-[1.02] hover:bg-emerald-300 active:scale-[0.98] disabled:opacity-50 disabled:hover:scale-100"
                    >
                        {confirmingQuestions ? '확정 중...' : '문항 세트 확정'}
                    </button>
                </div>
            </div>

            <div className="mt-6">
                <button
                    onClick={onDeleteProject}
                    disabled={deletingProject}
                    className="inline-flex items-center gap-2 rounded-xl px-4 py-2 text-sm font-bold text-rose-500 transition-colors hover:bg-rose-50 hover:text-rose-600 disabled:opacity-50"
                >
                    <TrashIcon />
                    <span>{deletingProject ? '프로젝트 삭제 중...' : '프로젝트 영구 제거'}</span>
                </button>
            </div>
        </section>
    );
}
