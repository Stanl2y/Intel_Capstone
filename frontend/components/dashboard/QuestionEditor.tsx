import Link from 'next/link';
import React from 'react';
import { GeneratedQuestion } from '@/types/dashboard';
import { questionTypeLabel, toCommaText, parseCommaText, toLineText, parseLineText } from '@/utils/helpers';

interface QuestionEditorProps {
    questions: GeneratedQuestion[];
    examId: number | null;
    confirmed: boolean;
    updateQuestionField: (questionNumber: number, field: keyof GeneratedQuestion, value: string | string[]) => void;
}

export default function QuestionEditor({ questions, examId, confirmed, updateQuestionField }: QuestionEditorProps) {
    return (
        <section className="flex h-full min-h-0 flex-col rounded-[30px] border border-white/80 bg-white p-6 shadow-sm transition-shadow hover:shadow-md">
            <div className="flex min-h-0 flex-col">
                <div className="flex flex-wrap items-center justify-between gap-3 mb-2">
                    <div>
                        <h2 className="text-lg font-extrabold text-slate-900">Question Editor</h2>
                        <p className="mt-1 text-sm text-slate-500">생성된 문제는 여기서 확인하고 수정합니다.</p>
                    </div>
                    <div className="flex flex-wrap items-center justify-end gap-2">
                        <span className="flex items-center gap-1.5 rounded-full border border-slate-200 bg-white px-4 py-1.5 shadow-sm">
                            <span className="text-xs font-bold text-slate-700">문항 수:</span>
                            <span className="text-sm font-black text-slate-900">{questions.length}/20</span>
                        </span>
                        {examId && confirmed ? (
                            <Link
                                href={`/professor/exams/${examId}/runtime`}
                                className="group inline-flex items-center gap-2 rounded-full border border-sky-200 bg-sky-50 px-3.5 py-2 text-sm font-bold text-sky-700 shadow-sm transition hover:border-sky-300 hover:bg-sky-100"
                            >
                                <span>Voice 세션으로 이동</span>
                                <span className="text-sky-500 transition-transform group-hover:translate-x-0.5">
                                    <svg className="h-4 w-4" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                                        <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M9 5l7 7-7 7" />
                                    </svg>
                                </span>
                            </Link>
                        ) : null}
                    </div>
                </div>

                {questions.length === 0 ? (
                    <div className="mt-6 flex flex-1 flex-col items-center justify-center rounded-[26px] border-2 border-dashed border-slate-200 bg-slate-50/50 p-8 text-center">
                        <div className="mb-4 rounded-full bg-white p-4 shadow-sm border border-slate-100">
                            <svg className="h-8 w-8 text-slate-300" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M9 5H7a2 2 0 00-2 2v12a2 2 0 002 2h10a2 2 0 002-2V7a2 2 0 00-2-2h-2M9 5a2 2 0 002 2h2a2 2 0 002-2M9 5a2 2 0 012-2h2a2 2 0 012 2m-6 9l2 2 4-4" />
                            </svg>
                        </div>
                        <p className="text-base font-bold text-slate-700">문항이 아직 없습니다</p>
                        <p className="mt-2 text-sm text-slate-500 max-w-[250px] leading-relaxed">가운데 패널에서 PDF 세트를 준비한 뒤 문항 생성을 실행하세요.</p>
                    </div>
                ) : (
                    <div className="mt-4 min-h-0 flex-1 space-y-6 overflow-y-auto pr-3 custom-scrollbar">
                        {questions.map((question) => (
                            <article key={question.question_number} className="group rounded-[24px] border border-slate-200 bg-slate-50 p-6 transition-all hover:border-slate-300 hover:shadow-sm">
                                <div className="flex flex-wrap items-center justify-between gap-4 mb-6">
                                    <div className="flex items-center gap-4">
                                        <div className="flex h-12 w-12 items-center justify-center rounded-2xl bg-slate-900 text-base font-black text-white shadow-md">
                                            Q{question.question_number}
                                        </div>
                                        <div>
                                            <p className="text-[11px] font-bold uppercase tracking-widest text-slate-500">
                                                {questionTypeLabel(question.question_type)}
                                            </p>
                                            <p className="mt-0.5 text-sm font-bold text-slate-900">{question.competency_name}</p>
                                        </div>
                                    </div>
                                    <div className="flex flex-wrap items-center gap-2">
                                        <span
                                            className={`inline-flex items-center gap-1.5 rounded-full px-3 py-1.5 text-xs font-bold shadow-sm ${question.validation?.valid
                                                ? 'border border-emerald-200 bg-emerald-50 text-emerald-700'
                                                : question.validation
                                                    ? 'border border-amber-200 bg-amber-50 text-amber-700'
                                                    : 'border border-slate-200 bg-white text-slate-600'
                                                }`}
                                        >
                                            {question.validation?.valid && <span className="h-1.5 w-1.5 rounded-full bg-emerald-500" />}
                                            {question.validation?.valid ? '검증 통과' : question.validation ? '검토 필요' : '미검증'}
                                        </span>
                                        <span className="inline-flex items-center rounded-full border border-slate-200 bg-white px-3 py-1.5 text-xs font-bold text-slate-600 shadow-sm">
                                            max {question.rubric.max_score || 5}점
                                        </span>
                                    </div>
                                </div>

                                <div className="space-y-4">
                                    <div className="rounded-2xl border-2 border-slate-200 bg-white p-4 transition-all focus-within:border-slate-400 focus-within:ring-4 focus-within:ring-slate-100 hover:border-slate-300">
                                        <div className="mb-2.5 flex items-center justify-between gap-3">
                                            <label className="text-[11px] font-bold uppercase tracking-[0.2em] text-slate-400">문항</label>
                                            <span className="text-[10px] font-bold text-slate-400">수정 가능</span>
                                        </div>
                                        <textarea
                                            className="w-full resize-none border-none bg-transparent px-0 py-0 text-sm font-medium leading-relaxed text-slate-900 outline-none custom-scrollbar"
                                            rows={3}
                                            value={question.prompt}
                                            onChange={(e: React.ChangeEvent<HTMLTextAreaElement>) => updateQuestionField(question.question_number, 'prompt', e.target.value)}
                                        />
                                    </div>
                                    <div className="rounded-2xl border-2 border-sky-100 bg-sky-50/50 p-4 transition-all focus-within:border-sky-300 focus-within:bg-sky-50 focus-within:ring-4 focus-within:ring-sky-100 hover:border-sky-200">
                                        <div className="mb-2.5 flex items-center justify-between gap-3">
                                            <label className="text-[11px] font-bold uppercase tracking-[0.2em] text-sky-500">키워드</label>
                                            <span className="text-[10px] font-bold text-sky-400">답변 필수 요소 (쉼표 구분)</span>
                                        </div>
                                        <input
                                            className="w-full border-none bg-transparent px-0 py-0 text-sm font-medium text-slate-900 outline-none placeholder:text-sky-300"
                                            value={toCommaText(question.keywords_required)}
                                            onChange={(e: React.ChangeEvent<HTMLInputElement>) =>
                                                updateQuestionField(question.question_number, 'keywords_required', parseCommaText(e.target.value))
                                            }
                                        />
                                    </div>
                                    <div className="rounded-2xl border-2 border-amber-100 bg-amber-50/50 p-4 transition-all focus-within:border-amber-300 focus-within:bg-amber-50 focus-within:ring-4 focus-within:ring-amber-100 hover:border-amber-200">
                                        <div className="mb-2.5 flex items-center justify-between gap-3">
                                            <label className="text-[11px] font-bold uppercase tracking-[0.2em] text-amber-600">채점 기준</label>
                                            <span className="text-[10px] font-bold text-amber-500">감점 사유 (줄바꿈 구분)</span>
                                        </div>
                                        <textarea
                                            className="w-full resize-none border-none bg-transparent px-0 py-0 text-sm font-medium leading-relaxed text-slate-900 outline-none custom-scrollbar placeholder:text-amber-300"
                                            rows={3}
                                            value={toLineText(question.deduction_criteria)}
                                            onChange={(e: React.ChangeEvent<HTMLTextAreaElement>) =>
                                                updateQuestionField(question.question_number, 'deduction_criteria', parseLineText(e.target.value))
                                            }
                                        />
                                    </div>
                                    <div className="rounded-2xl border-2 border-slate-200 bg-slate-100/50 p-4 transition-all focus-within:border-slate-400 focus-within:bg-slate-50 focus-within:ring-4 focus-within:ring-slate-100 hover:border-slate-300">
                                        <div className="mb-2.5 flex items-center justify-between gap-3">
                                            <label className="text-[11px] font-bold uppercase tracking-[0.2em] text-slate-500">모범 답안</label>
                                            <span className="text-[10px] font-bold text-slate-400">채점 참고</span>
                                        </div>
                                        <textarea
                                            className="w-full resize-none border-none bg-transparent px-0 py-0 text-sm font-medium leading-relaxed text-slate-900 outline-none custom-scrollbar"
                                            rows={4}
                                            value={question.model_answer}
                                            onChange={(e: React.ChangeEvent<HTMLTextAreaElement>) => updateQuestionField(question.question_number, 'model_answer', e.target.value)}
                                        />
                                    </div>
                                    {question.validation?.issues?.length ? (
                                        <div className="rounded-2xl border border-rose-200 bg-rose-50 p-4 text-sm font-medium text-rose-700 shadow-sm mt-2">
                                            <div className="flex items-center gap-2 mb-2">
                                                <svg className="h-5 w-5 text-rose-500" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                                                    <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M12 9v2m0 4h.01m-6.938 4h13.856c1.54 0 2.502-1.667 1.732-3L13.732 4c-.77-1.333-2.694-1.333-3.464 0L3.34 16c-.77 1.333.192 3 1.732 3z" />
                                                </svg>
                                                <span className="font-bold">발견된 문제</span>
                                            </div>
                                            <ul className="list-disc pl-7 space-y-1.5 text-rose-600/90">
                                                {question.validation.issues.map((issue, idx) => (
                                                    <li key={idx}>{issue}</li>
                                                ))}
                                            </ul>
                                        </div>
                                    ) : null}
                                </div>
                            </article>
                        ))}
                    </div>
                )}
            </div>
        </section>
    );
}
