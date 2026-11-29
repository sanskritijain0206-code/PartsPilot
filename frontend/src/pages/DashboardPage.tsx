import React, { useEffect, useState } from 'react';
import {
  Layers,
  Sparkles,
  ShoppingBag,
  Cpu,
  CheckCircle2,
  AlertTriangle,
  ArrowRight,
  PlusCircle,
  Upload,
  History,
  Zap,
} from 'lucide-react';
import { apiService } from '../services/api';
import { InventoryItem, ProjectCandidate } from '../types';

interface DashboardPageProps {
  onNavigate: (tab: string, id?: string) => void;
}

export const DashboardPage: React.FC<DashboardPageProps> = ({ onNavigate }) => {
  const [inventory, setInventory] = useState<InventoryItem[]>([]);
  const [projects, setProjects] = useState<ProjectCandidate[]>([]);
  const [loading, setLoading] = useState<boolean>(true);

  useEffect(() => {
    loadData();
  }, []);

  const loadData = async () => {
    try {
      setLoading(true);
      const [invData, projData] = await Promise.all([
        apiService.getInventory().catch(() => []),
        apiService.listProjects().catch(() => []),
      ]);
      setInventory(invData);
      setProjects(projData);
    } catch (err) {
      console.error('Failed to load dashboard data:', err);
    } finally {
      setLoading(false);
    }
  };

  const mcuCount = inventory.filter((i) => i.category === 'microcontroller').length;
  const feasibleProjects = projects.filter(
    (p) => !p.is_one_part_away && (p.feasibility_category === 'VERIFIED_FEASIBLE' || p.feasibility_category === 'CONDITIONALLY_FEASIBLE')
  );
  const onePartAwayProjects = projects.filter((p) => p.is_one_part_away);

  return (
    <div className="space-y-8 max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-4">
      {/* Hero Welcome */}
      <div className="flex flex-col md:flex-row md:items-center justify-between gap-6 p-8 rounded-3xl bg-gradient-to-r from-slate-900 via-slate-900 to-cyan-950/40 border border-slate-800 shadow-2xl">
        <div className="space-y-2">
          <div className="flex items-center space-x-2 text-cyan-400 text-xs font-semibold uppercase tracking-wider">
            <Cpu className="w-4 h-4" />
            <span>Autonomous Hardware Discovery & Verification</span>
          </div>
          <h1 className="text-3xl sm:text-4xl font-extrabold text-white tracking-tight">
            Turn Your Electronic Components Into Buildable Projects
          </h1>
          <p className="text-sm text-slate-300 max-w-2xl leading-relaxed">
            Tell PartsPilot what components you already own. Our 7-Agent AI core analyzes your inventory, verifies pin
            and electrical compatibility deterministically, authors Arduino firmware, and tests compilation in Docker sandboxes.
          </p>
          <p className="text-xs text-slate-500 font-mono">
            Developed by Team Loop Lab · Sanskriti Jain & Bikash Jha
          </p>
        </div>

        <div className="flex flex-col sm:flex-row gap-3">
          <button
            onClick={() => onNavigate('inventory')}
            className="flex items-center justify-center space-x-2 px-5 py-3 rounded-xl text-sm font-semibold bg-cyan-600 hover:bg-cyan-500 text-slate-950 shadow-lg shadow-cyan-600/20 transition"
          >
            <Layers className="w-4 h-4" />
            <span>Manage Inventory ({inventory.length})</span>
          </button>

          <button
            onClick={() => onNavigate('discover')}
            className="flex items-center justify-center space-x-2 px-5 py-3 rounded-xl text-sm font-semibold bg-emerald-600 hover:bg-emerald-500 text-slate-950 shadow-lg shadow-emerald-600/20 transition"
          >
            <Sparkles className="w-4 h-4" />
            <span>Discover Projects</span>
          </button>
        </div>
      </div>

      {/* Metrics Row */}
      <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
        <div
          onClick={() => onNavigate('inventory')}
          className="bg-slate-900 border border-slate-800 hover:border-cyan-500/40 rounded-2xl p-5 cursor-pointer transition shadow-lg"
        >
          <div className="flex items-center justify-between text-slate-400 mb-2">
            <span className="text-xs font-medium">Inventory Parts</span>
            <Layers className="w-4 h-4 text-cyan-400" />
          </div>
          <div className="text-2xl font-bold text-white font-mono">{inventory.length}</div>
          <p className="text-xs text-slate-500 mt-1">Components in stock</p>
        </div>

        <div className="bg-slate-900 border border-slate-800 rounded-2xl p-5 shadow-lg">
          <div className="flex items-center justify-between text-slate-400 mb-2">
            <span className="text-xs font-medium">Microcontrollers</span>
            <Cpu className="w-4 h-4 text-purple-400" />
          </div>
          <div className="text-2xl font-bold text-purple-400 font-mono">{mcuCount}</div>
          <p className="text-xs text-slate-500 mt-1">Available dev boards</p>
        </div>

        <div
          onClick={() => onNavigate('discover')}
          className="bg-slate-900 border border-slate-800 hover:border-emerald-500/40 rounded-2xl p-5 cursor-pointer transition shadow-lg"
        >
          <div className="flex items-center justify-between text-slate-400 mb-2">
            <span className="text-xs font-medium">Buildable Projects</span>
            <CheckCircle2 className="w-4 h-4 text-emerald-400" />
          </div>
          <div className="text-2xl font-bold text-emerald-400 font-mono">{feasibleProjects.length}</div>
          <p className="text-xs text-slate-500 mt-1">Verified compatible</p>
        </div>

        <div
          onClick={() => onNavigate('discover')}
          className="bg-slate-900 border border-slate-800 hover:border-amber-500/40 rounded-2xl p-5 cursor-pointer transition shadow-lg"
        >
          <div className="flex items-center justify-between text-slate-400 mb-2">
            <span className="text-xs font-medium">One-Part-Away</span>
            <ShoppingBag className="w-4 h-4 text-amber-400" />
          </div>
          <div className="text-2xl font-bold text-amber-400 font-mono">{onePartAwayProjects.length}</div>
          <p className="text-xs text-slate-500 mt-1">Needs 1 more part</p>
        </div>
      </div>

      {/* Recommended Projects Grid */}
      <div className="space-y-4">
        <div className="flex items-center justify-between">
          <h2 className="text-lg font-bold text-white tracking-tight">Verified Feasible Hardware Projects</h2>
          <button
            onClick={() => onNavigate('discover')}
            className="flex items-center space-x-1 text-xs text-cyan-400 hover:text-cyan-300 font-medium transition"
          >
            <span>View All</span>
            <ArrowRight className="w-3.5 h-3.5" />
          </button>
        </div>

        {feasibleProjects.length === 0 ? (
          <div className="bg-slate-900/40 border border-slate-800 border-dashed rounded-2xl p-10 text-center">
            <p className="text-sm text-slate-400 mb-4">
              No verified projects generated yet. Check your inventory and click Discover Projects!
            </p>
            <button
              onClick={() => onNavigate('discover')}
              className="px-4 py-2 rounded-xl text-xs font-bold bg-cyan-600 hover:bg-cyan-500 text-slate-950 transition"
            >
              Discover Projects Now
            </button>
          </div>
        ) : (
          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
            {feasibleProjects.slice(0, 3).map((p) => (
              <div
                key={p.id}
                onClick={() => onNavigate('project-detail', p.id)}
                className="bg-slate-900 border border-slate-800 hover:border-emerald-500/40 rounded-2xl p-5 cursor-pointer transition shadow-xl flex flex-col justify-between"
              >
                <div>
                  <div className="flex items-center justify-between gap-2 mb-2">
                    <span className="text-xs px-2.5 py-0.5 rounded-full font-mono font-bold bg-emerald-500/10 text-emerald-400 border border-emerald-500/20">
                      Score: {p.ranking_score}/100
                    </span>
                    <span className="text-xs text-slate-400 font-mono">{p.target_board}</span>
                  </div>

                  <h3 className="text-base font-bold text-white mb-1 tracking-tight">{p.title}</h3>
                  <p className="text-xs text-slate-400 line-clamp-2 mb-3">{p.description}</p>
                </div>

                <div className="pt-3 border-t border-slate-800 flex items-center justify-between text-xs text-slate-400">
                  <span>Build: {p.build_status}</span>
                  <span className="text-emerald-400 font-medium flex items-center gap-1">
                    Details <ArrowRight className="w-3.5 h-3.5" />
                  </span>
                </div>
              </div>
            ))}
          </div>
        )}
      </div>

      {/* One-Part-Away Opportunities */}
      {onePartAwayProjects.length > 0 && (
        <div className="space-y-4 pt-4 border-t border-slate-800">
          <div className="flex items-center justify-between">
            <h2 className="text-lg font-bold text-white tracking-tight flex items-center gap-2">
              <ShoppingBag className="w-5 h-5 text-amber-400" />
              One-Part-Away Opportunities
            </h2>
            <button
              onClick={() => onNavigate('discover')}
              className="flex items-center space-x-1 text-xs text-amber-400 hover:text-amber-300 font-medium transition"
            >
              <span>Explore All One-Part-Away</span>
              <ArrowRight className="w-3.5 h-3.5" />
            </button>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            {onePartAwayProjects.slice(0, 2).map((opa) => (
              <div
                key={opa.id}
                onClick={() => onNavigate('project-detail', opa.id)}
                className="bg-slate-900 border border-amber-500/30 hover:border-amber-400 rounded-2xl p-5 cursor-pointer transition shadow-xl"
              >
                <div className="flex items-center justify-between gap-2 mb-2">
                  <span className="text-xs px-2.5 py-0.5 rounded-full font-bold bg-amber-500/10 text-amber-300 border border-amber-500/20">
                    Needs 1 Part: {opa.one_part_away_details?.missing_component || 'Part'}
                  </span>
                  <span className="text-xs text-slate-400 font-mono">{opa.target_board}</span>
                </div>
                <h3 className="text-base font-bold text-white mb-1">{opa.title}</h3>
                <p className="text-xs text-slate-300 line-clamp-2">{opa.description}</p>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* Legacy Repository Code Reviewer Mode Card */}
      <div className="bg-slate-900/50 border border-slate-800/80 rounded-2xl p-6 flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div className="flex items-center space-x-3">
          <div className="p-2.5 rounded-xl bg-slate-800 text-slate-300">
            <History className="w-5 h-5" />
          </div>
          <div>
            <h3 className="text-sm font-bold text-white">Repository Reviewer Mode</h3>
            <p className="text-xs text-slate-400">
              Need to audit a student or team GitHub submission repository? Switch to repository review mode.
            </p>
          </div>
        </div>
        <button
          onClick={() => onNavigate('reviews')}
          className="px-4 py-2 rounded-xl text-xs font-semibold bg-slate-800 hover:bg-slate-700 text-slate-200 border border-slate-700 transition"
        >
          Open Repository Reviews
        </button>
      </div>
    </div>
  );
};
