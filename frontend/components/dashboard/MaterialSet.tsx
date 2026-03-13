import React from 'react';
import { MaterialSummary } from '@/types/dashboard';

interface MaterialSetProps {
    materials: MaterialSummary[];
    pdfFiles: File[];
    setPdfFiles: React.Dispatch<React.SetStateAction<File[]>>;
    replaceMaterials: () => void;
    uploadingMaterials: boolean;
    deleteMaterial: (id: number) => void;
    deletingMaterialId: number | null;
}

export default function MaterialSet({
    materials,
    pdfFiles,
    setPdfFiles,
    replaceMaterials,
    uploadingMaterials,
    deleteMaterial,
    deletingMaterialId,
}: MaterialSetProps) {
    return (
        <section className="rounded-[30px] border border-white/80 bg-white p-6 shadow-sm transition-shadow hover:shadow-md">
            <div className="flex flex-wrap items-center justify-between gap-3 mb-5">
                <div>
                    <h2 className="text-lg font-extrabold text-slate-900">Material Set</h2>
                    <p className="mt-1 text-sm text-slate-500">여러 PDF를 넣으면 현재 세트를 교체합니다.</p>
                </div>
                <span className="flex items-center gap-1.5 rounded-full border border-slate-200 bg-white px-4 py-1.5 shadow-sm">
                    <span className="text-xs font-bold text-slate-700">Files:</span>
                    <span className="text-sm font-black text-slate-900">{materials.length}</span>
                </span>
            </div>

            <div className="mt-4 rounded-[24px] border-2 border-dashed border-slate-200 bg-slate-50 p-5 transition-colors focus-within:border-emerald-300 focus-within:bg-emerald-50/30 hover:border-slate-300">
                <input
                    className="block w-full text-sm text-slate-700 file:mr-4 file:rounded-xl file:border-0 file:bg-slate-900 file:px-4 file:py-2 file:text-sm file:font-semibold file:text-white hover:file:bg-slate-800"
                    type="file"
                    accept="application/pdf"
                    multiple
                    onChange={(e: React.ChangeEvent<HTMLInputElement>) => setPdfFiles(Array.from(e.target.files || []))}
                />
                <button
                    onClick={replaceMaterials}
                    disabled={pdfFiles.length === 0 || uploadingMaterials}
                    className="mt-5 w-full rounded-2xl bg-emerald-400 px-4 py-3.5 text-sm font-bold text-slate-900 shadow-lg shadow-emerald-400/30 transition-all hover:scale-[1.02] hover:bg-emerald-300 active:scale-[0.98] disabled:opacity-50 disabled:hover:scale-100 disabled:hover:bg-emerald-400"
                >
                    {uploadingMaterials ? '세트 교체 중...' : 'PDF 세트 교체'}
                </button>
            </div>

            <div className="mt-6 max-h-[320px] space-y-3 overflow-y-auto pr-2 custom-scrollbar">
                {materials.length === 0 && (
                    <div className="flex h-32 flex-col items-center justify-center rounded-2xl bg-slate-50 px-4 text-center text-sm text-slate-500 border border-slate-100">
                        <svg className="mb-2 h-8 w-8 text-slate-300" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                            <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M9 13h6m-3-3v6m5 5H7a2 2 0 01-2-2V5a2 2 0 012-2h5.586a1 1 0 01.707.293l5.414 5.414a1 1 0 01.293.707V19a2 2 0 01-2 2z" />
                        </svg>
                        등록된 PDF가 없습니다
                    </div>
                )}
                {materials.map((material) => (
                    <div key={material.id} className="group rounded-2xl border border-slate-200 bg-slate-50 p-4 transition-all hover:border-slate-300 hover:bg-white hover:shadow-sm">
                        <div className="flex items-start justify-between gap-3">
                            <div className="min-w-0">
                                <p className="truncate text-sm font-bold text-slate-900 group-hover:text-emerald-700 transition-colors">{material.filename}</p>
                                <div className="mt-1.5 flex items-center gap-2 text-xs font-medium text-slate-500">
                                    <span className="rounded-md bg-white px-2 py-0.5 border border-slate-100 shadow-sm">{material.page_count} pages</span>
                                    <span className="rounded-md bg-white px-2 py-0.5 border border-slate-100 shadow-sm">{material.chunk_count} chunks</span>
                                </div>
                            </div>
                            <button
                                onClick={() => deleteMaterial(material.id)}
                                disabled={deletingMaterialId === material.id}
                                className="flex h-9 items-center justify-center rounded-xl bg-white px-4 text-xs font-bold text-rose-500 shadow-sm transition-colors hover:bg-rose-50 hover:text-rose-600 disabled:opacity-50 border border-slate-100"
                            >
                                {deletingMaterialId === material.id ? '삭제 중' : '삭제'}
                            </button>
                        </div>
                    </div>
                ))}
            </div>
        </section>
    );
}
