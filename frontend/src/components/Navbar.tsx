import React, { useEffect, useState } from 'react';
import {
  ShieldCheck,
  Activity,
  Cpu,
  PlusCircle,
  LayoutDashboard,
  History,
  CheckCircle2,
  AlertTriangle,
  Layers,
  Sparkles,
  Bookmark,
} from 'lucide-react';
import { apiService } from '../services/api';
import { HealthStatus } from '../types';

interface NavbarProps {
  currentTab: string;
  onNavigate: (tab: string, id?: string) => void;
  inventoryCount?: number;
}

export const Navbar: React.FC<NavbarProps> = ({ currentTab, onNavigate, inventoryCount = 0 }) => {
  const [health, setHealth] = useState<HealthStatus | null>(null);

  useEffect(() => {
    apiService.getHealth().then(setHealth).catch(() => setHealth(null));
    const interval = setInterval(() => {
      apiService.getHealth().then(setHealth).catch(() => setHealth(null));
    }, 15000);
    return () => clearInterval(interval);
  }, []);

  return (
    <header className="border-b border-slate-800 bg-slate-900/80 backdrop-blur sticky top-0 z-50">
      <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8">
        <div className="flex items-center justify-between h-16">
          {/* Logo & Identity */}
          <div className="flex items-center space-x-3 cursor-pointer" onClick={() => onNavigate('dashboard')}>
            <div className="w-10 h-10 rounded-xl bg-gradient-to-tr from-cyan-500 to-emerald-400 flex items-center justify-center shadow-lg shadow-cyan-500/20">
              <Cpu className="w-6 h-6 text-slate-950 font-bold" />
            </div>
            <div>
              <div className="flex items-center space-x-2">
                <span className="text-xl font-bold tracking-tight text-white">PartsPilot</span>
                <span className="text-xs px-2 py-0.5 rounded-full bg-cyan-500/10 text-cyan-400 border border-cyan-500/20 font-mono">Hardware AI</span>
              </div>
              <p className="text-xs text-slate-400">Team Loop Lab · Sanskriti Jain & Bikash Jha</p>
            </div>
          </div>

          {/* Navigation Links */}
          <nav className="flex items-center space-x-1">
            <button
              onClick={() => onNavigate('dashboard')}
              className={`flex items-center space-x-2 px-3 py-2 rounded-lg text-sm font-medium transition ${
                currentTab === 'dashboard'
                  ? 'bg-slate-800 text-cyan-400 shadow-sm'
                  : 'text-slate-400 hover:text-slate-200 hover:bg-slate-800/50'
              }`}
            >
              <LayoutDashboard className="w-4 h-4" />
              <span>Dashboard</span>
            </button>

            <button
              onClick={() => onNavigate('inventory')}
              className={`flex items-center space-x-2 px-3 py-2 rounded-lg text-sm font-medium transition ${
                currentTab === 'inventory'
                  ? 'bg-slate-800 text-cyan-400 shadow-sm'
                  : 'text-slate-400 hover:text-slate-200 hover:bg-slate-800/50'
              }`}
            >
              <Layers className="w-4 h-4" />
              <span>My Inventory</span>
              {inventoryCount > 0 && (
                <span className="ml-1 px-1.5 py-0.5 text-xs rounded-full bg-cyan-500/20 text-cyan-300 font-mono">
                  {inventoryCount}
                </span>
              )}
            </button>

            <button
              onClick={() => onNavigate('discover')}
              className={`flex items-center space-x-2 px-3 py-2 rounded-lg text-sm font-medium transition ${
                currentTab === 'discover'
                  ? 'bg-slate-800 text-emerald-400 shadow-sm'
                  : 'text-slate-400 hover:text-slate-200 hover:bg-slate-800/50'
              }`}
            >
              <Sparkles className="w-4 h-4 text-emerald-400" />
              <span>Discover Projects</span>
            </button>

            <button
              onClick={() => onNavigate('my-projects')}
              className={`flex items-center space-x-2 px-3 py-2 rounded-lg text-sm font-medium transition ${
                currentTab === 'my-projects'
                  ? 'bg-slate-800 text-cyan-400 shadow-sm'
                  : 'text-slate-400 hover:text-slate-200 hover:bg-slate-800/50'
              }`}
            >
              <Bookmark className="w-4 h-4" />
              <span>Saved Projects</span>
            </button>

            <button
              onClick={() => onNavigate('reviews')}
              className={`flex items-center space-x-2 px-3 py-2 rounded-lg text-sm font-medium transition ${
                currentTab === 'reviews'
                  ? 'bg-slate-800 text-white shadow-sm'
                  : 'text-slate-400 hover:text-slate-200 hover:bg-slate-800/50'
              }`}
              title="Legacy GitHub Project Repository Reviewer"
            >
              <History className="w-4 h-4" />
              <span>Repo Audits</span>
            </button>
          </nav>

          {/* System Health Indicators */}
          <div className="hidden md:flex items-center space-x-4 pl-4 border-l border-slate-800 text-xs">
            {/* Docker Status */}
            <div className="flex items-center space-x-1.5" title="Docker Embedded Sandbox Status">
              <Cpu className="w-3.5 h-3.5 text-slate-400" />
              <span className="text-slate-400">Sandbox:</span>
              {health?.docker === 'ok' ? (
                <span className="inline-flex items-center text-emerald-400 font-medium">
                  <span className="w-1.5 h-1.5 rounded-full bg-emerald-400 mr-1 animate-pulse"></span>
                  Embedded Active
                </span>
              ) : (
                <span className="inline-flex items-center text-amber-400">
                  <AlertTriangle className="w-3 h-3 mr-1" />
                  Local Fallback
                </span>
              )}
            </div>

            {/* Backend DB */}
            <div className="flex items-center space-x-1.5">
              <Activity className="w-3.5 h-3.5 text-slate-400" />
              <span className="text-slate-400">API:</span>
              {health?.database === 'ok' ? (
                <span className="inline-flex items-center text-emerald-400 font-medium">
                  <span className="w-1.5 h-1.5 rounded-full bg-emerald-400 mr-1"></span>
                  Ready
                </span>
              ) : (
                <span className="text-slate-500">Connecting...</span>
              )}
            </div>
          </div>
        </div>
      </div>
    </header>
  );
};
