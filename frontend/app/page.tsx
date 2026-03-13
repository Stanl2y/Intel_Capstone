'use client';

import React, { FormEvent, useEffect, useMemo, useState } from 'react';
import { apiRequest } from '@/lib/api';

import {
  ProjectSummary,
  Exam,
  MaterialSummary,
  GeneratedQuestion,
  QuestionResponse,
  CreateProjectState,
  ProjectFormState,
} from '@/types/dashboard';

import {
  formatDate,
  parseCommaText,
  parseLineText,
  toCommaText,
  toLineText,
  statusLabel,
  difficultyFieldClass,
  difficultyDotClass,
  difficultyLabel,
  difficultyPanelClass,
  SearchIcon,
  GridIcon,
  TrashIcon,
  questionTypeLabel,
} from '@/utils/helpers';

import Sidebar from '@/components/dashboard/Sidebar';
import ProjectHeader from '@/components/dashboard/ProjectHeader';
import ProjectControl from '@/components/dashboard/ProjectControl';
import MaterialSet from '@/components/dashboard/MaterialSet';
import QuestionEditor from '@/components/dashboard/QuestionEditor';

export default function HomePage() {
  const [projects, setProjects] = useState<ProjectSummary[]>([]);
  const [selectedProjectId, setSelectedProjectId] = useState<number | null>(null);
  const [selectedExam, setSelectedExam] = useState<Exam | null>(null);
  const [materials, setMaterials] = useState<MaterialSummary[]>([]);
  const [questions, setQuestions] = useState<GeneratedQuestion[]>([]);
  const [generatorUsed, setGeneratorUsed] = useState<string | null>(null);
  const [confirmed, setConfirmed] = useState(false);
  const [confirmedAt, setConfirmedAt] = useState<string | null>(null);
  const [status, setStatus] = useState('프로젝트를 선택하거나 생성하세요.');
  const [search, setSearch] = useState('');
  const [showCreateCard, setShowCreateCard] = useState(false);

  const [createForm, setCreateForm] = useState<CreateProjectState>({
    title: '중간·기말 대체 구술 평가',
    description: '',
    difficulty: 'medium',
  });
  const [projectForm, setProjectForm] = useState<ProjectFormState>({
    title: '',
    description: '',
    difficulty: 'medium',
  });
  const [pdfFiles, setPdfFiles] = useState<File[]>([]);

  const [loadingProjects, setLoadingProjects] = useState(false);
  const [loadingProjectDetail, setLoadingProjectDetail] = useState(false);
  const [creatingProject, setCreatingProject] = useState(false);
  const [savingProject, setSavingProject] = useState(false);
  const [deletingProjectId, setDeletingProjectId] = useState<number | null>(null);
  const [uploadingMaterials, setUploadingMaterials] = useState(false);
  const [deletingMaterialId, setDeletingMaterialId] = useState<number | null>(null);
  const [generatingQuestions, setGeneratingQuestions] = useState(false);
  const [refreshingQuestions, setRefreshingQuestions] = useState(false);
  const [savingQuestions, setSavingQuestions] = useState(false);
  const [confirmingQuestions, setConfirmingQuestions] = useState(false);

  const filteredProjects = useMemo(() => {
    const needle = search.trim().toLowerCase();
    if (!needle) return projects;
    return projects.filter(
      (project: ProjectSummary) =>
        project.title.toLowerCase().includes(needle) ||
        project.description.toLowerCase().includes(needle) ||
        project.status.toLowerCase().includes(needle)
    );
  }, [projects, search]);

  const selectedProject = useMemo(
    () => projects.find((project: ProjectSummary) => project.id === selectedProjectId) ?? null,
    [projects, selectedProjectId]
  );
  const previewQuestions = useMemo(() => questions.slice(0, 5), [questions]);
  const projectCount = projects.length;
  const confirmedCount = projects.filter((project: ProjectSummary) => project.confirmed).length;
  const totalMaterials = projects.reduce((sum: number, project: ProjectSummary) => sum + project.material_count, 0);
  const validationSummary = useMemo(() => {
    const valid = questions.filter((question: GeneratedQuestion) => question.validation?.valid).length;
    const invalid = questions.filter((question: GeneratedQuestion) => question.validation && !question.validation.valid).length;
    const unvalidated = questions.filter((question: GeneratedQuestion) => !question.validation).length;
    return {
      valid,
      invalid,
      unvalidated,
    };
  }, [questions]);

  const loadProjects = async (preferredId?: number | null) => {
    setLoadingProjects(true);
    try {
      const items = await apiRequest<ProjectSummary[]>('/api/professor/exams');
      setProjects(items);
      if (items.length === 0) {
        setSelectedProjectId(null);
        setSelectedExam(null);
        setMaterials([]);
        setQuestions([]);
        return;
      }
      const nextId = preferredId === null ? items[0]?.id ?? null : preferredId ?? selectedProjectId ?? items[0].id;
      const exists = items.some((item) => item.id === nextId);
      setSelectedProjectId(exists ? nextId : items[0].id);
    } catch (err) {
      setStatus(`프로젝트 목록 조회 실패: ${(err as Error).message}`);
    } finally {
      setLoadingProjects(false);
    }
  };

  const loadProjectDetail = async (examId: number) => {
    setLoadingProjectDetail(true);
    try {
      const [exam, materialList, questionResponse] = await Promise.all([
        apiRequest<Exam>(`/api/professor/exams/${examId}`),
        apiRequest<MaterialSummary[]>(`/api/professor/exams/${examId}/materials`),
        apiRequest<QuestionResponse>(`/api/professor/exams/${examId}/questions`),
      ]);
      setSelectedExam(exam);
      setProjectForm({
        title: exam.title,
        description: exam.description,
        difficulty: exam.difficulty,
      });
      setMaterials(materialList);
      setQuestions(questionResponse.questions);
      setGeneratorUsed(questionResponse.generator_used);
      setConfirmed(questionResponse.confirmed);
      setConfirmedAt(questionResponse.confirmed_at);
    } catch (err) {
      setStatus(`프로젝트 상세 조회 실패: ${(err as Error).message}`);
    } finally {
      setLoadingProjectDetail(false);
    }
  };

  useEffect(() => {
    void loadProjects();
  }, []);

  useEffect(() => {
    if (selectedProjectId == null) return;
    void loadProjectDetail(selectedProjectId);
  }, [selectedProjectId]);

  const createProject = async (e: FormEvent) => {
    e.preventDefault();
    setCreatingProject(true);
    try {
      const created = await apiRequest<Exam>('/api/professor/exams', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          title: createForm.title,
          description: createForm.description,
          difficulty: createForm.difficulty,
          question_count: 20,
          rubric: {
            content: 3,
            accuracy: 2,
            reasoning: 3,
            delivery: 2,
            deduction_policy: ['수업자료 근거 누락 시 감점'],
          },
        }),
      });
      setShowCreateCard(false);
      setStatus(`프로젝트 생성 완료 (ID: ${created.id})`);
      await loadProjects(created.id);
    } catch (err) {
      setStatus(`프로젝트 생성 실패: ${(err as Error).message}`);
    } finally {
      setCreatingProject(false);
    }
  };

  const saveProject = async () => {
    if (!selectedExam) return;
    setSavingProject(true);
    try {
      const updated = await apiRequest<Exam>(`/api/professor/exams/${selectedExam.id}`, {
        method: 'PATCH',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(projectForm),
      });
      setSelectedExam(updated);
      setStatus('프로젝트 기본 정보를 저장했습니다.');
      await loadProjects(updated.id);
    } catch (err) {
      setStatus(`프로젝트 저장 실패: ${(err as Error).message}`);
    } finally {
      setSavingProject(false);
    }
  };

  const deleteProjectById = async (projectId: number, title: string) => {
    const accepted = window.confirm(`"${title}" 프로젝트를 삭제할까요? 등록된 PDF와 문항이 모두 제거됩니다.`);
    if (!accepted) return;

    setDeletingProjectId(projectId);
    try {
      await apiRequest(`/api/professor/exams/${projectId}`, { method: 'DELETE' });
      setStatus('프로젝트를 삭제했습니다.');
      if (selectedProjectId === projectId) {
        setSelectedExam(null);
        setMaterials([]);
        setQuestions([]);
        setGeneratorUsed(null);
        setConfirmed(false);
        setConfirmedAt(null);
        setSelectedProjectId(null);
        await loadProjects(null);
      } else {
        await loadProjects(selectedProjectId);
      }
    } catch (err) {
      setStatus(`프로젝트 삭제 실패: ${(err as Error).message}`);
    } finally {
      setDeletingProjectId(null);
    }
  };

  const deleteProject = async () => {
    if (!selectedExam) return;
    await deleteProjectById(selectedExam.id, selectedExam.title);
  };

  const replaceMaterials = async () => {
    if (!selectedExam || pdfFiles.length === 0) return;
    setUploadingMaterials(true);
    try {
      const form = new FormData();
      pdfFiles.forEach((file: File) => form.append('files', file));
      form.append('replace_existing', 'true');
      await apiRequest(`/api/professor/exams/${selectedExam.id}/materials/pdfs`, {
        method: 'POST',
        body: form,
      });
      setPdfFiles([]);
      setQuestions([]);
      setGeneratorUsed(null);
      setConfirmed(false);
      setConfirmedAt(null);
      setStatus('PDF 세트를 교체했습니다. 기존 문항과 확정 상태는 새 자료 기준으로 초기화되었습니다.');
      await Promise.all([loadProjects(selectedExam.id), loadProjectDetail(selectedExam.id)]);
    } catch (err) {
      setStatus(`PDF 세트 교체 실패: ${(err as Error).message}`);
    } finally {
      setUploadingMaterials(false);
    }
  };

  const deleteMaterial = async (materialId: number) => {
    if (!selectedExam) return;
    setDeletingMaterialId(materialId);
    try {
      const nextMaterials = await apiRequest<MaterialSummary[]>(
        `/api/professor/exams/${selectedExam.id}/materials/${materialId}`,
        { method: 'DELETE' }
      );
      setMaterials(nextMaterials);
      setQuestions([]);
      setGeneratorUsed(null);
      setConfirmed(false);
      setConfirmedAt(null);
      setStatus('PDF를 삭제했습니다. 관련 분석과 문항을 다시 생성해야 합니다.');
      await loadProjects(selectedExam.id);
    } catch (err) {
      setStatus(`PDF 삭제 실패: ${(err as Error).message}`);
    } finally {
      setDeletingMaterialId(null);
    }
  };

  const generateQuestions = async () => {
    if (!selectedExam) return;
    setGeneratingQuestions(true);
    try {
      const generated = await apiRequest<QuestionResponse>(`/api/professor/exams/${selectedExam.id}/generate-questions`, {
        method: 'POST',
      });
      setQuestions(generated.questions);
      setGeneratorUsed(generated.generator_used);
      setConfirmed(generated.confirmed);
      setConfirmedAt(generated.confirmed_at);
      setStatus(`문항 생성 완료: ${generated.question_count}개 (${generated.generator_used})`);
      await loadProjects(selectedExam.id);
    } catch (err) {
      setStatus(`문항 생성 실패: ${(err as Error).message}`);
    } finally {
      setGeneratingQuestions(false);
    }
  };

  const refreshQuestions = async () => {
    if (!selectedExam) return;
    setRefreshingQuestions(true);
    try {
      const latest = await apiRequest<QuestionResponse>(`/api/professor/exams/${selectedExam.id}/questions`);
      setQuestions(latest.questions);
      setGeneratorUsed(latest.generator_used);
      setConfirmed(latest.confirmed);
      setConfirmedAt(latest.confirmed_at);
      setStatus(`저장된 문항 ${latest.question_count}개를 불러왔습니다.`);
    } catch (err) {
      setStatus(`문항 조회 실패: ${(err as Error).message}`);
    } finally {
      setRefreshingQuestions(false);
    }
  };

  const updateQuestionField = (questionNumber: number, field: keyof GeneratedQuestion, value: string | string[]) => {
    setQuestions((current: GeneratedQuestion[]) =>
      current.map((question: GeneratedQuestion) => (question.question_number === questionNumber ? { ...question, [field]: value } : question))
    );
  };

  const saveQuestions = async () => {
    if (!selectedExam || questions.length !== 20) return;
    setSavingQuestions(true);
    try {
      const saved = await apiRequest<QuestionResponse>(`/api/professor/exams/${selectedExam.id}/questions`, {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ questions }),
      });
      setQuestions(saved.questions);
      setGeneratorUsed(saved.generator_used);
      setConfirmed(saved.confirmed);
      setConfirmedAt(saved.confirmed_at);
      setStatus('문항 수정본을 저장했습니다.');
      await loadProjects(selectedExam.id);
    } catch (err) {
      setStatus(`문항 저장 실패: ${(err as Error).message}`);
    } finally {
      setSavingQuestions(false);
    }
  };

  const confirmQuestions = async () => {
    if (!selectedExam || questions.length !== 20) return;
    setConfirmingQuestions(true);
    try {
      const response = await apiRequest<QuestionResponse>(`/api/professor/exams/${selectedExam.id}/questions/confirm`, {
        method: 'POST',
      });
      setQuestions(response.questions);
      setGeneratorUsed(response.generator_used);
      setConfirmed(response.confirmed);
      setConfirmedAt(response.confirmed_at);
      setStatus('문항 세트를 확정했습니다. 이후 PDF 세트를 교체하면 자동으로 해제됩니다.');
      await loadProjects(selectedExam.id);
    } catch (err) {
      setStatus(`문항 확정 실패: ${(err as Error).message}`);
    } finally {
      setConfirmingQuestions(false);
    }
  };


  const activeOperation =
    loadingProjectDetail
      ? '프로젝트 불러오는 중'
      : uploadingMaterials
        ? 'PDF 세트 교체 중'
        : generatingQuestions
          ? '문항 생성 중'
          : refreshingQuestions
            ? '저장 문항 조회 중'
            : savingQuestions
              ? '문항 수정 저장 중'
              : confirmingQuestions
                ? '문항 세트 확정 중'
                : savingProject
                  ? '프로젝트 저장 중'
                  : deletingMaterialId !== null
                    ? 'PDF 삭제 중'
                    : deletingProjectId !== null
                      ? '프로젝트 삭제 중'
                      : '대기 중';

  return (
    <main className="min-h-screen px-4 py-4 md:px-6 md:py-6">
      <div className="mx-auto h-[calc(100vh-2rem)] max-w-[1640px] rounded-[40px] border border-white/80 bg-[rgba(249,247,244,0.84)] p-4 shadow-[0_28px_80px_rgba(71,66,60,0.14)] backdrop-blur-xl md:p-5">
        <div className="grid h-full gap-5 xl:grid-cols-[300px_minmax(560px,680px)_minmax(620px,1fr)]">
          <Sidebar
            projects={projects}
            selectedProjectId={selectedProjectId}
            onSelectProject={setSelectedProjectId}
            onRefresh={() => void loadProjects(selectedProjectId)}
            loadingProjects={loadingProjects}
            onDeleteProject={(id, title) => void deleteProjectById(id, title)}
            deletingProjectId={deletingProjectId}
            onOpenCreateCard={() => setShowCreateCard(true)}
          />

          <section className="flex h-full min-h-0 flex-col gap-5 overflow-hidden">
            {selectedExam ? (
              <ProjectHeader
                selectedExam={selectedExam}
                confirmed={confirmed}
                selectedProjectUpdatedAt={selectedProject?.updated_at || null}
                activeOperation={activeOperation}
                validationSummary={validationSummary}
                generatorUsed={generatorUsed}
                statusMessage={status}
              />
            ) : (
              <ProjectHeader
                selectedExam={null}
                confirmed={false}
                selectedProjectUpdatedAt={null}
                activeOperation="대기 중"
                validationSummary={{ valid: 0, invalid: 0, unvalidated: 0 }}
                generatorUsed={null}
                statusMessage=""
              />
            )}

            <div className="flex-1 min-h-0 overflow-y-auto pr-1 custom-scrollbar">
              {selectedExam && (
                <div className="flex flex-col gap-5 pb-5">
                  <ProjectControl
                    projectForm={projectForm}
                    setProjectForm={setProjectForm}
                    onSaveProject={saveProject}
                    savingProject={savingProject}
                    confirmedAt={confirmedAt}
                    questionsCount={questions.length}
                    materialsCount={materials.length}
                    onGenerateQuestions={generateQuestions}
                    generatingQuestions={generatingQuestions}
                    onRefreshQuestions={refreshQuestions}
                    refreshingQuestions={refreshingQuestions}
                    onSaveQuestions={saveQuestions}
                    savingQuestions={savingQuestions}
                    onConfirmQuestions={confirmQuestions}
                    confirmingQuestions={confirmingQuestions}
                    validationInvalidCount={validationSummary.invalid}
                    onDeleteProject={() => void deleteProject()}
                    deletingProject={deletingProjectId === selectedExam?.id}
                  />

                  <MaterialSet
                    materials={materials}
                    pdfFiles={pdfFiles}
                    setPdfFiles={setPdfFiles}
                    replaceMaterials={replaceMaterials}
                    uploadingMaterials={uploadingMaterials}
                    deleteMaterial={deleteMaterial}
                    deletingMaterialId={deletingMaterialId}
                  />

                </div>
              )}
            </div>
          </section>

          <QuestionEditor
            questions={questions}
            examId={selectedExam?.id ?? null}
            confirmed={confirmed}
            updateQuestionField={updateQuestionField}
          />
        </div>
      </div>

      {showCreateCard && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/35 px-4 backdrop-blur-sm">
          <form onSubmit={createProject} className="w-full max-w-[460px] rounded-[32px] bg-white p-6 shadow-[0_30px_90px_rgba(15,23,42,0.24)]">
            <div className="flex items-start justify-between gap-4">
              <div>
                <p className="text-sm font-semibold text-slate-500">Create Project</p>
                <h2 className="mt-1 text-2xl font-extrabold text-slate-900">새 시험 프로젝트 만들기</h2>
              </div>
              <button
                type="button"
                onClick={() => setShowCreateCard(false)}
                className="rounded-full bg-slate-100 px-3 py-1 text-xs font-semibold text-slate-500"
              >
                닫기
              </button>
            </div>

            <div className="mt-5 space-y-4">
              <div>
                <label className="mb-2 block text-sm font-medium text-slate-700">프로젝트 이름</label>
                <input
                  className="w-full rounded-2xl border border-slate-200 bg-slate-50 px-4 py-3 text-sm outline-none transition focus:border-slate-400"
                  placeholder="예: 운영체제 구술 평가"
                  value={createForm.title}
                  onChange={(e: React.ChangeEvent<HTMLInputElement>) => setCreateForm((current: CreateProjectState) => ({ ...current, title: e.target.value }))}
                />
              </div>
              <div>
                <label className="mb-2 block text-sm font-medium text-slate-700">설명</label>
                <textarea
                  className="w-full rounded-2xl border border-slate-200 bg-slate-50 px-4 py-3 text-sm outline-none transition focus:border-slate-400"
                  placeholder="프로젝트 설명"
                  rows={4}
                  value={createForm.description}
                  onChange={(e: React.ChangeEvent<HTMLTextAreaElement>) => setCreateForm((current: CreateProjectState) => ({ ...current, description: e.target.value }))}
                />
              </div>
              <div>
                <label className="mb-2 block text-sm font-medium text-slate-700">난이도</label>
                <div className={`rounded-[24px] p-3 ${difficultyPanelClass(createForm.difficulty)}`}>
                  <div className="mb-3 flex items-center justify-between gap-3">
                    <span className="text-xs font-black uppercase tracking-[0.22em] opacity-70">Difficulty</span>
                    <span className="inline-flex items-center gap-1.5 rounded-full bg-white/80 px-3 py-1 text-[11px] font-black shadow-sm">
                      <span className={`h-2 w-2 rounded-full ${difficultyDotClass(createForm.difficulty)}`}></span>
                      {difficultyLabel(createForm.difficulty)}
                    </span>
                  </div>
                  <select
                    className={`w-full rounded-2xl border px-4 py-3 text-sm outline-none transition focus:ring-4 ${difficultyFieldClass(createForm.difficulty)}`}
                    value={createForm.difficulty}
                    onChange={(e: React.ChangeEvent<HTMLSelectElement>) => setCreateForm((current: CreateProjectState) => ({ ...current, difficulty: e.target.value }))}
                  >
                    <option value="easy">easy</option>
                    <option value="medium">medium</option>
                    <option value="hard">hard</option>
                  </select>
                </div>
              </div>
            </div>

            <div className="mt-6 flex items-center justify-end gap-3">
              <button
                type="button"
                onClick={() => setShowCreateCard(false)}
                className="rounded-2xl border border-slate-200 px-4 py-3 text-sm font-bold text-slate-600 transition hover:bg-slate-50"
              >
                취소
              </button>
              <button
                disabled={creatingProject}
                className="rounded-2xl bg-slate-900 px-5 py-3 text-sm font-bold text-white transition hover:bg-slate-700 disabled:opacity-50"
              >
                {creatingProject ? '생성 중...' : '프로젝트 생성'}
              </button>
            </div>
          </form>
        </div>
      )}
    </main>
  );
}
