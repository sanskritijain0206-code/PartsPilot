import React from 'react';
import { Verdict, ReviewStatus, FindingSeverity, EvidenceStatus, BOMVerificationStatus } from '../types';

export const VerdictBadge: React.FC<{ verdict?: Verdict | string }> = ({ verdict }) => {
  if (!verdict) return <span className="px-2.5 py-1 text-xs font-semibold rounded-full bg-slate-800 text-slate-400 border border-slate-700">NOT ASSIGNED</span>;

  const normalized = verdict.toUpperCase();
  if (normalized === 'PASS') {
    return <span className="px-3 py-1 text-xs font-bold rounded-full bg-emerald-500/10 text-emerald-400 border border-emerald-500/30">✓ PASS</span>;
  }
  if (normalized === 'PASS_WITH_WARNINGS' || normalized === 'CONDITIONAL_PASS') {
    return <span className="px-3 py-1 text-xs font-bold rounded-full bg-amber-500/10 text-amber-400 border border-amber-500/30">⚠ PASS WITH WARNINGS</span>;
  }
  if (normalized === 'FAIL') {
    return <span className="px-3 py-1 text-xs font-bold rounded-full bg-rose-500/10 text-rose-400 border border-rose-500/30">✗ FAIL</span>;
  }
  if (normalized === 'NEEDS_REVISION') {
    return <span className="px-3 py-1 text-xs font-bold rounded-full bg-orange-500/10 text-orange-400 border border-orange-500/30">⚡ NEEDS REVISION</span>;
  }
  return <span className="px-3 py-1 text-xs font-bold rounded-full bg-slate-800 text-slate-300 border border-slate-700">? {normalized}</span>;
};

export const StatusBadge: React.FC<{ status: ReviewStatus | string }> = ({ status }) => {
  const s = status.toUpperCase();
  const styles: Record<string, string> = {
    PENDING: 'bg-slate-800 text-slate-300 border-slate-700',
    CLONING: 'bg-sky-500/10 text-sky-400 border-sky-500/30 animate-pulse',
    ANALYZING: 'bg-indigo-500/10 text-indigo-400 border-indigo-500/30 animate-pulse',
    BUILDING: 'bg-amber-500/10 text-amber-400 border-amber-500/30 animate-pulse',
    TESTING: 'bg-blue-500/10 text-blue-400 border-blue-500/30 animate-pulse',
    AWAITING_REVIEWER: 'bg-violet-500/15 text-violet-300 border-violet-500/40 font-semibold',
    APPROVED: 'bg-emerald-500/10 text-emerald-400 border-emerald-500/30',
    REJECTED: 'bg-rose-500/10 text-rose-400 border-rose-500/30',
    PUBLISHED: 'bg-teal-500/10 text-teal-400 border-teal-500/30',
    FAILED: 'bg-red-500/10 text-red-400 border-red-500/30',
  };

  return (
    <span className={`px-2.5 py-1 text-xs rounded-full border ${styles[s] || styles.PENDING}`}>
      {s.replace('_', ' ')}
    </span>
  );
};

export const SeverityBadge: React.FC<{ severity: FindingSeverity | string }> = ({ severity }) => {
  const sev = severity.toUpperCase();
  const styles: Record<string, string> = {
    CRITICAL: 'bg-red-950 text-red-300 border-red-600 font-bold',
    HIGH: 'bg-rose-500/15 text-rose-400 border-rose-500/40 font-semibold',
    MEDIUM: 'bg-amber-500/15 text-amber-300 border-amber-500/30',
    LOW: 'bg-blue-500/10 text-blue-400 border-blue-500/30',
    INFO: 'bg-slate-800 text-slate-400 border-slate-700',
  };
  return (
    <span className={`px-2 py-0.5 text-xs rounded border ${styles[sev] || styles.INFO}`}>
      {sev}
    </span>
  );
};

export const EvidenceBadge: React.FC<{ status: EvidenceStatus | string }> = ({ status }) => {
  const st = status.toUpperCase();
  if (st === 'VERIFIED' || st === 'SUPPORTED') {
    return <span className="px-2 py-0.5 text-xs rounded font-medium bg-emerald-500/15 text-emerald-400 border border-emerald-500/30">✓ VERIFIED</span>;
  }
  if (st === 'CONTRADICTED') {
    return <span className="px-2 py-0.5 text-xs rounded font-medium bg-rose-500/15 text-rose-400 border border-rose-500/30">✗ CONTRADICTED</span>;
  }
  return <span className="px-2 py-0.5 text-xs rounded font-medium bg-amber-500/15 text-amber-300 border border-amber-500/30">? INSUFFICIENT EVIDENCE</span>;
};

export const BOMBadge: React.FC<{ status: BOMVerificationStatus | string }> = ({ status }) => {
  const st = status.toUpperCase();
  if (st === 'VERIFIED') {
    return <span className="px-2.5 py-0.5 text-xs font-semibold rounded-full bg-emerald-500/15 text-emerald-400 border border-emerald-500/30">VERIFIED</span>;
  }
  if (st === 'MISMATCHED') {
    return <span className="px-2.5 py-0.5 text-xs font-semibold rounded-full bg-rose-500/15 text-rose-400 border border-rose-500/30">PIN MISMATCH</span>;
  }
  if (st === 'NOT_FOUND') {
    return <span className="px-2.5 py-0.5 text-xs font-semibold rounded-full bg-amber-500/15 text-amber-300 border border-amber-500/30">UNUSED IN CODE</span>;
  }
  return <span className="px-2.5 py-0.5 text-xs font-semibold rounded-full bg-slate-800 text-slate-400 border border-slate-700">MANUAL CHECK</span>;
};
