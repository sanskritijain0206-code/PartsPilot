import React, { useState, useEffect } from 'react';
import {
  ArrowLeft,
  CheckCircle2,
  AlertTriangle,
  XCircle,
  Cpu,
  Zap,
  ShieldCheck,
  Terminal,
  Bookmark,
  Copy,
  Download,
  RefreshCw,
  Sliders,
  FileText,
  AlertOctagon,
  Layers,
  ChevronDown,
  ChevronUp,
} from 'lucide-react';
import { apiService } from '../services/api';
import { ProjectCandidate, ProjectReportResponse } from '../types';

interface ProjectDetailPageProps {
  projectId: string;
  onBack: () => void;
}

export const ProjectDetailPage: React.FC<ProjectDetailPageProps> = ({ projectId, onBack }) => {
  const [project, setProject] = useState<ProjectCandidate | null>(null);
  const [loading, setLoading] = useState<boolean>(true);
  const [activeTab, setActiveTab] = useState<'overview' | 'wiring' | 'compatibility' | 'firmware' | 'sandbox' | 'report'>('overview');

  // Actions state
  const [actionLoading, setActionLoading] = useState<boolean>(false);
  const [reviewerNotes, setReviewerNotes] = useState<string>('');
  const [copyFeedback, setCopyFeedback] = useState<string>('');
  const [report, setReport] = useState<ProjectReportResponse | null>(null);

  const fetchProjectDetails = async () => {
    setLoading(true);
    try {
      const data = await apiService.getProject(projectId);
      setProject(data);
      if (data.reviewer_notes) setReviewerNotes(data.reviewer_notes);
    } catch (err) {
      console.error('Failed to load project details:', err);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchProjectDetails();
  }, [projectId]);

  const handleApprove = async (approved: boolean) => {
    setActionLoading(true);
    try {
      const updated = await apiService.approveProject(projectId, approved, reviewerNotes);
      setProject(updated);
    } catch (err) {
      alert('Failed to record approval decision.');
    } finally {
      setActionLoading(false);
    }
  };

  const handleToggleSave = async () => {
    if (!project) return;
    try {
      const updated = await apiService.saveProject(projectId, !project.is_saved);
      setProject(updated);
    } catch (err) {
      alert('Failed to update bookmark.');
    }
  };

  const handleTriggerBuild = async () => {
    setActionLoading(true);
    try {
      const buildRes = await apiService.buildProject(projectId);
      await fetchProjectDetails();
      setActiveTab('sandbox');
    } catch (err: any) {
      alert(`Build trigger failed: ${err.response?.data?.detail || err.message}`);
    } finally {
      setActionLoading(false);
    }
  };

  const handleRegenerateCode = async () => {
    setActionLoading(true);
    try {
      const updated = await apiService.generateProjectCode(projectId);
      setProject(updated);
    } catch (err) {
      alert('Failed to regenerate code.');
    } finally {
      setActionLoading(false);
    }
  };

  const handleLoadReport = async () => {
    try {
      const rep = await apiService.getProjectReport(projectId);
      setReport(rep);
    } catch (err) {
      console.error('Failed to load report:', err);
    }
  };

  useEffect(() => {
    if (activeTab === 'report' && !report) {
      handleLoadReport();
    }
  }, [activeTab]);

  const copyToClipboard = (text: string, label: string) => {
    navigator.clipboard.writeText(text);
    setCopyFeedback(label);
    setTimeout(() => setCopyFeedback(''), 2000);
  };

  if (loading || !project) {
    return (
      <div className="py-24 text-center">
        <RefreshCw className="w-8 h-8 text-emerald-400 animate-spin mx-auto mb-3" />
        <p className="text-slate-400 text-sm">Loading project verification profile...</p>
      </div>
    );
  }

  const isFeasible = project.feasibility_category === 'VERIFIED_FEASIBLE';
  const isCond = project.feasibility_category === 'CONDITIONALLY_FEASIBLE';

  return (
    <div className="space-y-6 max-w-6xl mx-auto">
      {/* Back button */}
      <button
        onClick={onBack}
        className="flex items-center space-x-2 text-xs font-semibold text-slate-400 hover:text-white transition"
      >
        <ArrowLeft className="w-4 h-4" />
        <span>Back to Project Candidates</span>
      </button>

      {/* Main Header Card */}
      <div className="bg-slate-900 border border-slate-800 rounded-2xl p-6 shadow-xl space-y-4">
        <div className="flex flex-col md:flex-row md:items-start md:justify-between gap-4">
          <div className="space-y-2">
            <div className="flex items-center flex-wrap gap-2">
              <span
                className={`px-3 py-1 rounded-full text-xs font-bold uppercase tracking-wider ${
                  isFeasible
                    ? 'bg-emerald-500/10 text-emerald-400 border border-emerald-500/30'
                    : isCond
                    ? 'bg-amber-500/10 text-amber-400 border border-amber-500/30'
                    : 'bg-rose-500/10 text-rose-400 border border-rose-500/30'
                }`}
              >
                {project.feasibility_category.replace('_', ' ')}
              </span>

              <span className="text-xs px-2.5 py-1 rounded-full bg-slate-800 text-slate-200 font-mono">
                Ranking Score: {project.ranking_score}/100
              </span>

              <span className="text-xs px-2.5 py-1 rounded-full bg-slate-800 text-slate-300 font-mono">
                Target: {project.target_board}
              </span>

              <span className="text-xs px-2.5 py-1 rounded-full bg-slate-800 text-slate-300 font-mono">
                Difficulty: {project.difficulty}
              </span>
            </div>

            <h1 className="text-2xl sm:text-3xl font-extrabold text-white tracking-tight">
              {project.title}
            </h1>
          </div>

          <div className="flex items-center space-x-2.5">
            <button
              onClick={handleToggleSave}
              className={`flex items-center space-x-2 px-3.5 py-2 rounded-xl text-xs font-medium border transition ${
                project.is_saved
                  ? 'bg-cyan-500/10 text-cyan-400 border-cyan-500/30'
                  : 'bg-slate-800 text-slate-300 border-slate-700 hover:text-white'
              }`}
            >
              <Bookmark className="w-4 h-4" />
              <span>{project.is_saved ? 'Saved' : 'Save Project'}</span>
            </button>

            <button
              onClick={handleTriggerBuild}
              disabled={actionLoading}
              className="flex items-center space-x-2 px-4 py-2 rounded-xl text-xs font-semibold bg-emerald-600 hover:bg-emerald-500 text-slate-950 shadow-md shadow-emerald-600/20 transition disabled:opacity-50"
            >
              <Terminal className="w-4 h-4" />
              <span>Sandbox Build</span>
            </button>
          </div>
        </div>

        {/* Human Reviewer Approval Banner */}
        <div
          className={`p-4 rounded-xl border flex flex-col sm:flex-row items-start sm:items-center justify-between gap-4 ${
            project.reviewer_approved
              ? 'bg-emerald-950/20 border-emerald-500/30 text-emerald-300'
              : 'bg-amber-950/20 border-amber-500/30 text-amber-300'
          }`}
        >
          <div className="flex items-center space-x-3">
            <div
              className={`w-9 h-9 rounded-xl flex items-center justify-center ${
                project.reviewer_approved ? 'bg-emerald-500/20 text-emerald-400' : 'bg-amber-500/20 text-amber-400'
              }`}
            >
              <ShieldCheck className="w-5 h-5" />
            </div>
            <div>
              <div className="flex items-center space-x-2">
                <span className="text-xs uppercase font-bold tracking-wider">Reviewer Approval Checkpoint:</span>
                <span className="text-xs font-mono font-bold">
                  {project.reviewer_approved ? 'APPROVED BY REVIEWER' : 'PENDING REVIEWER APPROVAL'}
                </span>
              </div>
              <p className="text-xs text-slate-400">
                {project.reviewer_approved
                  ? `Approved. Notes: "${project.reviewer_notes || 'All safety guidelines verified.'}"`
                  : 'Human-in-the-loop validation is required before finalizing build instructions.'}
              </p>
            </div>
          </div>

          <div className="flex items-center space-x-2 w-full sm:w-auto">
            {!project.reviewer_approved ? (
              <button
                onClick={() => handleApprove(true)}
                disabled={actionLoading}
                className="w-full sm:w-auto px-4 py-1.5 rounded-lg text-xs font-bold bg-emerald-600 hover:bg-emerald-500 text-slate-950 transition"
              >
                Approve Project
              </button>
            ) : (
              <button
                onClick={() => handleApprove(false)}
                disabled={actionLoading}
                className="w-full sm:w-auto px-4 py-1.5 rounded-lg text-xs font-medium text-rose-400 hover:bg-rose-500/10 transition"
              >
                Revoke Approval
              </button>
            )}
          </div>
        </div>
      </div>

      {/* Navigation Tabs */}
      <div className="flex items-center space-x-2 border-b border-slate-800 pb-2 overflow-x-auto text-xs font-medium">
        {[
          { id: 'overview', label: 'Overview & Principle', icon: FileText },
          { id: 'wiring', label: 'Wiring & Pinout Plan', icon: Zap },
          { id: 'compatibility', label: `Compatibility Checks (${project.compatibility_checks.length})`, icon: ShieldCheck },
          { id: 'firmware', label: 'Firmware Code (C++)', icon: Terminal },
          { id: 'sandbox', label: `Docker Build (${project.build_status})`, icon: Cpu },
          { id: 'report', label: 'Technical Report', icon: Download },
        ].map((tab) => {
          const Icon = tab.icon;
          return (
            <button
              key={tab.id}
              onClick={() => setActiveTab(tab.id as any)}
              className={`flex items-center space-x-2 px-3.5 py-2 rounded-xl transition ${
                activeTab === tab.id
                  ? 'bg-slate-800 text-white font-semibold shadow-sm'
                  : 'text-slate-400 hover:text-slate-200 hover:bg-slate-800/40'
              }`}
            >
              <Icon className="w-3.5 h-3.5" />
              <span>{tab.label}</span>
            </button>
          );
        })}
      </div>

      {/* TAB 1: OVERVIEW & PRINCIPLE */}
      {activeTab === 'overview' && (
        <div className="space-y-6">
          <div className="bg-slate-900 border border-slate-800 rounded-2xl p-6 space-y-4">
            <h2 className="text-base font-bold text-white tracking-tight">System Description</h2>
            <p className="text-sm text-slate-300 leading-relaxed">{project.description}</p>

            <h2 className="text-base font-bold text-white tracking-tight pt-3 border-t border-slate-800">
              Working Principle & Physics
            </h2>
            <p className="text-sm text-slate-300 leading-relaxed">{project.working_principle}</p>
          </div>

          {/* Bill of Materials (BOM) Comparison */}
          <div className="bg-slate-900 border border-slate-800 rounded-2xl p-6 space-y-4">
            <h2 className="text-base font-bold text-white tracking-tight">Bill of Materials (BOM) Status</h2>
            <div className="overflow-x-auto">
              <table className="w-full text-xs text-left">
                <thead className="text-slate-400 uppercase bg-slate-950/60 border-b border-slate-800 font-mono">
                  <tr>
                    <th className="py-2.5 px-4">Component Name</th>
                    <th className="py-2.5 px-4">Required Qty</th>
                    <th className="py-2.5 px-4">Inventory Status</th>
                    <th className="py-2.5 px-4">Notes</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-800 text-slate-300">
                  {project.required_components.map((c, i) => {
                    const isMissing = project.missing_components.some(
                      (m) => m.name.toLowerCase() === c.name.toLowerCase()
                    );
                    return (
                      <tr key={i} className="hover:bg-slate-800/30">
                        <td className="py-3 px-4 font-semibold text-white">{c.name}</td>
                        <td className="py-3 px-4 font-mono">{c.quantity}</td>
                        <td className="py-3 px-4">
                          {isMissing ? (
                            <span className="px-2 py-0.5 rounded-full text-xs font-bold uppercase bg-rose-500/10 text-rose-400 border border-rose-500/20">
                              Missing from inventory
                            </span>
                          ) : (
                            <span className="px-2 py-0.5 rounded-full text-xs font-bold uppercase bg-emerald-500/10 text-emerald-400 border border-emerald-500/20">
                              Available
                            </span>
                          )}
                        </td>
                        <td className="py-3 px-4 text-slate-400">{c.notes || '-'}</td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          </div>

          {/* Critical Electrical Precautions */}
          {project.safety_warnings.length > 0 && (
            <div className="bg-amber-950/20 border border-amber-500/30 rounded-2xl p-6 space-y-3">
              <h2 className="text-base font-bold text-amber-400 flex items-center gap-2">
                <AlertOctagon className="w-5 h-5 text-amber-400" />
                Mandatory Electrical Safety Warnings
              </h2>
              <div className="space-y-2">
                {project.safety_warnings.map((warn, i) => (
                  <div key={i} className="flex items-start gap-2.5 text-xs text-amber-300 leading-relaxed">
                    <span className="font-mono text-amber-500 mt-0.5">[{i + 1}]</span>
                    <span>{warn}</span>
                  </div>
                ))}
              </div>
            </div>
          )}
        </div>
      )}

      {/* TAB 2: WIRING PLAN */}
      {activeTab === 'wiring' && (
        <div className="space-y-6">
          <div className="bg-slate-900 border border-slate-800 rounded-2xl p-6 space-y-4">
            <div className="flex items-center justify-between">
              <div>
                <h2 className="text-base font-bold text-white tracking-tight">Verified Hardware Wiring Plan</h2>
                <p className="text-xs text-slate-400">
                  Exact pin-to-pin mapping verified collision-free for {project.target_board}.
                </p>
              </div>
              <button
                onClick={() => copyToClipboard(JSON.stringify(project.wiring_plan, null, 2), 'wiring')}
                className="flex items-center space-x-1.5 px-3 py-1.5 rounded-lg bg-slate-800 hover:bg-slate-700 text-xs font-medium text-slate-200 transition"
              >
                <Copy className="w-3.5 h-3.5" />
                <span>{copyFeedback === 'wiring' ? 'Copied JSON!' : 'Copy Plan'}</span>
              </button>
            </div>

            <div className="overflow-x-auto">
              <table className="w-full text-xs text-left">
                <thead className="text-slate-400 uppercase bg-slate-950/60 border-b border-slate-800 font-mono">
                  <tr>
                    <th className="py-2.5 px-4">Component</th>
                    <th className="py-2.5 px-4">Component Pin</th>
                    <th className="py-2.5 px-4">Board Pin ({project.target_board})</th>
                    <th className="py-2.5 px-4">Wire Type</th>
                    <th className="py-2.5 px-4">Electrical Safety Note</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-800 text-slate-300">
                  {project.wiring_plan.map((w, idx) => (
                    <tr key={idx} className="hover:bg-slate-800/30">
                      <td className="py-3 px-4 font-semibold text-white">{w.component}</td>
                      <td className="py-3 px-4 font-mono text-cyan-400">{w.component_pin}</td>
                      <td className="py-3 px-4 font-mono font-bold text-emerald-400">{w.board_pin}</td>
                      <td className="py-3 px-4 text-slate-400">{w.wire_type}</td>
                      <td className="py-3 px-4 text-slate-300">
                        {w.electrical_note ? (
                          <span className="text-amber-300 font-medium">{w.electrical_note}</span>
                        ) : (
                          <span className="text-slate-500">Standard connection</span>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        </div>
      )}

      {/* TAB 3: COMPATIBILITY CHECKS */}
      {activeTab === 'compatibility' && (
        <div className="space-y-4">
          <div className="flex items-center justify-between text-xs text-slate-400 px-1">
            <span>Deterministic checks run against {project.target_board} electrical specifications:</span>
          </div>

          <div className="space-y-3">
            {project.compatibility_checks.map((chk, i) => {
              const isPass = chk.result === 'PASS';
              const isWarn = chk.result === 'WARNING';
              const isFail = chk.result === 'FAIL';
              return (
                <div
                  key={i}
                  className={`bg-slate-900 border rounded-2xl p-5 space-y-3 shadow-lg ${
                    isPass
                      ? 'border-slate-800'
                      : isWarn
                      ? 'border-amber-500/40 bg-amber-950/10'
                      : 'border-rose-500/40 bg-rose-950/10'
                  }`}
                >
                  <div className="flex items-start justify-between gap-3">
                    <div className="flex items-center space-x-2.5">
                      {isPass ? (
                        <CheckCircle2 className="w-5 h-5 text-emerald-400 flex-shrink-0" />
                      ) : isWarn ? (
                        <AlertTriangle className="w-5 h-5 text-amber-400 flex-shrink-0" />
                      ) : (
                        <XCircle className="w-5 h-5 text-rose-400 flex-shrink-0" />
                      )}
                      <div>
                        <div className="flex items-center space-x-2">
                          <span className="text-xs px-2 py-0.5 rounded font-mono font-bold bg-slate-800 text-slate-300">
                            {chk.check_category}
                          </span>
                          <h3 className="text-sm font-bold text-white">{chk.check_name}</h3>
                        </div>
                      </div>
                    </div>

                    <span
                      className={`text-xs px-2.5 py-0.5 rounded-full font-bold uppercase font-mono ${
                        isPass
                          ? 'bg-emerald-500/10 text-emerald-400'
                          : isWarn
                          ? 'bg-amber-500/10 text-amber-400'
                          : 'bg-rose-500/10 text-rose-400'
                      }`}
                    >
                      {chk.result} ({chk.severity})
                    </span>
                  </div>

                  <p className="text-xs text-slate-300 leading-relaxed pl-7">{chk.explanation}</p>

                  <div className="pl-7 text-xs text-slate-400 font-mono bg-slate-950/40 p-2.5 rounded-xl border border-slate-800/80">
                    <span className="text-slate-500 font-sans font-semibold">Evidence:</span> {chk.evidence}
                  </div>

                  {chk.required_correction && (
                    <div className="pl-7 text-xs text-cyan-300">
                      <span className="font-semibold text-cyan-400">Required Correction:</span> {chk.required_correction}
                    </div>
                  )}
                </div>
              );
            })}
          </div>
        </div>
      )}

      {/* TAB 4: FIRMWARE CODE */}
      {activeTab === 'firmware' && (
        <div className="bg-slate-900 border border-slate-800 rounded-2xl p-6 space-y-4">
          <div className="flex items-center justify-between">
            <div>
              <h2 className="text-base font-bold text-white tracking-tight">Auto-Generated Arduino C++ Firmware</h2>
              <p className="text-xs text-slate-400">
                Tailored specifically to match the verified pin assignments and safety timers.
              </p>
            </div>
            <div className="flex items-center space-x-2">
              <button
                onClick={handleRegenerateCode}
                disabled={actionLoading}
                className="px-3 py-1.5 rounded-lg bg-slate-800 hover:bg-slate-700 text-xs font-medium text-slate-200 transition"
              >
                Regenerate Code
              </button>
              <button
                onClick={() => copyToClipboard(project.generated_code || '', 'code')}
                className="flex items-center space-x-1.5 px-3 py-1.5 rounded-lg bg-emerald-600 hover:bg-emerald-500 text-xs font-bold text-slate-950 transition"
              >
                <Copy className="w-3.5 h-3.5" />
                <span>{copyFeedback === 'code' ? 'Copied to Clipboard!' : 'Copy Sketch'}</span>
              </button>
            </div>
          </div>

          <pre className="bg-slate-950 border border-slate-800 rounded-xl p-4 font-mono text-xs text-emerald-300 overflow-x-auto leading-relaxed max-h-[550px]">
            {project.generated_code || '// No code generated'}
          </pre>
        </div>
      )}

      {/* TAB 5: SANDBOX BUILD & LOGS */}
      {activeTab === 'sandbox' && (
        <div className="bg-slate-900 border border-slate-800 rounded-2xl p-6 space-y-4">
          <div className="flex items-center justify-between">
            <div>
              <div className="flex items-center space-x-2">
                <h2 className="text-base font-bold text-white tracking-tight">Docker Sandbox Compilation</h2>
                <span
                  className={`text-xs px-2.5 py-0.5 rounded-full font-mono font-bold ${
                    project.build_status === 'SUCCESS'
                      ? 'bg-emerald-500/10 text-emerald-400 border border-emerald-500/20'
                      : 'bg-rose-500/10 text-rose-400 border border-rose-500/20'
                  }`}
                >
                  {project.build_status}
                </span>
              </div>
              <p className="text-xs text-slate-400 mt-1">
                Image: <code>partspilot-runner-embedded:latest</code> | Repair attempts: {project.repair_attempts}
              </p>
            </div>

            <button
              onClick={handleTriggerBuild}
              disabled={actionLoading}
              className="flex items-center space-x-1.5 px-4 py-2 rounded-xl bg-emerald-600 hover:bg-emerald-500 text-xs font-bold text-slate-950 transition"
            >
              <RefreshCw className={`w-3.5 h-3.5 ${actionLoading ? 'animate-spin' : ''}`} />
              <span>Re-compile Inside Docker</span>
            </button>
          </div>

          {/* Repair History if retries occurred */}
          {project.repair_history && project.repair_history.length > 0 && (
            <div className="bg-slate-950 border border-slate-800 rounded-xl p-4 space-y-2 text-xs">
              <h3 className="font-semibold text-slate-200">Bounded Repair Loop History:</h3>
              {project.repair_history.map((rep, idx) => (
                <div key={idx} className="flex items-start space-x-2 text-slate-400">
                  <span className="font-mono text-cyan-400">Attempt {rep.attempt}:</span>
                  <span>{rep.fix_description || rep.note || rep.action}</span>
                </div>
              ))}
            </div>
          )}

          {/* Terminal View */}
          <div className="space-y-2">
            <span className="text-xs font-mono text-slate-400">Sandbox Output Log:</span>
            <div className="bg-slate-950 border border-slate-800 rounded-xl p-4 font-mono text-xs text-slate-300 max-h-80 overflow-y-auto leading-relaxed">
              {project.build_stdout && <div className="text-slate-200 whitespace-pre-wrap">{project.build_stdout}</div>}
              {project.build_stderr && <div className="text-rose-400 whitespace-pre-wrap mt-2">{project.build_stderr}</div>}
              {!project.build_stdout && !project.build_stderr && (
                <span className="text-slate-600">No logs captured yet. Click 'Re-compile Inside Docker' to test.</span>
              )}
            </div>
          </div>
        </div>
      )}

      {/* TAB 6: TECHNICAL REPORT */}
      {activeTab === 'report' && (
        <div className="bg-slate-900 border border-slate-800 rounded-2xl p-6 space-y-4">
          <div className="flex items-center justify-between">
            <h2 className="text-base font-bold text-white tracking-tight">Complete Technical Report</h2>
            <button
              onClick={() => copyToClipboard(report?.markdown_report || '', 'report')}
              className="flex items-center space-x-1.5 px-3 py-1.5 rounded-lg bg-emerald-600 hover:bg-emerald-500 text-xs font-bold text-slate-950 transition"
            >
              <Copy className="w-3.5 h-3.5" />
              <span>{copyFeedback === 'report' ? 'Copied Markdown!' : 'Copy Report'}</span>
            </button>
          </div>

          <pre className="bg-slate-950 border border-slate-800 rounded-xl p-4 font-mono text-xs text-slate-300 overflow-x-auto whitespace-pre-wrap max-h-[600px] leading-relaxed">
            {report?.markdown_report || 'Loading report...'}
          </pre>
        </div>
      )}
    </div>
  );
};
