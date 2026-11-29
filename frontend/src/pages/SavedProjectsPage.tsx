import React, { useState, useEffect } from 'react';
import { Bookmark, Cpu, ChevronRight, RefreshCw, CheckCircle2 } from 'lucide-react';
import { apiService } from '../services/api';
import { ProjectCandidate } from '../types';

interface SavedProjectsPageProps {
  onNavigate: (tab: string, id?: string) => void;
}

export const SavedProjectsPage: React.FC<SavedProjectsPageProps> = ({ onNavigate }) => {
  const [projects, setProjects] = useState<ProjectCandidate[]>([]);
  const [loading, setLoading] = useState<boolean>(true);

  const fetchSaved = async () => {
    setLoading(true);
    try {
      const data = await apiService.listProjects({ is_saved: true });
      setProjects(data);
    } catch (err) {
      console.error('Failed to load saved projects:', err);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchSaved();
  }, []);

  return (
    <div className="space-y-6">
      <div className="bg-slate-900 border border-slate-800 rounded-2xl p-6 shadow-xl flex items-center justify-between">
        <div className="flex items-center space-x-3">
          <div className="p-2.5 rounded-xl bg-cyan-500/10 text-cyan-400 border border-cyan-500/20">
            <Bookmark className="w-6 h-6" />
          </div>
          <div>
            <h1 className="text-2xl font-bold text-white tracking-tight">Saved & Approved Projects</h1>
            <p className="text-sm text-slate-400">
              Your bookmarked hardware projects and verified build instructions.
            </p>
          </div>
        </div>
      </div>

      {loading ? (
        <div className="py-20 text-center">
          <RefreshCw className="w-8 h-8 text-cyan-400 animate-spin mx-auto mb-3" />
          <p className="text-slate-400 text-sm">Loading saved projects...</p>
        </div>
      ) : projects.length === 0 ? (
        <div className="bg-slate-900/40 border border-slate-800 border-dashed rounded-2xl p-12 text-center">
          <Bookmark className="w-12 h-12 text-slate-600 mx-auto mb-3" />
          <h3 className="text-base font-semibold text-white mb-1">No Saved Projects</h3>
          <p className="text-sm text-slate-400 max-w-md mx-auto mb-5">
            When browsing discovered projects, click the bookmark icon to save them here for quick access.
          </p>
          <button
            onClick={() => onNavigate('discover')}
            className="px-4 py-2 rounded-xl text-sm font-semibold bg-cyan-600 hover:bg-cyan-500 text-slate-950 transition"
          >
            Explore Projects
          </button>
        </div>
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          {projects.map((p) => (
            <div
              key={p.id}
              onClick={() => onNavigate('project-detail', p.id)}
              className="bg-slate-900 border border-slate-800 hover:border-cyan-500/40 rounded-2xl p-5 cursor-pointer transition shadow-lg flex flex-col justify-between"
            >
              <div>
                <div className="flex items-center justify-between gap-2 mb-2">
                  <span className="text-xs px-2.5 py-0.5 rounded-full font-mono bg-cyan-500/10 text-cyan-400 border border-cyan-500/20">
                    {p.feasibility_category.replace('_', ' ')}
                  </span>
                  {p.reviewer_approved && (
                    <span className="flex items-center gap-1 text-xs text-emerald-400 font-medium">
                      <CheckCircle2 className="w-3.5 h-3.5" />
                      Approved
                    </span>
                  )}
                </div>

                <h3 className="text-base font-bold text-white mb-1 tracking-tight">{p.title}</h3>
                <p className="text-xs text-slate-300 line-clamp-2 mb-3">{p.description}</p>
              </div>

              <div className="pt-3 border-t border-slate-800 flex items-center justify-between text-xs text-slate-400">
                <span className="flex items-center gap-1">
                  <Cpu className="w-3.5 h-3.5" /> {p.target_board}
                </span>
                <span className="flex items-center gap-1 text-cyan-400 font-medium">
                  Open Build Plan <ChevronRight className="w-4 h-4" />
                </span>
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
};
