import React, { useEffect, useState, useRef } from 'react';
import {
  FileText,
  CheckCircle2,
  AlertTriangle,
  XCircle,
  ExternalLink,
  RefreshCw,
  Terminal,
  Cpu,
  Layers,
  Sparkles,
  GitPullRequest,
  Download,
  ThumbsUp,
  ThumbsDown,
  Edit3,
  Send,
  ShieldCheck,
  Code,
  Tag,
  Hash,
} from 'lucide-react';
import { apiService } from '../services/api';
import {
  ReviewDetail,
  ReviewProgress,
  ReviewReport,
  Finding,
  BOMRecord,
  BOMVerificationSummary,
  GitHubIssueDraft,
} from '../types';
import { VerdictBadge, StatusBadge, SeverityBadge, EvidenceBadge, BOMBadge } from '../components/Badges';
import { ProgressBar } from '../components/ProgressBar';
import { TerminalViewer } from '../components/TerminalViewer';
import { CodeSnippetViewer } from '../components/CodeSnippetViewer';

interface ReviewDetailPageProps {
  reviewId: string;
  onNavigate: (tab: string, reviewId?: string) => void;
}

export const ReviewDetailPage: React.FC<ReviewDetailPageProps> = ({ reviewId, onNavigate }) => {
  const [review, setReview] = useState<ReviewDetail | null>(null);
  const [progress, setProgress] = useState<ReviewProgress | null>(null);
  const [claimsAudit, setClaimsAudit] = useState<any>(null);
  const [bomVerification, setBOMVerification] = useState<BOMVerificationSummary | null>(null);
  const [activeTab, setActiveTab] = useState<
    'overview' | 'repo' | 'claims' | 'build' | 'bom' | 'findings' | 'issues'
  >('overview');
  const [loading, setLoading] = useState(true);
  const [actionLoading, setActionLoading] = useState(false);
  const [notification, setNotification] = useState<{ type: 'success' | 'error'; message: string } | null>(null);

  // Filter states
  const [findingSeverityFilter, setFindingSeverityFilter] = useState<string>('ALL');
  const [claimStatusFilter, setClaimStatusFilter] = useState<string>('ALL');

  // Modals
  const [editingFinding, setEditingFinding] = useState<Finding | null>(null);
  const [editingDraft, setEditingDraft] = useState<GitHubIssueDraft | null>(null);
  const [reviewerDecisionNotes, setReviewerDecisionNotes] = useState('');

  const pollingRef = useRef<number | null>(null);

  useEffect(() => {
    loadAllData();
    startPolling();
    return () => stopPolling();
  }, [reviewId]);

  const loadAllData = async () => {
    try {
      setLoading(true);
      const [revData, progData] = await Promise.all([
        apiService.getReview(reviewId),
        apiService.getReviewProgress(reviewId).catch(() => null),
      ]);
      setReview(revData);
      if (progData) setProgress(progData);

      // Async load claims & BOM
      apiService.getReviewClaims(reviewId).then(setClaimsAudit).catch(() => null);
      apiService.getBOMVerification(reviewId).then(setBOMVerification).catch(() => null);
    } catch (err: any) {
      console.error('Failed to load review detail:', err);
      showNotification('error', 'Failed to load review details.');
    } finally {
      setLoading(false);
    }
  };

  const startPolling = () => {
    stopPolling();
    pollingRef.current = window.setInterval(async () => {
      try {
        const prog = await apiService.getReviewProgress(reviewId);
        setProgress(prog);

        const activeStatuses = ['PENDING', 'CLONING', 'ANALYZING', 'BUILDING', 'TESTING'];
        if (!activeStatuses.includes(prog.status)) {
          // Re-fetch complete details once completed
          const rev = await apiService.getReview(reviewId);
          setReview(rev);
          apiService.getReviewClaims(reviewId).then(setClaimsAudit).catch(() => null);
          apiService.getBOMVerification(reviewId).then(setBOMVerification).catch(() => null);
          stopPolling();
        }
      } catch (e) {
        // Ignore background polling glitches
      }
    }, 2500);
  };

  const stopPolling = () => {
    if (pollingRef.current) {
      clearInterval(pollingRef.current);
      pollingRef.current = null;
    }
  };

  const showNotification = (type: 'success' | 'error', message: string) => {
    setNotification({ type, message });
    setTimeout(() => setNotification(null), 4000);
  };

  // Actions
  const handleCancelReview = async () => {
    try {
      setActionLoading(true);
      await apiService.cancelReview(reviewId);
      showNotification('success', 'Review cancelled.');
      await loadAllData();
    } catch (err: any) {
      showNotification('error', err?.response?.data?.detail || 'Failed to cancel review.');
    } finally {
      setActionLoading(false);
    }
  };

  const handleRerunReview = async () => {
    try {
      setActionLoading(true);
      await apiService.startReview(reviewId, { run_sandbox: true, llm_provider: 'mock' });
      showNotification('success', 'Review re-initiated.');
      startPolling();
      await loadAllData();
    } catch (err: any) {
      showNotification('error', err?.response?.data?.detail || 'Failed to restart review.');
    } finally {
      setActionLoading(false);
    }
  };

  const handleUpdateFindingStatus = async (findingId: string, status: string) => {
    try {
      await apiService.updateFinding(findingId, { reviewer_status: status });
      showNotification('success', `Finding marked as ${status}.`);
      const updated = await apiService.getReview(reviewId);
      setReview(updated);
    } catch (err: any) {
      showNotification('error', 'Failed to update finding status.');
    }
  };

  const handleSaveFindingEdit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!editingFinding) return;
    try {
      await apiService.updateFinding(editingFinding.id, {
        title: editingFinding.title,
        description: editingFinding.description,
        reviewer_notes: editingFinding.reviewer_notes,
        reviewer_status: 'MODIFIED',
      });
      showNotification('success', 'Finding updated successfully.');
      setEditingFinding(null);
      const updated = await apiService.getReview(reviewId);
      setReview(updated);
    } catch (err) {
      showNotification('error', 'Failed to save finding edits.');
    }
  };

  const handleSaveDraftEdit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!editingDraft) return;
    try {
      await apiService.updateIssueDraft(editingDraft.id, {
        title: editingDraft.title,
        body: editingDraft.body,
        labels: editingDraft.labels,
      });
      showNotification('success', 'Issue draft updated.');
      setEditingDraft(null);
      const updated = await apiService.getReview(reviewId);
      setReview(updated);
    } catch (err) {
      showNotification('error', 'Failed to save issue draft changes.');
    }
  };

  const handlePublishIssue = async (draftId: string) => {
    try {
      setActionLoading(true);
      const res = await apiService.publishIssueDraft(draftId);
      showNotification('success', `Published to GitHub! Issue #${res.github_issue_url?.split('/').pop()}`);
      const updated = await apiService.getReview(reviewId);
      setReview(updated);
    } catch (err: any) {
      showNotification('error', err?.response?.data?.detail || 'Failed to publish to GitHub. Ensure GITHUB_TOKEN is set.');
    } finally {
      setActionLoading(false);
    }
  };

  const handleReviewerDecision = async (action: 'APPROVE' | 'REJECT') => {
    try {
      setActionLoading(true);
      await apiService.submitDecision(reviewId, action, reviewerDecisionNotes);
      showNotification('success', `Submission ${action === 'APPROVE' ? 'Approved' : 'Rejected'}.`);
      setReviewerDecisionNotes('');
      const updated = await apiService.getReview(reviewId);
      setReview(updated);
    } catch (err) {
      showNotification('error', 'Failed to submit decision.');
    } finally {
      setActionLoading(false);
    }
  };

  const exportMarkdown = () => {
    if (!review) return;
    const content = `# PartsPilot Review Report: ${review.repo_url}
- **Verdict:** ${review.verdict || 'N/A'}
- **Project Type:** ${review.project_type || 'N/A'}
- **Status:** ${review.status}
- **Date:** ${new Date(review.created_at).toISOString()}

## Executive Summary
${review.verdict_summary || 'No summary available.'}

## Justification & Evidence
${review.justification_report || 'No detailed justification recorded.'}

## Findings (${review.findings.length})
${review.findings
  .map(
    (f, idx) => `### ${idx + 1}. [${f.severity}] ${f.title}
- **Category:** ${f.category}
- **Classification:** ${f.classification}
- **File Reference:** ${f.file_path ? `${f.file_path}:${f.line_number || 1}` : 'N/A'}
- **Reviewer Status:** ${f.reviewer_status}

${f.description}

**Evidence:**
\`\`\`
${f.evidence || 'None'}
\`\`\`
`
  )
  .join('\n\n')}
`;
    const blob = new Blob([content], { type: 'text/markdown' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `partspilot_review_${reviewId.slice(0, 8)}.md`;
    a.click();
    URL.revokeObjectURL(url);
  };

  const exportJSON = () => {
    if (!review) return;
    const blob = new Blob([JSON.stringify(review, null, 2)], { type: 'application/json' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `partspilot_review_${reviewId.slice(0, 8)}.json`;
    a.click();
    URL.revokeObjectURL(url);
  };

  if (loading && !review) {
    return (
      <div className="max-w-7xl mx-auto px-4 py-20 text-center">
        <div className="w-12 h-12 border-4 border-emerald-500 border-t-transparent rounded-full animate-spin mx-auto mb-4"></div>
        <div className="text-white font-medium">Loading PartsPilot Review Workspace...</div>
      </div>
    );
  }

  if (!review) {
    return (
      <div className="max-w-4xl mx-auto px-4 py-20 text-center">
        <XCircle className="w-12 h-12 text-rose-500 mx-auto mb-3" />
        <h2 className="text-lg font-bold text-white">Review Not Found</h2>
        <p className="text-xs text-slate-400 mt-1">Review ID '{reviewId}' does not exist or has been deleted.</p>
        <button
          onClick={() => onNavigate('dashboard')}
          className="mt-4 px-4 py-2 rounded-lg bg-slate-800 text-slate-200 text-xs font-semibold hover:bg-slate-700"
        >
          Return to Dashboard
        </button>
      </div>
    );
  }

  const isRunning = ['PENDING', 'CLONING', 'ANALYZING', 'BUILDING', 'TESTING'].includes(review.status);

  // Filtered lists
  const filteredFindings = review.findings.filter((f) => {
    if (findingSeverityFilter === 'ALL') return true;
    return f.severity === findingSeverityFilter;
  });

  const rawClaims: any[] = claimsAudit?.claims || [];
  const rawEvidence: any[] = claimsAudit?.evidence_results || [];
  const filteredClaims = rawClaims.filter((c) => {
    if (claimStatusFilter === 'ALL') return true;
    const ev = rawEvidence.find((e) => e.claim_id === c.claim_id);
    return ev?.status === claimStatusFilter;
  });

  return (
    <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-8 space-y-6">
      {/* Toast Notification */}
      {notification && (
        <div
          className={`p-4 rounded-xl border text-sm font-medium flex items-center justify-between shadow-xl ${
            notification.type === 'success'
              ? 'bg-emerald-950/90 border-emerald-600 text-emerald-200'
              : 'bg-rose-950/90 border-rose-600 text-rose-200'
          }`}
        >
          <span>{notification.message}</span>
          <button onClick={() => setNotification(null)} className="ml-4 font-bold">
            ×
          </button>
        </div>
      )}

      {/* Review Header Card */}
      <div className="p-6 rounded-2xl bg-slate-900/80 border border-slate-800 shadow-xl space-y-4">
        <div className="flex flex-col md:flex-row md:items-center justify-between gap-4">
          <div>
            <div className="flex items-center space-x-2 text-xs font-mono text-slate-400 mb-1">
              <span>REVIEW ID: {review.id}</span>
              <span>·</span>
              <span>{new Date(review.created_at).toLocaleString()}</span>
            </div>
            <div className="flex items-center space-x-3">
              <h1 className="text-xl sm:text-2xl font-bold text-white truncate max-w-2xl">{review.repo_url}</h1>
              {review.repo_url.startsWith('http') && (
                <a
                  href={review.repo_url}
                  target="_blank"
                  rel="noreferrer"
                  className="p-1 rounded text-slate-400 hover:text-white"
                >
                  <ExternalLink className="w-4 h-4" />
                </a>
              )}
            </div>
          </div>

          <div className="flex items-center space-x-3">
            <VerdictBadge verdict={review.verdict} />
            <StatusBadge status={review.status} />

            {/* Actions */}
            {isRunning ? (
              <button
                onClick={handleCancelReview}
                disabled={actionLoading}
                className="px-3.5 py-2 rounded-xl text-xs font-semibold bg-rose-500/10 text-rose-300 border border-rose-500/30 hover:bg-rose-500/20 transition"
              >
                Cancel Review
              </button>
            ) : (
              <button
                onClick={handleRerunReview}
                disabled={actionLoading}
                className="flex items-center space-x-1.5 px-3.5 py-2 rounded-xl text-xs font-semibold bg-slate-800 text-slate-200 hover:bg-slate-700 transition"
              >
                <RefreshCw className={`w-3.5 h-3.5 ${actionLoading ? 'animate-spin' : ''}`} />
                <span>Re-run Review</span>
              </button>
            )}

            <button
              onClick={exportMarkdown}
              className="p-2 rounded-xl bg-slate-800 text-slate-300 hover:text-white"
              title="Export Markdown Report"
            >
              <Download className="w-4 h-4" />
            </button>
          </div>
        </div>

        {/* Live Multi-Agent Pipeline Progress */}
        <ProgressBar
          currentStage={progress?.current_stage || (isRunning ? 'analyzing' : 'completed')}
          completedStages={progress?.completed_stages || []}
          percentComplete={progress?.percent_complete || (isRunning ? 25 : 100)}
          latestMessage={progress?.latest_message || (isRunning ? 'Executing multi-agent analysis...' : 'Completed')}
          status={review.status}
        />
      </div>

      {/* Workspace Tabs */}
      <div className="border-b border-slate-800 flex overflow-x-auto space-x-2 text-sm font-medium">
        {[
          { key: 'overview', label: 'Overview & Verdict', icon: ShieldCheck },
          { key: 'repo', label: 'Repository Analysis', icon: Layers },
          { key: 'claims', label: `Claims & Evidence (${rawClaims.length})`, icon: Sparkles },
          { key: 'build', label: `Sandbox Execution`, icon: Terminal },
          {
            key: 'bom',
            label: `BOM Verification (${bomVerification?.total_components || review.bom_records.length})`,
            icon: Cpu,
          },
          { key: 'findings', label: `Findings & Moderation (${review.findings.length})`, icon: CheckCircle2 },
          { key: 'issues', label: `GitHub Drafts (${review.issue_drafts.length})`, icon: GitPullRequest },
        ].map((tab) => {
          const Icon = tab.icon;
          const isActive = activeTab === tab.key;
          return (
            <button
              key={tab.key}
              onClick={() => setActiveTab(tab.key as any)}
              className={`flex items-center space-x-2 px-4 py-3 border-b-2 font-medium text-xs whitespace-nowrap transition ${
                isActive
                  ? 'border-emerald-500 text-emerald-400 font-semibold'
                  : 'border-transparent text-slate-400 hover:text-slate-200'
              }`}
            >
              <Icon className="w-4 h-4" />
              <span>{tab.label}</span>
            </button>
          );
        })}
      </div>

      {/* TAB 1: OVERVIEW & VERDICT */}
      {activeTab === 'overview' && (
        <div className="space-y-6">
          {/* Executive Verdict Card */}
          <div className="p-6 rounded-2xl bg-slate-900/70 border border-slate-800 shadow-xl space-y-4">
            <div className="flex items-center justify-between">
              <span className="text-xs uppercase font-semibold text-slate-400 tracking-wider">
                Agent 6 Synthesis Verdict
              </span>
              <VerdictBadge verdict={review.verdict} />
            </div>

            <div className="text-base text-slate-100 font-medium leading-relaxed">
              {review.verdict_summary || 'Analysis in progress or pending verdict synthesis.'}
            </div>

            {review.justification_report && (
              <div className="mt-4 pt-4 border-t border-slate-800 text-xs text-slate-300 whitespace-pre-wrap leading-relaxed font-sans bg-slate-950/60 p-4 rounded-xl border border-slate-800/80">
                {review.justification_report}
              </div>
            )}
          </div>

          {/* Reviewer Moderation Action Bar */}
          <div className="p-6 rounded-2xl bg-gradient-to-r from-slate-900 to-indigo-950/30 border border-slate-800 shadow-xl space-y-4">
            <div className="flex items-center space-x-2 text-white font-semibold text-sm">
              <ThumbsUp className="w-4 h-4 text-emerald-400" />
              <span>Human-in-the-Loop Reviewer Decision Checkpoint</span>
            </div>
            <p className="text-xs text-slate-400 leading-relaxed">
              PartsPilot requires human authorization before publishing or closing reviews. Approve, request changes, or reject based on the evidence.
            </p>

            <textarea
              value={reviewerDecisionNotes}
              onChange={(e) => setReviewerDecisionNotes(e.target.value)}
              placeholder="Add reviewer notes or feedback for the submitter..."
              className="w-full px-4 py-3 rounded-xl bg-slate-950 border border-slate-800 text-xs text-white placeholder-slate-500 focus:outline-none focus:border-emerald-500"
              rows={3}
            />

            <div className="flex items-center space-x-3 pt-2">
              <button
                onClick={() => handleReviewerDecision('APPROVE')}
                disabled={actionLoading}
                className="flex items-center space-x-1.5 px-4 py-2.5 rounded-xl text-xs font-semibold bg-emerald-500 hover:bg-emerald-400 text-slate-950 shadow-md shadow-emerald-500/20 transition"
              >
                <ThumbsUp className="w-3.5 h-3.5" />
                <span>Approve Submission</span>
              </button>
              <button
                onClick={() => handleReviewerDecision('REJECT')}
                disabled={actionLoading}
                className="flex items-center space-x-1.5 px-4 py-2.5 rounded-xl text-xs font-semibold bg-rose-500/15 text-rose-300 border border-rose-500/30 hover:bg-rose-500/25 transition"
              >
                <ThumbsDown className="w-3.5 h-3.5" />
                <span>Reject / Request Changes</span>
              </button>

              <div className="flex-1"></div>

              <button
                onClick={exportJSON}
                className="px-3.5 py-2.5 rounded-xl border border-slate-800 bg-slate-950 text-slate-300 hover:text-white text-xs font-semibold transition"
              >
                Export JSON
              </button>
            </div>
          </div>
        </div>
      )}

      {/* TAB 2: REPOSITORY ANALYSIS */}
      {activeTab === 'repo' && (
        <div className="p-6 rounded-2xl bg-slate-900/70 border border-slate-800 shadow-xl space-y-6">
          <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
            <div className="p-4 rounded-xl bg-slate-950 border border-slate-800">
              <span className="text-xs text-slate-400 uppercase font-mono">Detected Project Type</span>
              <div className="text-lg font-bold text-white mt-1 capitalize">{review.project_type || 'Unknown'}</div>
            </div>
            <div className="p-4 rounded-xl bg-slate-950 border border-slate-800">
              <span className="text-xs text-slate-400 uppercase font-mono">Build System</span>
              <div className="text-lg font-bold text-emerald-400 mt-1 uppercase">{review.build_status}</div>
            </div>
            <div className="p-4 rounded-xl bg-slate-950 border border-slate-800">
              <span className="text-xs text-slate-400 uppercase font-mono">Test Framework</span>
              <div className="text-lg font-bold text-teal-400 mt-1 uppercase">{review.test_status}</div>
            </div>
          </div>

          {claimsAudit?.inventory && (
            <div className="space-y-4">
              <h3 className="text-sm font-semibold text-white">Repository Scanned Files</h3>
              <div className="grid grid-cols-1 sm:grid-cols-2 md:grid-cols-4 gap-3 text-xs font-mono">
                <div className="p-3 rounded-lg bg-slate-950 border border-slate-800">
                  <div className="text-slate-400 font-semibold mb-1">Manifests</div>
                  {claimsAudit.inventory.manifest_files?.map((f: string, i: number) => (
                    <div key={i} className="text-emerald-400 truncate">
                      • {f}
                    </div>
                  )) || <div className="text-slate-600">None</div>}
                </div>

                <div className="p-3 rounded-lg bg-slate-950 border border-slate-800">
                  <div className="text-slate-400 font-semibold mb-1">BOM / Hardware</div>
                  {claimsAudit.inventory.bom_files?.map((f: string, i: number) => (
                    <div key={i} className="text-amber-400 truncate">
                      • {f}
                    </div>
                  )) || <div className="text-slate-600">None</div>}
                </div>

                <div className="p-3 rounded-lg bg-slate-950 border border-slate-800">
                  <div className="text-slate-400 font-semibold mb-1">README Files</div>
                  {claimsAudit.inventory.readme_files?.map((f: string, i: number) => (
                    <div key={i} className="text-sky-400 truncate">
                      • {f}
                    </div>
                  )) || <div className="text-slate-600">None</div>}
                </div>

                <div className="p-3 rounded-lg bg-slate-950 border border-slate-800">
                  <div className="text-slate-400 font-semibold mb-1">Test Files</div>
                  {claimsAudit.inventory.test_files?.map((f: string, i: number) => (
                    <div key={i} className="text-teal-400 truncate">
                      • {f}
                    </div>
                  )) || <div className="text-slate-600">None</div>}
                </div>
              </div>
            </div>
          )}
        </div>
      )}

      {/* TAB 3: CLAIMS & EVIDENCE */}
      {activeTab === 'claims' && (
        <div className="space-y-4">
          {/* Claim Filter Bar */}
          <div className="flex items-center justify-between p-4 rounded-xl bg-slate-900/60 border border-slate-800">
            <span className="text-xs text-slate-300 font-medium">Filter claims by verification evidence:</span>
            <div className="flex space-x-2">
              {['ALL', 'VERIFIED', 'CONTRADICTED', 'INSUFFICIENT_EVIDENCE'].map((st) => (
                <button
                  key={st}
                  onClick={() => setClaimStatusFilter(st)}
                  className={`px-3 py-1 text-xs rounded-lg font-medium transition ${
                    claimStatusFilter === st
                      ? 'bg-emerald-500 text-slate-950 font-bold'
                      : 'bg-slate-800 text-slate-400 hover:text-white'
                  }`}
                >
                  {st.replace('_', ' ')}
                </button>
              ))}
            </div>
          </div>

          {filteredClaims.length === 0 ? (
            <div className="p-12 text-center text-slate-500 bg-slate-900/40 rounded-xl border border-slate-800">
              No claims match the selected filter.
            </div>
          ) : (
            filteredClaims.map((claim: any) => {
              const evidence = rawEvidence.find((e: any) => e.claim_id === claim.claim_id);
              return (
                <div
                  key={claim.claim_id}
                  className="p-5 rounded-xl border border-slate-800 bg-slate-900/60 space-y-3 shadow-md"
                >
                  <div className="flex items-start justify-between gap-4">
                    <div>
                      <div className="flex items-center space-x-2 text-xs font-mono mb-1">
                        <span className="text-emerald-400 font-bold">{claim.claim_id}</span>
                        <span className="text-slate-500">·</span>
                        <span className="text-slate-400 uppercase">{claim.category}</span>
                      </div>
                      <p className="text-sm font-semibold text-white leading-relaxed">"{claim.original_text}"</p>
                    </div>
                    {evidence && <EvidenceBadge status={evidence.status} />}
                  </div>

                  {evidence && (
                    <div className="pt-3 border-t border-slate-800/80 space-y-2">
                      <div className="text-xs text-slate-300 leading-relaxed">
                        <span className="font-semibold text-slate-400">Reasoning:</span> {evidence.reasoning}
                      </div>

                      {evidence.evidence_items && evidence.evidence_items.length > 0 && (
                        <div className="space-y-2 mt-2">
                          {evidence.evidence_items.map((item: any, idx: number) => (
                            <CodeSnippetViewer
                              key={idx}
                              filePath={item.file_path}
                              lineNumber={item.line_number}
                              lineEnd={item.line_end}
                              snippet={item.snippet}
                            />
                          ))}
                        </div>
                      )}
                    </div>
                  )}
                </div>
              );
            })
          )}
        </div>
      )}

      {/* TAB 4: BUILD & SANDBOX */}
      {activeTab === 'build' && (
        <div className="space-y-6">
          {review.logs && review.logs.length > 0 ? (
            review.logs.map((log) => (
              <TerminalViewer
                key={log.id}
                title={`Stage: ${log.stage}`}
                stdout={log.stdout}
                stderr={log.stderr}
                exitCode={log.exit_code}
                durationMs={log.duration_ms}
                isEnvFailure={log.is_env_failure}
              />
            ))
          ) : (
            <div className="p-12 text-center text-slate-500 bg-slate-900/40 rounded-xl border border-slate-800">
              No sandbox execution logs available.
            </div>
          )}
        </div>
      )}

      {/* TAB 5: HARDWARE BOM */}
      {activeTab === 'bom' && (
        <div className="space-y-4">
          {bomVerification && (
            <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 text-xs">
              <div className="p-3 rounded-xl bg-slate-900/60 border border-slate-800">
                <span className="text-slate-400">Total Components</span>
                <div className="text-xl font-bold text-white mt-1">{bomVerification.total_components}</div>
              </div>
              <div className="p-3 rounded-xl bg-slate-900/60 border border-slate-800">
                <span className="text-slate-400">Verified in Code</span>
                <div className="text-xl font-bold text-emerald-400 mt-1">{bomVerification.verified_count}</div>
              </div>
              <div className="p-3 rounded-xl bg-slate-900/60 border border-slate-800">
                <span className="text-slate-400">Pin Mismatches</span>
                <div className="text-xl font-bold text-rose-400 mt-1">{bomVerification.mismatched_count}</div>
              </div>
              <div className="p-3 rounded-xl bg-slate-900/60 border border-slate-800">
                <span className="text-slate-400">Unused in Software</span>
                <div className="text-xl font-bold text-amber-400 mt-1">{bomVerification.not_found_count}</div>
              </div>
            </div>
          )}

          <div className="rounded-2xl border border-slate-800 bg-slate-900/50 overflow-hidden shadow-xl">
            <table className="w-full text-left text-xs text-slate-300">
              <thead className="uppercase bg-slate-900/80 text-slate-400 border-b border-slate-800 font-mono">
                <tr>
                  <th className="px-5 py-3.5">Component</th>
                  <th className="px-5 py-3.5">Designator</th>
                  <th className="px-5 py-3.5">Qty</th>
                  <th className="px-5 py-3.5">Category</th>
                  <th className="px-5 py-3.5">Verification Status</th>
                  <th className="px-5 py-3.5">Analysis / Notes</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/60">
                {(bomVerification?.items || []).map((item, idx) => (
                  <tr key={idx} className="hover:bg-slate-800/30">
                    <td className="px-5 py-3.5 font-semibold text-white">
                      {item.component_name}
                      {item.part_number && (
                        <span className="block text-[10px] text-slate-400 font-mono">{item.part_number}</span>
                      )}
                    </td>
                    <td className="px-5 py-3.5 font-mono text-slate-300">{item.designator || '—'}</td>
                    <td className="px-5 py-3.5 font-mono text-slate-300">{item.quantity}</td>
                    <td className="px-5 py-3.5 capitalize text-slate-400">{item.category}</td>
                    <td className="px-5 py-3.5">
                      <BOMBadge status={item.status} />
                    </td>
                    <td className="px-5 py-3.5 text-slate-300 leading-relaxed max-w-md">{item.explanation}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {/* TAB 6: FINDINGS & MODERATION */}
      {activeTab === 'findings' && (
        <div className="space-y-4">
          <div className="flex items-center justify-between p-4 rounded-xl bg-slate-900/60 border border-slate-800">
            <span className="text-xs text-slate-300 font-medium">Filter findings by severity:</span>
            <div className="flex space-x-2">
              {['ALL', 'CRITICAL', 'HIGH', 'MEDIUM', 'LOW'].map((sev) => (
                <button
                  key={sev}
                  onClick={() => setFindingSeverityFilter(sev)}
                  className={`px-3 py-1 text-xs rounded-lg font-medium transition ${
                    findingSeverityFilter === sev
                      ? 'bg-emerald-500 text-slate-950 font-bold'
                      : 'bg-slate-800 text-slate-400 hover:text-white'
                  }`}
                >
                  {sev}
                </button>
              ))}
            </div>
          </div>

          {filteredFindings.length === 0 ? (
            <div className="p-12 text-center text-slate-500 bg-slate-900/40 rounded-xl border border-slate-800">
              No findings match the selected criteria.
            </div>
          ) : (
            filteredFindings.map((finding) => (
              <div
                key={finding.id}
                className="p-5 rounded-xl border border-slate-800 bg-slate-900/60 space-y-3 shadow-md"
              >
                <div className="flex items-start justify-between gap-4">
                  <div>
                    <div className="flex items-center space-x-2 text-xs mb-1">
                      <SeverityBadge severity={finding.severity} />
                      <span className="text-slate-500">·</span>
                      <span className="text-xs font-semibold px-2 py-0.5 rounded bg-slate-800 text-slate-300 uppercase">
                        {finding.classification}
                      </span>
                      <span className="text-slate-500">·</span>
                      <span className="text-slate-400">{finding.category}</span>
                    </div>
                    <h3 className="text-sm font-bold text-white">{finding.title}</h3>
                  </div>

                  {/* Reviewer Action Controls */}
                  <div className="flex items-center space-x-2">
                    <span
                      className={`text-xs px-2 py-1 rounded font-semibold ${
                        finding.reviewer_status === 'APPROVED'
                          ? 'bg-emerald-500/10 text-emerald-400'
                          : finding.reviewer_status === 'REJECTED'
                          ? 'bg-rose-500/10 text-rose-400'
                          : 'bg-amber-500/10 text-amber-300'
                      }`}
                    >
                      {finding.reviewer_status}
                    </span>

                    <button
                      onClick={() => handleUpdateFindingStatus(finding.id, 'APPROVED')}
                      className="p-1.5 rounded bg-slate-800 hover:bg-emerald-500/20 text-slate-300 hover:text-emerald-400"
                      title="Approve finding"
                    >
                      <ThumbsUp className="w-3.5 h-3.5" />
                    </button>
                    <button
                      onClick={() => handleUpdateFindingStatus(finding.id, 'REJECTED')}
                      className="p-1.5 rounded bg-slate-800 hover:bg-rose-500/20 text-slate-300 hover:text-rose-400"
                      title="Reject finding"
                    >
                      <ThumbsDown className="w-3.5 h-3.5" />
                    </button>
                    <button
                      onClick={() => setEditingFinding(finding)}
                      className="p-1.5 rounded bg-slate-800 hover:bg-slate-700 text-slate-300 hover:text-white"
                      title="Edit finding"
                    >
                      <Edit3 className="w-3.5 h-3.5" />
                    </button>
                  </div>
                </div>

                <p className="text-xs text-slate-300 leading-relaxed">{finding.description}</p>

                {finding.file_path && (
                  <div className="flex items-center space-x-1.5 text-xs font-mono text-emerald-400">
                    <Code className="w-3.5 h-3.5" />
                    <span>
                      {finding.file_path}
                      {finding.line_number ? `:${finding.line_number}` : ''}
                    </span>
                  </div>
                )}

                {finding.evidence && (
                  <div className="p-3 rounded-lg bg-slate-950 font-mono text-xs text-slate-400 whitespace-pre-wrap">
                    {finding.evidence}
                  </div>
                )}
              </div>
            ))
          )}
        </div>
      )}

      {/* TAB 7: GITHUB ISSUES & APPROVAL */}
      {activeTab === 'issues' && (
        <div className="space-y-4">
          <div className="p-4 rounded-xl bg-slate-900/60 border border-slate-800 text-xs text-slate-300 leading-relaxed">
            <span className="font-semibold text-white">Strict Human-in-the-Loop Governance:</span> PartsPilot creates issue drafts for verified discrepancies. No issues are published to GitHub without reviewer approval.
          </div>

          {review.issue_drafts.length === 0 ? (
            <div className="p-12 text-center text-slate-500 bg-slate-900/40 rounded-xl border border-slate-800">
              No issues drafted for this review.
            </div>
          ) : (
            review.issue_drafts.map((draft) => (
              <div
                key={draft.id}
                className="p-5 rounded-xl border border-slate-800 bg-slate-900/60 space-y-3 shadow-md"
              >
                <div className="flex items-start justify-between gap-4">
                  <div>
                    <div className="flex items-center space-x-2 text-xs mb-1">
                      {draft.published ? (
                        <span className="px-2 py-0.5 rounded font-bold bg-teal-500/10 text-teal-400 border border-teal-500/30">
                          PUBLISHED
                        </span>
                      ) : (
                        <span className="px-2 py-0.5 rounded font-bold bg-amber-500/10 text-amber-300 border border-amber-500/30">
                          DRAFT (PENDING APPROVAL)
                        </span>
                      )}
                    </div>
                    <h3 className="text-sm font-bold text-white">{draft.title}</h3>
                  </div>

                  <div className="flex items-center space-x-2">
                    {!draft.published && (
                      <>
                        <button
                          onClick={() => setEditingDraft(draft)}
                          className="px-3 py-1.5 rounded-lg bg-slate-800 hover:bg-slate-700 text-xs font-semibold text-slate-200 transition"
                        >
                          Edit Draft
                        </button>
                        <button
                          onClick={() => handlePublishIssue(draft.id)}
                          disabled={actionLoading}
                          className="flex items-center space-x-1 px-3 py-1.5 rounded-lg bg-emerald-500 hover:bg-emerald-400 text-slate-950 text-xs font-bold transition shadow"
                        >
                          <Send className="w-3.5 h-3.5" />
                          <span>Publish to GitHub</span>
                        </button>
                      </>
                    )}

                    {draft.published && draft.github_issue_url && (
                      <a
                        href={draft.github_issue_url}
                        target="_blank"
                        rel="noreferrer"
                        className="flex items-center space-x-1 px-3 py-1.5 rounded-lg bg-teal-500/10 text-teal-300 border border-teal-500/30 hover:bg-teal-500/20 text-xs font-semibold transition"
                      >
                        <span>View on GitHub</span>
                        <ExternalLink className="w-3 h-3" />
                      </a>
                    )}
                  </div>
                </div>

                <div className="p-4 rounded-xl bg-slate-950 font-mono text-xs text-slate-300 whitespace-pre-wrap leading-relaxed">
                  {draft.body}
                </div>

                {draft.labels && draft.labels.length > 0 && (
                  <div className="flex flex-wrap gap-1.5">
                    {draft.labels.map((l: string, i: number) => (
                      <span
                        key={i}
                        className="px-2 py-0.5 rounded bg-slate-800 text-[10px] font-mono text-slate-400"
                      >
                        #{l}
                      </span>
                    ))}
                  </div>
                )}
              </div>
            ))
          )}
        </div>
      )}

      {/* Edit Finding Modal */}
      {editingFinding && (
        <div className="fixed inset-0 bg-slate-950/80 backdrop-blur-sm z-50 flex items-center justify-center p-4">
          <form
            onSubmit={handleSaveFindingEdit}
            className="w-full max-w-xl bg-slate-900 border border-slate-800 rounded-2xl p-6 space-y-4 shadow-2xl"
          >
            <h3 className="text-base font-bold text-white">Edit Finding Details</h3>

            <div>
              <label className="block text-xs font-semibold text-slate-400 mb-1">Title</label>
              <input
                type="text"
                value={editingFinding.title}
                onChange={(e) => setEditingFinding({ ...editingFinding, title: e.target.value })}
                className="w-full px-3.5 py-2 rounded-lg bg-slate-950 border border-slate-800 text-white text-xs focus:outline-none focus:border-emerald-500"
              />
            </div>

            <div>
              <label className="block text-xs font-semibold text-slate-400 mb-1">Description</label>
              <textarea
                value={editingFinding.description}
                onChange={(e) => setEditingFinding({ ...editingFinding, description: e.target.value })}
                rows={4}
                className="w-full px-3.5 py-2 rounded-lg bg-slate-950 border border-slate-800 text-white text-xs focus:outline-none focus:border-emerald-500"
              />
            </div>

            <div>
              <label className="block text-xs font-semibold text-slate-400 mb-1">Reviewer Notes</label>
              <textarea
                value={editingFinding.reviewer_notes || ''}
                onChange={(e) => setEditingFinding({ ...editingFinding, reviewer_notes: e.target.value })}
                rows={2}
                placeholder="Optional notes regarding this adjustment..."
                className="w-full px-3.5 py-2 rounded-lg bg-slate-950 border border-slate-800 text-white text-xs focus:outline-none focus:border-emerald-500"
              />
            </div>

            <div className="flex justify-end space-x-2 pt-2">
              <button
                type="button"
                onClick={() => setEditingFinding(null)}
                className="px-4 py-2 rounded-lg bg-slate-800 text-slate-300 text-xs font-semibold hover:bg-slate-700"
              >
                Cancel
              </button>
              <button
                type="submit"
                className="px-4 py-2 rounded-lg bg-emerald-500 hover:bg-emerald-400 text-slate-950 text-xs font-bold"
              >
                Save Changes
              </button>
            </div>
          </form>
        </div>
      )}

      {/* Edit Issue Draft Modal */}
      {editingDraft && (
        <div className="fixed inset-0 bg-slate-950/80 backdrop-blur-sm z-50 flex items-center justify-center p-4">
          <form
            onSubmit={handleSaveDraftEdit}
            className="w-full max-w-2xl bg-slate-900 border border-slate-800 rounded-2xl p-6 space-y-4 shadow-2xl"
          >
            <h3 className="text-base font-bold text-white">Edit GitHub Issue Draft</h3>

            <div>
              <label className="block text-xs font-semibold text-slate-400 mb-1">Issue Title</label>
              <input
                type="text"
                value={editingDraft.title}
                onChange={(e) => setEditingDraft({ ...editingDraft, title: e.target.value })}
                className="w-full px-3.5 py-2 rounded-lg bg-slate-950 border border-slate-800 text-white text-xs focus:outline-none focus:border-emerald-500"
              />
            </div>

            <div>
              <label className="block text-xs font-semibold text-slate-400 mb-1">Issue Markdown Body</label>
              <textarea
                value={editingDraft.body}
                onChange={(e) => setEditingDraft({ ...editingDraft, body: e.target.value })}
                rows={8}
                className="w-full px-3.5 py-2 rounded-lg bg-slate-950 border border-slate-800 text-white text-xs font-mono focus:outline-none focus:border-emerald-500"
              />
            </div>

            <div className="flex justify-end space-x-2 pt-2">
              <button
                type="button"
                onClick={() => setEditingDraft(null)}
                className="px-4 py-2 rounded-lg bg-slate-800 text-slate-300 text-xs font-semibold hover:bg-slate-700"
              >
                Cancel
              </button>
              <button
                type="submit"
                className="px-4 py-2 rounded-lg bg-emerald-500 hover:bg-emerald-400 text-slate-950 text-xs font-bold"
              >
                Save Draft
              </button>
            </div>
          </form>
        </div>
      )}
    </div>
  );
};
