import React from 'react';
import { CheckCircle2, Clock, PlayCircle, XCircle } from 'lucide-react';

interface ProgressBarProps {
  currentStage: string;
  completedStages: string[];
  percentComplete: number;
  latestMessage: string;
  status: string;
}

const STAGES = [
  { key: 'repo_analyzer', label: '1. Repo Analyzer' },
  { key: 'claim_extractor', label: '2. Claims' },
  { key: 'evidence_analyzer', label: '3. Evidence' },
  { key: 'build_test_agent', label: '4. Sandbox Execution' },
  { key: 'bom_verifier', label: '5. BOM Verification' },
  { key: 'review_coordinator', label: '6. Review & Verdict' },
  { key: 'issue_drafter', label: '7. Issue Drafter' },
];

export const ProgressBar: React.FC<ProgressBarProps> = ({
  currentStage,
  completedStages,
  percentComplete,
  latestMessage,
  status,
}) => {
  const isFailed = status === 'FAILED';
  const isDone = percentComplete === 100 || status === 'AWAITING_REVIEWER' || status === 'APPROVED';

  return (
    <div className="bg-slate-900/60 border border-slate-800 rounded-xl p-4 shadow-lg">
      <div className="flex items-center justify-between mb-3">
        <div className="flex items-center space-x-2">
          <span className="text-xs font-semibold uppercase tracking-wider text-slate-400">
            LangGraph Multi-Agent Pipeline
          </span>
          <span className="text-xs px-2 py-0.5 rounded-full bg-slate-800 text-slate-300 font-mono">
            {percentComplete}%
          </span>
        </div>
        <div className="text-xs font-medium text-slate-300 italic">{latestMessage}</div>
      </div>

      {/* Progress Line */}
      <div className="w-full bg-slate-800 h-2 rounded-full overflow-hidden mb-4">
        <div
          className={`h-full transition-all duration-500 rounded-full ${
            isFailed
              ? 'bg-rose-500'
              : isDone
              ? 'bg-emerald-500'
              : 'bg-gradient-to-r from-emerald-500 to-teal-400 animate-pulse'
          }`}
          style={{ width: `${Math.max(5, percentComplete)}%` }}
        ></div>
      </div>

      {/* Stage Nodes */}
      <div className="grid grid-cols-2 sm:grid-cols-4 md:grid-cols-7 gap-2">
        {STAGES.map((s, idx) => {
          const isCompleted = completedStages.includes(s.key) || isDone;
          const isCurrent = currentStage === s.key && !isDone && !isFailed;

          return (
            <div
              key={s.key}
              className={`flex flex-col p-2 rounded-lg border text-xs transition ${
                isCompleted
                  ? 'border-emerald-500/30 bg-emerald-500/5 text-emerald-300'
                  : isCurrent
                  ? 'border-teal-400 bg-teal-500/10 text-white shadow-sm shadow-teal-500/20'
                  : 'border-slate-800/80 bg-slate-950/40 text-slate-500'
              }`}
            >
              <div className="flex items-center justify-between mb-1">
                <span className="font-mono text-[10px] text-slate-400">Node {idx + 1}</span>
                {isCompleted ? (
                  <CheckCircle2 className="w-3.5 h-3.5 text-emerald-400" />
                ) : isCurrent ? (
                  <PlayCircle className="w-3.5 h-3.5 text-teal-400 animate-spin" />
                ) : (
                  <Clock className="w-3 h-3 text-slate-600" />
                )}
              </div>
              <span className="font-semibold truncate">{s.label.split('. ')[1]}</span>
            </div>
          );
        })}
      </div>
    </div>
  );
};
