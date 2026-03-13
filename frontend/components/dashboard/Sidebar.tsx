import React, { useMemo, useState } from 'react';
import { ProjectSummary } from '@/types/dashboard';
import { GridIcon, SearchIcon, TrashIcon, difficultyBadgeClass, difficultyDotClass, difficultyLabel, statusLabel } from '@/utils/helpers';

interface SidebarProps {
    projects: ProjectSummary[];
    selectedProjectId: number | null;
    onSelectProject: (id: number) => void;
    onRefresh: () => void;
    loadingProjects: boolean;
    onDeleteProject: (id: number, title: string) => void;
    deletingProjectId: number | null;
    onOpenCreateCard: () => void;
}

export default function Sidebar({
    projects,
    selectedProjectId,
    onSelectProject,
    onRefresh,
    loadingProjects,
    onDeleteProject,
    deletingProjectId,
    onOpenCreateCard,
}: SidebarProps) {
    const [search, setSearch] = useState('');

    const filteredProjects = useMemo(() => {
        const needle = search.trim().toLowerCase();
        if (!needle) return projects;
        return projects.filter(
            (project) =>
                project.title.toLowerCase().includes(needle) ||
                project.description.toLowerCase().includes(needle) ||
                project.status.toLowerCase().includes(needle)
        );
    }, [projects, search]);

    const projectCount = projects.length;
    const confirmedCount = projects.filter((project) => project.confirmed).length;
    const totalMaterials = projects.reduce((sum, project) => sum + project.material_count, 0);

    return (
        <aside className="flex h-full min-h-0 flex-col rounded-[30px] bg-[#f2efea] p-5 shadow-sm">
            <div className="flex items-center gap-3">
                <div className="flex h-11 w-11 items-center justify-center rounded-2xl bg-slate-900 text-white shadow-md">
                    <GridIcon />
                </div>
                <div>
                    <p className="text-sm font-bold text-slate-900">Oral Studio</p>
                    <p className="text-xs text-slate-500">Exam dashboard</p>
                </div>
            </div>

            <div className="mt-6 grid gap-3">
                <div className="rounded-[24px] bg-white p-4 shadow-sm transition-all hover:shadow-md">
                    <p className="text-[11px] font-semibold uppercase tracking-[0.18em] text-slate-400">Projects</p>
                    <p className="mt-2 text-3xl font-extrabold text-slate-900">{String(projectCount).padStart(2, '0')}</p>
                    <p className="mt-1 text-xs text-slate-500">전체 프로젝트 수</p>
                </div>
                <div className="grid grid-cols-2 gap-3">
                    <div className="rounded-[22px] bg-white p-4 shadow-sm transition-all hover:shadow-md">
                        <p className="text-[11px] font-semibold uppercase tracking-[0.18em] text-slate-400">Confirmed</p>
                        <p className="mt-2 text-2xl font-extrabold text-slate-900">{String(confirmedCount).padStart(2, '0')}</p>
                        <p className="mt-1 text-xs text-slate-500">확정 완료</p>
                    </div>
                    <div className="rounded-[22px] bg-white p-4 shadow-sm transition-all hover:shadow-md">
                        <p className="text-[11px] font-semibold uppercase tracking-[0.18em] text-slate-400">PDF</p>
                        <p className="mt-2 text-2xl font-extrabold text-slate-900">{String(totalMaterials).padStart(2, '0')}</p>
                        <p className="mt-1 text-xs text-slate-500">연결 자료</p>
                    </div>
                </div>
            </div>

            <button
                onClick={onOpenCreateCard}
                className="mt-6 w-full flex items-center justify-center gap-2 rounded-2xl bg-slate-900 px-4 py-3 text-sm font-bold text-white shadow-lg transition-transform hover:scale-[1.02] hover:bg-slate-800 active:scale-[0.98]"
            >
                <span>+</span> 새 프로젝트 만들기
            </button>

            <div className="mt-4 flex h-11 items-center gap-3 rounded-2xl bg-white px-4 shadow-sm focus-within:ring-2 focus-within:ring-slate-400">
                <span className="text-slate-400">
                    <SearchIcon />
                </span>
                <input
                    value={search}
                    onChange={(e) => setSearch(e.target.value)}
                    placeholder="프로젝트 검색..."
                    className="w-full border-none bg-transparent text-sm outline-none placeholder:text-slate-400"
                />
            </div>

            <div className="mt-6 flex items-center justify-between">
                <div>
                    <p className="text-sm font-bold text-slate-900">Projects</p>
                    <p className="text-xs text-slate-500">목록에서 빠르게 전환하세요.</p>
                </div>
                <button
                    onClick={onRefresh}
                    disabled={loadingProjects}
                    className="rounded-full border border-slate-200 bg-white px-3 py-1.5 text-xs font-semibold text-slate-600 shadow-sm transition-colors hover:bg-slate-50 disabled:opacity-50"
                >
                    {loadingProjects ? '갱신 중...' : '새로고침'}
                </button>
            </div>

            <div className="mt-4 min-h-0 flex-1 space-y-3 overflow-y-auto pr-1 custom-scrollbar">
                {filteredProjects.length === 0 && (
                    <div className="flex h-24 items-center justify-center rounded-2xl bg-white text-sm text-slate-500 shadow-sm">
                        검색 결과가 없습니다.
                    </div>
                )}
                {filteredProjects.map((project) => {
                    const active = project.id === selectedProjectId;
                    return (
                        <div
                            key={project.id}
                            className={`group flex items-start gap-3 rounded-[24px] border p-4 transition-all duration-200 ${active
                                    ? 'border-l-[6px] border-l-slate-900 border-slate-200 bg-white text-slate-900 shadow-md'
                                    : 'border-transparent bg-white/60 hover:border-slate-200 hover:bg-white hover:shadow-sm'
                                }`}
                        >
                            <button
                                type="button"
                                onClick={() => onSelectProject(project.id)}
                                className="min-w-0 flex-1 text-left outline-none"
                            >
                                <div className="flex items-start justify-between gap-3">
                                    <div className="min-w-0">
                                        <p className={`truncate text-sm font-bold ${active ? 'text-slate-900' : 'text-slate-700 group-hover:text-slate-900'}`}>{project.title}</p>
                                        <p className="mt-1 line-clamp-2 text-xs text-slate-500">
                                            {project.description || '설명 없음'}
                                        </p>
                                    </div>
                                    <span
                                        className={`shrink-0 inline-flex items-center gap-1.5 rounded-full px-2.5 py-1 text-[11px] font-black transition-colors ${difficultyBadgeClass(project.difficulty)} ${active ? 'shadow-sm' : ''}`}
                                    >
                                        <span className={`h-1.5 w-1.5 rounded-full ${difficultyDotClass(project.difficulty)}`}></span>
                                        {difficultyLabel(project.difficulty)}
                                    </span>
                                </div>
                                <div className="mt-3 flex flex-wrap items-center gap-2 text-[11px] font-medium text-slate-500">
                                    <span className="rounded-md bg-slate-100 px-1.5 py-0.5">PDF {project.material_count}</span>
                                    <span>{statusLabel(project.status)}</span>
                                    <span className={`flex items-center gap-1 ${project.confirmed ? 'text-emerald-600' : ''}`}>
                                        {project.confirmed ? (
                                            <>
                                                <span className="h-1.5 w-1.5 rounded-full bg-emerald-500" /> 확정
                                            </>
                                        ) : (
                                            '미확정'
                                        )}
                                    </span>
                                </div>
                            </button>
                            <button
                                type="button"
                                onClick={(e) => {
                                    e.stopPropagation();
                                    onDeleteProject(project.id, project.title);
                                }}
                                disabled={deletingProjectId === project.id}
                                className={`flex h-9 w-9 shrink-0 items-center justify-center rounded-full transition-all ${active
                                        ? 'bg-slate-50 text-rose-500 hover:bg-rose-100'
                                        : 'bg-transparent text-slate-400 opacity-0 hover:bg-rose-50 hover:text-rose-500 group-hover:opacity-100'
                                    } disabled:opacity-50`}
                                title={`${project.title} 삭제`}
                            >
                                <TrashIcon />
                            </button>
                        </div>
                    );
                })}
            </div>
        </aside>
    );
}
