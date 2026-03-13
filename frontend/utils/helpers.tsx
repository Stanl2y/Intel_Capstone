import React from 'react';

export function formatDate(value: string | null) {
    if (!value) return '-';
    const d = new Date(value);
    return d.toLocaleString('ko-KR', { year: 'numeric', month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit' });
}

export function parseCommaText(value: string) {
    return value
        .split(',')
        .map((s) => s.trim())
        .filter(Boolean);
}

export function parseLineText(value: string) {
    return value
        .split('\n')
        .map((s) => s.trim())
        .filter(Boolean);
}

export function toCommaText(values: string[]) {
    if (!Array.isArray(values)) return '';
    return values.join(', ');
}

export function toLineText(values: string[]) {
    if (!Array.isArray(values)) return '';
    return values.join('\n');
}

export function statusLabel(value: string) {
    const table: Record<string, string> = {
        draft: 'Draft',
        materials_ready: 'Materials Ready',
        analysis_ready: 'Analysis',
        blueprint_ready: 'Blueprint',
        questions_generated: 'Generated',
        questions_validated: 'Validated',
        questions_confirmed: 'Confirmed',
    };
    return table[value] || value;
}

export function difficultyLabel(value: string) {
    const table: Record<string, string> = {
        easy: 'Easy',
        medium: 'Medium',
        hard: 'Hard',
    };
    return table[value] || value;
}

export function difficultyBadgeClass(value: string) {
    const table: Record<string, string> = {
        easy: 'border border-emerald-200 bg-emerald-50 text-emerald-700',
        medium: 'border border-amber-200 bg-amber-50 text-amber-700',
        hard: 'border border-rose-200 bg-rose-50 text-rose-700',
    };
    return table[value] || 'border border-slate-200 bg-slate-100 text-slate-600';
}

export function difficultyFieldClass(value: string) {
    const table: Record<string, string> = {
        easy: 'border-emerald-200 bg-emerald-50/70 text-emerald-900 focus:border-emerald-300 focus:bg-white focus:ring-emerald-100',
        medium: 'border-amber-200 bg-amber-50/70 text-amber-900 focus:border-amber-300 focus:bg-white focus:ring-amber-100',
        hard: 'border-rose-200 bg-rose-50/70 text-rose-900 focus:border-rose-300 focus:bg-white focus:ring-rose-100',
    };
    return table[value] || 'border-slate-100 bg-slate-50/50 text-slate-900 focus:border-slate-300 focus:bg-white focus:ring-slate-100';
}

export function difficultyPanelClass(value: string) {
    const table: Record<string, string> = {
        easy: 'border border-emerald-200 bg-emerald-50 text-emerald-900',
        medium: 'border border-amber-200 bg-amber-50 text-amber-900',
        hard: 'border border-rose-200 bg-rose-50 text-rose-900',
    };
    return table[value] || 'border border-slate-200 bg-slate-50 text-slate-900';
}

export function difficultyDotClass(value: string) {
    const table: Record<string, string> = {
        easy: 'bg-emerald-500',
        medium: 'bg-amber-500',
        hard: 'bg-rose-500',
    };
    return table[value] || 'bg-slate-500';
}

export function SearchIcon() {
    return (
        <svg width="20" height="20" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" viewBox="0 0 24 24">
            <circle cx="11" cy="11" r="8" />
            <path d="M21 21l-4.35-4.35" />
        </svg>
    );
}

export function GridIcon() {
    return (
        <svg width="20" height="20" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" viewBox="0 0 24 24">
            <rect x="3" y="3" width="7" height="7" rx="1.5" />
            <rect x="14" y="3" width="7" height="7" rx="1.5" />
            <rect x="14" y="14" width="7" height="7" rx="1.5" />
            <rect x="3" y="14" width="7" height="7" rx="1.5" />
        </svg>
    );
}

export function TrashIcon() {
    return (
        <svg width="18" height="18" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" viewBox="0 0 24 24">
            <path d="M3 6h18" />
            <path d="M19 6v14a2 2 0 01-2 2H7a2 2 0 01-2-2V6m3 0V4a2 2 0 012-2h4a2 2 0 012 2v2" />
            <path d="M10 11v6" />
            <path d="M14 11v6" />
        </svg>
    );
}

export function questionTypeLabel(value: string) {
    const table: Record<string, string> = {
        recall: 'Recall',
        understand: 'Understand',
        apply: 'Apply',
        analyze: 'Analyze',
        evaluate: 'Evaluate',
    };
    return table[value] || value;
}
