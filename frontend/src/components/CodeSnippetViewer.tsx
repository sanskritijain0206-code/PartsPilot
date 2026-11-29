import React from 'react';
import { FileCode, Hash } from 'lucide-react';

interface CodeSnippetViewerProps {
  filePath: string;
  lineNumber?: number;
  lineEnd?: number;
  snippet: string;
  matchedTerms?: string[];
}

export const CodeSnippetViewer: React.FC<CodeSnippetViewerProps> = ({
  filePath,
  lineNumber,
  lineEnd,
  snippet,
  matchedTerms = [],
}) => {
  return (
    <div className="rounded-lg border border-slate-800 bg-slate-900/70 overflow-hidden font-mono text-xs">
      <div className="flex items-center justify-between px-3 py-1.5 bg-slate-800/60 border-b border-slate-800 text-slate-300">
        <div className="flex items-center space-x-1.5 text-slate-200">
          <FileCode className="w-3.5 h-3.5 text-emerald-400" />
          <span className="font-semibold">{filePath}</span>
        </div>
        {lineNumber && (
          <div className="flex items-center space-x-1 text-slate-400">
            <Hash className="w-3 h-3" />
            <span>
              Line {lineNumber}
              {lineEnd && lineEnd !== lineNumber ? `-${lineEnd}` : ''}
            </span>
          </div>
        )}
      </div>
      <div className="p-3 overflow-x-auto text-slate-300 whitespace-pre leading-relaxed bg-slate-950/80">
        {snippet.trim() ? snippet : <span className="text-slate-500 italic">No code snippet available.</span>}
      </div>
    </div>
  );
};
