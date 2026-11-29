import React, { useState } from 'react';
import { Terminal, Copy, Check, AlertCircle } from 'lucide-react';

interface TerminalViewerProps {
  title?: string;
  stdout: string;
  stderr?: string;
  exitCode?: number | null;
  durationMs?: number | null;
  isEnvFailure?: boolean;
}

export const TerminalViewer: React.FC<TerminalViewerProps> = ({
  title = 'Sandbox Execution Output',
  stdout,
  stderr,
  exitCode,
  durationMs,
  isEnvFailure,
}) => {
  const [activeTab, setActiveTab] = useState<'stdout' | 'stderr'>('stdout');
  const [copied, setCopied] = useState(false);

  const currentContent = activeTab === 'stdout' ? stdout : stderr || '';

  const handleCopy = () => {
    navigator.clipboard.writeText(currentContent);
    setCopied(true);
    setTimeout(() => setCopied(false), 2000);
  };

  return (
    <div className="rounded-xl border border-slate-800 bg-slate-950 overflow-hidden shadow-2xl">
      {/* Terminal Title Bar */}
      <div className="flex items-center justify-between px-4 py-3 bg-slate-900/90 border-b border-slate-800">
        <div className="flex items-center space-x-3">
          <div className="flex space-x-1.5">
            <div className="w-3 h-3 rounded-full bg-rose-500/80"></div>
            <div className="w-3 h-3 rounded-full bg-amber-500/80"></div>
            <div className="w-3 h-3 rounded-full bg-emerald-500/80"></div>
          </div>
          <div className="flex items-center space-x-2 text-xs font-mono text-slate-300">
            <Terminal className="w-3.5 h-3.5 text-slate-400" />
            <span className="font-semibold">{title}</span>
          </div>
        </div>

        <div className="flex items-center space-x-3">
          {/* Exit Code & Duration Badges */}
          {exitCode !== undefined && exitCode !== null && (
            <span
              className={`px-2 py-0.5 text-xs font-mono rounded ${
                exitCode === 0
                  ? 'bg-emerald-500/10 text-emerald-400 border border-emerald-500/20'
                  : 'bg-rose-500/10 text-rose-400 border border-rose-500/20'
              }`}
            >
              exit: {exitCode}
            </span>
          )}

          {durationMs !== undefined && durationMs !== null && (
            <span className="text-xs font-mono text-slate-400">{durationMs}ms</span>
          )}

          {isEnvFailure && (
            <span className="flex items-center space-x-1 px-2 py-0.5 text-xs rounded bg-amber-500/10 text-amber-300 border border-amber-500/30">
              <AlertCircle className="w-3 h-3" />
              <span>ENV FAILURE</span>
            </span>
          )}

          {/* Copy Button */}
          <button
            onClick={handleCopy}
            className="p-1 rounded text-slate-400 hover:text-slate-200 hover:bg-slate-800 transition"
            title="Copy terminal output"
          >
            {copied ? <Check className="w-4 h-4 text-emerald-400" /> : <Copy className="w-4 h-4" />}
          </button>
        </div>
      </div>

      {/* Stdout / Stderr Tabs */}
      <div className="flex border-b border-slate-800 bg-slate-900/40 text-xs font-mono">
        <button
          onClick={() => setActiveTab('stdout')}
          className={`px-4 py-2 border-b-2 transition ${
            activeTab === 'stdout'
              ? 'border-emerald-500 text-emerald-400 bg-slate-900/60 font-semibold'
              : 'border-transparent text-slate-400 hover:text-slate-200'
          }`}
        >
          STDOUT {stdout ? `(${stdout.split('\n').length} lines)` : '(empty)'}
        </button>
        <button
          onClick={() => setActiveTab('stderr')}
          className={`px-4 py-2 border-b-2 transition ${
            activeTab === 'stderr'
              ? 'border-rose-500 text-rose-400 bg-slate-900/60 font-semibold'
              : 'border-transparent text-slate-400 hover:text-slate-200'
          }`}
        >
          STDERR {stderr ? `(${stderr.split('\n').length} lines)` : '(clean)'}
        </button>
      </div>

      {/* Terminal Content Body */}
      <div className="p-4 overflow-x-auto max-h-96 font-mono text-xs leading-relaxed text-slate-200 whitespace-pre">
        {currentContent.trim() ? (
          currentContent
        ) : (
          <span className="text-slate-500 italic">No output recorded.</span>
        )}
      </div>
    </div>
  );
};
