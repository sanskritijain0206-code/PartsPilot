import React, { useState } from 'react';
import { Play, Sparkles, FolderGit2, ShieldAlert, Cpu, CheckCircle } from 'lucide-react';
import { apiService } from '../services/api';

interface NewReviewPageProps {
  onNavigate: (tab: string, reviewId?: string) => void;
}

export const NewReviewPage: React.FC<NewReviewPageProps> = ({ onNavigate }) => {
  const [repoUrl, setRepoUrl] = useState('');
  const [commitSha, setCommitSha] = useState('');
  const [runSandbox, setRunSandbox] = useState(true);
  const [llmProvider, setLlmProvider] = useState('mock');
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const PRESETS = [
    {
      title: 'Valid Python Project',
      path: '/Users/sanskritijain/Desktop/PartsPilot/sample_projects/good_python_project',
      description: 'Calculator module with passing pytest suites and 100% verified README claims.',
      tag: 'Python',
      expected: 'PASS',
    },
    {
      title: 'Hardware BOM Pin Mismatch',
      path: '/Users/sanskritijain/Desktop/PartsPilot/sample_projects/bad_bom_arduino_project',
      description: 'PlatformIO firmware with servo pin conflict (BOM Pin 5 vs Code Pin 9).',
      tag: 'PlatformIO',
      expected: 'FAIL',
    },
    {
      title: 'Unimplemented Claims Project',
      path: '/Users/sanskritijain/Desktop/PartsPilot/sample_projects/unimplemented_claims_project',
      description: 'Claims rate limiter and AES-256 encryption but code only contains TODO stubs.',
      tag: 'Python',
      expected: 'FAIL',
    },
    {
      title: 'Insufficient Evidence Project',
      path: '/Users/sanskritijain/Desktop/PartsPilot/sample_projects/insufficient_evidence_project',
      description: 'Exaggerated 10k TPS / SOC2 claims without code implementation or evidence.',
      tag: 'Python',
      expected: 'NEEDS_REVISION',
    },
    {
      title: 'Node.js Math Toolkit',
      path: '/Users/sanskritijain/Desktop/PartsPilot/sample_projects/sample_node_project',
      description: 'JavaScript toolkit with package.json and passing node test assertions.',
      tag: 'Node.js',
      expected: 'PASS',
    },
  ];

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!repoUrl.trim()) {
      setError('Please provide a GitHub repository URL or a sample project path.');
      return;
    }

    try {
      setIsSubmitting(true);
      setError(null);

      // 1. Create review entry
      const review = await apiService.createReview({
        repo_url: repoUrl.trim(),
        commit_sha: commitSha.trim() || undefined,
      });

      // 2. Start agent review immediately
      await apiService.startReview(review.id, {
        run_sandbox: runSandbox,
        llm_provider: llmProvider,
      });

      // 3. Navigate to the review workspace
      onNavigate('detail', review.id);
    } catch (err: any) {
      console.error('Failed to submit review:', err);
      setError(err?.response?.data?.detail || err.message || 'Failed to initialize review.');
      setIsSubmitting(false);
    }
  };

  return (
    <div className="max-w-4xl mx-auto px-4 py-8 space-y-8">
      <div>
        <h1 className="text-2xl font-bold text-white">Submit Repository for AI Review</h1>
        <p className="mt-1 text-sm text-slate-400">
          Provide a public or private GitHub repository URL, or pick from pre-configured benchmark projects to test automated verification.
        </p>
      </div>

      {error && (
        <div className="p-4 rounded-xl bg-rose-500/10 border border-rose-500/30 text-rose-300 text-sm flex items-center space-x-2">
          <ShieldAlert className="w-5 h-5 flex-shrink-0 text-rose-400" />
          <span>{error}</span>
        </div>
      )}

      {/* Submission Form */}
      <form onSubmit={handleSubmit} className="p-6 rounded-2xl bg-slate-900/60 border border-slate-800 space-y-6 shadow-xl">
        <div>
          <label className="block text-xs font-semibold text-slate-300 uppercase tracking-wider mb-2">
            GitHub Repository URL or Path
          </label>
          <div className="relative">
            <input
              type="text"
              value={repoUrl}
              onChange={(e) => setRepoUrl(e.target.value)}
              placeholder="https://github.com/owner/repository"
              className="w-full px-4 py-3 rounded-xl bg-slate-950 border border-slate-800 text-white placeholder-slate-500 focus:outline-none focus:border-emerald-500 text-sm font-mono"
            />
          </div>
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
          <div>
            <label className="block text-xs font-semibold text-slate-300 uppercase tracking-wider mb-2">
              Commit SHA (Optional)
            </label>
            <input
              type="text"
              value={commitSha}
              onChange={(e) => setCommitSha(e.target.value)}
              placeholder="e.g. main or 7a4b8f"
              className="w-full px-4 py-2.5 rounded-xl bg-slate-950 border border-slate-800 text-white placeholder-slate-500 focus:outline-none focus:border-emerald-500 text-sm font-mono"
            />
          </div>

          <div>
            <label className="block text-xs font-semibold text-slate-300 uppercase tracking-wider mb-2">
              LLM Reasoning Engine
            </label>
            <select
              value={llmProvider}
              onChange={(e) => setLlmProvider(e.target.value)}
              className="w-full px-4 py-2.5 rounded-xl bg-slate-950 border border-slate-800 text-white focus:outline-none focus:border-emerald-500 text-sm font-medium"
            >
              <option value="mock">Deterministic Rule-Based Mock (Offline & Fast)</option>
              <option value="gemini">Google Gemini (Gemini 2.5)</option>
              <option value="openai">OpenAI (GPT-4o)</option>
              <option value="anthropic">Anthropic (Claude 3.5 Sonnet)</option>
            </select>
          </div>
        </div>

        {/* Options */}
        <div className="flex items-center space-x-3 p-4 rounded-xl bg-slate-950/60 border border-slate-800/80">
          <input
            type="checkbox"
            id="runSandbox"
            checked={runSandbox}
            onChange={(e) => setRunSandbox(e.target.checked)}
            className="w-4 h-4 rounded text-emerald-500 bg-slate-900 border-slate-700 focus:ring-emerald-500 focus:ring-offset-slate-950"
          />
          <label htmlFor="runSandbox" className="text-sm text-slate-200 select-none cursor-pointer flex items-center space-x-2">
            <Cpu className="w-4 h-4 text-emerald-400" />
            <span>Execute build and test stages inside isolated Docker sandbox</span>
          </label>
        </div>

        <button
          type="submit"
          disabled={isSubmitting}
          className="w-full py-3 px-4 rounded-xl font-semibold bg-emerald-500 hover:bg-emerald-400 text-slate-950 shadow-lg shadow-emerald-500/20 transition flex items-center justify-center space-x-2 disabled:opacity-50"
        >
          {isSubmitting ? (
            <span>Initiating LangGraph Workflow...</span>
          ) : (
            <>
              <Play className="w-4 h-4 fill-slate-950" />
              <span>Launch Multi-Agent Review</span>
            </>
          )}
        </button>
      </form>

      {/* Benchmark Presets Section */}
      <div>
        <div className="flex items-center space-x-2 mb-4">
          <Sparkles className="w-4 h-4 text-emerald-400" />
          <h2 className="text-sm font-semibold uppercase tracking-wider text-slate-300">
            Quick 1-Click Benchmark Projects
          </h2>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          {PRESETS.map((preset, idx) => (
            <div
              key={idx}
              onClick={() => {
                setRepoUrl(preset.path);
              }}
              className="p-4 rounded-xl border border-slate-800 bg-slate-900/40 hover:bg-slate-800/40 hover:border-slate-700 cursor-pointer transition flex flex-col justify-between"
            >
              <div>
                <div className="flex items-center justify-between mb-2">
                  <span className="font-semibold text-white text-sm">{preset.title}</span>
                  <div className="flex items-center space-x-1.5">
                    <span className="text-[10px] font-mono px-2 py-0.5 rounded bg-slate-800 text-slate-300">
                      {preset.tag}
                    </span>
                    <span
                      className={`text-[10px] font-mono px-2 py-0.5 rounded font-bold ${
                        preset.expected === 'PASS'
                          ? 'bg-emerald-500/10 text-emerald-400'
                          : preset.expected === 'FAIL'
                          ? 'bg-rose-500/10 text-rose-400'
                          : 'bg-amber-500/10 text-amber-300'
                      }`}
                    >
                      Exp: {preset.expected}
                    </span>
                  </div>
                </div>
                <p className="text-xs text-slate-400 leading-relaxed">{preset.description}</p>
              </div>

              <div className="mt-3 pt-3 border-t border-slate-800/60 flex items-center justify-between text-xs text-slate-500 font-mono">
                <span className="truncate max-w-[200px]">{preset.path.split('/').pop()}</span>
                <span className="text-emerald-400 font-sans font-semibold">Load Preset →</span>
              </div>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
};
