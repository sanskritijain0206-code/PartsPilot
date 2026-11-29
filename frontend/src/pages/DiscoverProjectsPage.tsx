import React, { useState, useEffect } from 'react';
import {
  Sparkles,
  Cpu,
  CheckCircle2,
  AlertTriangle,
  XCircle,
  ArrowRight,
  ShieldAlert,
  Terminal,
  Zap,
  Bookmark,
  RefreshCw,
  SlidersHorizontal,
  Layers,
  ChevronRight,
  ShoppingBag,
} from 'lucide-react';
import { apiService } from '../services/api';
import { ProjectCandidate, ProjectGenerateResponse } from '../types';

interface DiscoverProjectsPageProps {
  onNavigate: (tab: string, id?: string) => void;
}

export const DiscoverProjectsPage: React.FC<DiscoverProjectsPageProps> = ({ onNavigate }) => {
  const [projects, setProjects] = useState<ProjectCandidate[]>([]);
  const [onePartAway, setOnePartAway] = useState<ProjectCandidate[]>([]);
  const [loading, setLoading] = useState<boolean>(false);
  const [generating, setGenerating] = useState<boolean>(false);
  const [activeStage, setActiveStage] = useState<number>(0);

  // Settings
  const [targetBoard, setTargetBoard] = useState<string>('Arduino Uno R3');
  const [filterFeasibility, setFilterFeasibility] = useState<string>('ALL');

  const AGENT_STAGES = [
    'Inventory Understanding Agent (Normalizing components & detecting ratings)',
    'Component Research Agent (Fetching datasheets, interfaces & pinouts)',
    'Project Generation Agent (Synthesizing feasible hardware concepts)',
    'Hardware Compatibility Agent (Deterministic pin, voltage & current checks)',
    'Code Generation Agent (Authoring synthesizable Arduino C++ firmware)',
    'Build & Repair Agent (Docker sandbox compilation & bounded repair)',
    'Project Ranking Agent (Compiling feasibility categories & ranking)',
  ];

  const loadExistingProjects = async () => {
    setLoading(true);
    try {
      const data = await apiService.listProjects();
      const main = data.filter((p: ProjectCandidate) => !p.is_one_part_away);
      const opa = data.filter((p: ProjectCandidate) => p.is_one_part_away);
      setProjects(main);
      setOnePartAway(opa);
    } catch (err) {
      console.error('Failed to load projects:', err);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadExistingProjects();
  }, []);

  const handleRunDiscovery = async () => {
    setGenerating(true);
    setActiveStage(0);

    // Progressive visual simulation while backend runs
    const interval = setInterval(() => {
      setActiveStage((prev) => (prev < 6 ? prev + 1 : prev));
    }, 900);

    try {
      const res: ProjectGenerateResponse = await apiService.generateProjects({
        target_board: targetBoard,
        include_one_part_away: true,
        max_candidates: 6,
      });

      clearInterval(interval);
      setActiveStage(6);
      setProjects(res.projects);
      setOnePartAway(res.one_part_away_projects);
    } catch (err: any) {
      clearInterval(interval);
      alert(`Discovery failed: ${err.response?.data?.detail || err.message}`);
    } finally {
      setGenerating(false);
    }
  };

  const handleToggleSave = async (id: string, currentSaved: boolean, e: React.MouseEvent) => {
    e.stopPropagation();
    try {
      await apiService.saveProject(id, !currentSaved);
      loadExistingProjects();
    } catch (err) {
      alert('Failed to bookmark project.');
    }
  };

  const filteredProjects = projects.filter((p) => {
    if (filterFeasibility === 'ALL') return true;
    return p.feasibility_category === filterFeasibility;
  });

  return (
    <div className="space-y-6">
      {/* Header Banner */}
      <div className="bg-gradient-to-r from-slate-900 via-slate-900 to-slate-950 border border-slate-800 rounded-2xl p-6 shadow-xl flex flex-col md:flex-row md:items-center md:justify-between gap-6">
        <div>
          <div className="flex items-center space-x-2 text-emerald-400 text-xs font-semibold uppercase tracking-wider mb-2">
            <Sparkles className="w-4 h-4" />
            <span>Agentic AI Hardware Project Engine</span>
          </div>
          <h1 className="text-2xl font-bold text-white tracking-tight">Discover What You Can Build</h1>
          <p className="text-sm text-slate-400 mt-1 max-w-2xl">
            PartsPilot analyzes your owned components, generates feasible embedded concepts, deterministically checks pin,
            voltage, and current compatibility, and compiles verified firmware inside Docker sandboxes.
          </p>
        </div>

        <div className="flex flex-col sm:flex-row items-stretch sm:items-center gap-3">
          <select
            value={targetBoard}
            onChange={(e) => setTargetBoard(e.target.value)}
            disabled={generating}
            className="bg-slate-950 border border-slate-800 rounded-xl px-3.5 py-2.5 text-sm text-slate-200 focus:outline-none focus:border-emerald-500"
          >
            <option value="Arduino Uno R3">Arduino Uno R3 (5V)</option>
            <option value="ESP32 DevKit">ESP32 DevKit (3.3V)</option>
            <option value="Raspberry Pi Pico">Raspberry Pi Pico (3.3V)</option>
            <option value="Arduino Nano">Arduino Nano (5V)</option>
          </select>

          <button
            onClick={handleRunDiscovery}
            disabled={generating}
            className="flex items-center justify-center space-x-2 px-5 py-2.5 rounded-xl text-sm font-semibold bg-emerald-600 hover:bg-emerald-500 text-slate-950 shadow-lg shadow-emerald-600/20 transition disabled:opacity-50"
          >
            {generating ? (
              <>
                <RefreshCw className="w-4 h-4 animate-spin" />
                <span>Running 7-Agent Core...</span>
              </>
            ) : (
              <>
                <Sparkles className="w-4 h-4" />
                <span>Run Project Discovery</span>
              </>
            )}
          </button>
        </div>
      </div>

      {/* Generating Progress Tracker */}
      {generating && (
        <div className="bg-slate-900 border border-emerald-500/30 rounded-2xl p-6 shadow-2xl space-y-4 animate-in fade-in">
          <div className="flex items-center justify-between">
            <div className="flex items-center space-x-3">
              <div className="w-9 h-9 rounded-xl bg-emerald-500/10 text-emerald-400 flex items-center justify-center">
                <RefreshCw className="w-5 h-5 animate-spin" />
              </div>
              <div>
                <h3 className="text-sm font-bold text-white">7-Agent LangGraph Workflow in Progress</h3>
                <p className="text-xs text-slate-400">Deterministic hardware verification & embedded sandbox compilation</p>
              </div>
            </div>
            <span className="text-xs font-mono text-emerald-400">Step {activeStage + 1} of 7</span>
          </div>

          <div className="w-full bg-slate-950 rounded-full h-2 overflow-hidden border border-slate-800">
            <div
              className="bg-gradient-to-r from-cyan-500 to-emerald-400 h-2 transition-all duration-500"
              style={{ width: `${((activeStage + 1) / 7) * 100}%` }}
            ></div>
          </div>

          <div className="space-y-1.5 pt-2">
            {AGENT_STAGES.map((desc, idx) => (
              <div
                key={idx}
                className={`flex items-center space-x-2 text-xs transition ${
                  idx === activeStage
                    ? 'text-emerald-400 font-semibold'
                    : idx < activeStage
                    ? 'text-slate-500 line-through'
                    : 'text-slate-600'
                }`}
              >
                {idx < activeStage ? (
                  <CheckCircle2 className="w-3.5 h-3.5 text-emerald-500" />
                ) : idx === activeStage ? (
                  <div className="w-3.5 h-3.5 rounded-full border-2 border-emerald-400 border-t-transparent animate-spin" />
                ) : (
                  <div className="w-3.5 h-3.5 rounded-full border border-slate-700" />
                )}
                <span>{desc}</span>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* Filter tabs */}
      <div className="flex items-center justify-between bg-slate-900/50 border border-slate-800 p-3 rounded-xl">
        <div className="flex items-center space-x-2">
          <span className="text-xs text-slate-400 font-medium mr-2 flex items-center gap-1">
            <SlidersHorizontal className="w-3.5 h-3.5" /> Filter Feasibility:
          </span>
          {['ALL', 'VERIFIED_FEASIBLE', 'CONDITIONALLY_FEASIBLE', 'NOT_FEASIBLE'].map((f) => (
            <button
              key={f}
              onClick={() => setFilterFeasibility(f)}
              className={`px-3 py-1 rounded-lg text-xs font-medium transition ${
                filterFeasibility === f
                  ? 'bg-slate-800 text-white border border-slate-700'
                  : 'text-slate-400 hover:text-slate-200'
              }`}
            >
              {f.replace('_', ' ')}
            </button>
          ))}
        </div>

        <span className="text-xs text-slate-400 font-mono">
          Showing {filteredProjects.length} candidate projects
        </span>
      </div>

      {/* Projects Grid */}
      {loading ? (
        <div className="py-20 text-center">
          <RefreshCw className="w-8 h-8 text-emerald-400 animate-spin mx-auto mb-3" />
          <p className="text-slate-400 text-sm">Loading project candidates...</p>
        </div>
      ) : filteredProjects.length === 0 ? (
        <div className="bg-slate-900/40 border border-slate-800 border-dashed rounded-2xl p-12 text-center">
          <Cpu className="w-12 h-12 text-slate-600 mx-auto mb-3" />
          <h3 className="text-base font-semibold text-white mb-1">No Projects Generated Yet</h3>
          <p className="text-sm text-slate-400 max-w-md mx-auto mb-5">
            Click <strong>Run Project Discovery</strong> to trigger the 7-agent pipeline to inspect your inventory and
            recommend verified, buildable embedded systems.
          </p>
          <button
            onClick={handleRunDiscovery}
            className="px-4 py-2 rounded-xl text-sm font-semibold bg-emerald-600 hover:bg-emerald-500 text-slate-950 transition"
          >
            Discover Projects Now
          </button>
        </div>
      ) : (
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
          {filteredProjects.map((p) => {
            const isFeasible = p.feasibility_category === 'VERIFIED_FEASIBLE';
            const isCond = p.feasibility_category === 'CONDITIONALLY_FEASIBLE';
            return (
              <div
                key={p.id}
                onClick={() => onNavigate('project-detail', p.id)}
                className="group bg-slate-900 border border-slate-800 hover:border-emerald-500/40 rounded-2xl p-6 transition-all cursor-pointer shadow-xl flex flex-col justify-between"
              >
                <div>
                  <div className="flex items-start justify-between gap-3 mb-3">
                    <div className="flex items-center flex-wrap gap-2">
                      <span
                        className={`px-2.5 py-1 rounded-full text-xs font-bold tracking-wide uppercase ${
                          isFeasible
                            ? 'bg-emerald-500/10 text-emerald-400 border border-emerald-500/20'
                            : isCond
                            ? 'bg-amber-500/10 text-amber-400 border border-amber-500/20'
                            : 'bg-rose-500/10 text-rose-400 border border-rose-500/20'
                        }`}
                      >
                        {p.feasibility_category.replace('_', ' ')}
                      </span>

                      <span className="text-xs px-2.5 py-1 rounded-full bg-slate-800 text-slate-300 font-mono">
                        Score: {p.ranking_score}/100
                      </span>

                      <span className="text-xs px-2.5 py-1 rounded-full bg-slate-800/80 text-slate-400">
                        {p.difficulty}
                      </span>
                    </div>

                    <button
                      onClick={(e) => handleToggleSave(p.id, p.is_saved, e)}
                      className={`p-1.5 rounded-lg transition ${
                        p.is_saved
                          ? 'text-cyan-400 bg-cyan-500/10'
                          : 'text-slate-500 hover:text-slate-300'
                      }`}
                      title={p.is_saved ? 'Saved in My Projects' : 'Save project'}
                    >
                      <Bookmark className="w-4 h-4" />
                    </button>
                  </div>

                  <h3 className="text-lg font-bold text-white group-hover:text-emerald-400 transition tracking-tight mb-2">
                    {p.title}
                  </h3>

                  <p className="text-xs text-slate-300 line-clamp-2 leading-relaxed mb-4">
                    {p.description}
                  </p>

                  {/* Required parts preview */}
                  <div className="mb-4 space-y-1 text-xs">
                    <span className="text-slate-400 font-medium">BOM (Required Parts):</span>
                    <div className="flex flex-wrap gap-1.5 mt-1">
                      {p.required_components.map((c, i) => (
                        <span key={i} className="px-2 py-0.5 rounded bg-slate-950 border border-slate-800 text-slate-300">
                          {c.name}
                        </span>
                      ))}
                    </div>
                  </div>

                  {/* Safety Warnings preview */}
                  {p.safety_warnings && p.safety_warnings.length > 0 && (
                    <div className="bg-amber-950/20 border border-amber-500/20 rounded-xl p-3 text-xs text-amber-300 mb-4 flex items-start gap-2">
                      <AlertTriangle className="w-4 h-4 text-amber-400 flex-shrink-0 mt-0.5" />
                      <span className="line-clamp-2">{p.safety_warnings[0]}</span>
                    </div>
                  )}
                </div>

                <div className="pt-4 border-t border-slate-800 flex items-center justify-between text-xs">
                  <div className="flex items-center space-x-3 text-slate-400 font-mono">
                    <span className="flex items-center gap-1">
                      <Cpu className="w-3.5 h-3.5 text-slate-400" />
                      {p.target_board}
                    </span>
                    <span className="flex items-center gap-1">
                      <Terminal className="w-3.5 h-3.5 text-slate-400" />
                      Build: {p.build_status}
                    </span>
                  </div>

                  <span className="flex items-center gap-1 text-emerald-400 font-medium group-hover:translate-x-1 transition-transform">
                    View Project <ChevronRight className="w-4 h-4" />
                  </span>
                </div>
              </div>
            );
          })}
        </div>
      )}

      {/* ONE-PART-AWAY SECTION */}
      {onePartAway.length > 0 && (
        <div className="mt-10 pt-8 border-t border-slate-800 space-y-4">
          <div className="flex items-center space-x-3">
            <div className="p-2 rounded-xl bg-purple-500/10 text-purple-400 border border-purple-500/20">
              <ShoppingBag className="w-5 h-5" />
            </div>
            <div>
              <h2 className="text-lg font-bold text-white tracking-tight">One-Part-Away Projects</h2>
              <p className="text-xs text-slate-400">
                You already own almost everything needed! Add just 1 missing component to unlock these builds.
              </p>
            </div>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            {onePartAway.map((opa) => (
              <div
                key={opa.id}
                onClick={() => onNavigate('project-detail', opa.id)}
                className="bg-gradient-to-br from-slate-900 to-purple-950/20 border border-purple-500/30 hover:border-purple-400 rounded-2xl p-5 cursor-pointer transition shadow-xl"
              >
                <div className="flex items-start justify-between mb-2">
                  <span className="px-2.5 py-0.5 rounded-full text-xs font-bold uppercase bg-purple-500/10 text-purple-300 border border-purple-500/20">
                    Needs 1 Component
                  </span>
                  <span className="text-xs text-slate-400 font-mono">{opa.target_board}</span>
                </div>

                <h3 className="text-base font-bold text-white mb-1.5">{opa.title}</h3>
                <p className="text-xs text-slate-300 line-clamp-2 mb-3">{opa.description}</p>

                {opa.one_part_away_details && (
                  <div className="bg-slate-950 border border-purple-500/20 rounded-xl p-3 text-xs space-y-1">
                    <div className="flex items-center justify-between text-purple-300 font-semibold">
                      <span>Missing: {opa.one_part_away_details.missing_component}</span>
                      <span className="text-slate-400 font-normal">{opa.one_part_away_details.category}</span>
                    </div>
                    <p className="text-slate-400">Specs: {opa.one_part_away_details.required_specs}</p>
                    <p className="text-slate-500 italic">Why needed: {opa.one_part_away_details.why_needed}</p>
                  </div>
                )}
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );
};
