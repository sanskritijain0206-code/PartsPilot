import React, { useEffect, useState } from 'react';
import { Search, RefreshCw, PlusCircle, ArrowRight, ExternalLink, Code2 } from 'lucide-react';
import { apiService } from '../services/api';
import { ReviewSummary } from '../types';
import { VerdictBadge, StatusBadge } from '../components/Badges';

interface ReviewsListPageProps {
  onNavigate: (tab: string, reviewId?: string) => void;
}

export const ReviewsListPage: React.FC<ReviewsListPageProps> = ({ onNavigate }) => {
  const [reviews, setReviews] = useState<ReviewSummary[]>([]);
  const [loading, setLoading] = useState(true);
  const [searchTerm, setSearchTerm] = useState('');
  const [filterVerdict, setFilterVerdict] = useState<string>('ALL');

  useEffect(() => {
    loadReviews();
  }, []);

  const loadReviews = async () => {
    try {
      setLoading(true);
      const data = await apiService.listReviews(0, 100);
      setReviews(data);
    } catch (err) {
      console.error('Failed to load reviews:', err);
    } finally {
      setLoading(false);
    }
  };

  const filtered = reviews.filter((r) => {
    const matchesSearch = r.repo_url.toLowerCase().includes(searchTerm.toLowerCase());
    const matchesVerdict = filterVerdict === 'ALL' || r.verdict === filterVerdict;
    return matchesSearch && matchesVerdict;
  });

  return (
    <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-8 space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-white">Repository Reviews</h1>
          <p className="text-xs text-slate-400 mt-1">
            Complete history of hardware and software submission audits and reviewer decisions.
          </p>
        </div>
        <div className="flex items-center space-x-3">
          <button
            onClick={loadReviews}
            className="p-2.5 rounded-xl border border-slate-800 bg-slate-900 text-slate-300 hover:text-white transition"
            title="Refresh reviews"
          >
            <RefreshCw className={`w-4 h-4 ${loading ? 'animate-spin' : ''}`} />
          </button>
          <button
            onClick={() => onNavigate('new')}
            className="flex items-center space-x-2 px-4 py-2.5 rounded-xl text-sm font-semibold bg-emerald-500 hover:bg-emerald-400 text-slate-950 shadow-md shadow-emerald-500/20 transition"
          >
            <PlusCircle className="w-4 h-4" />
            <span>New Review</span>
          </button>
        </div>
      </div>

      {/* Filter and Search Bar */}
      <div className="flex flex-col sm:flex-row gap-3">
        <div className="relative flex-1">
          <Search className="w-4 h-4 absolute left-3.5 top-3.5 text-slate-500" />
          <input
            type="text"
            placeholder="Search repository URL..."
            value={searchTerm}
            onChange={(e) => setSearchTerm(e.target.value)}
            className="w-full pl-10 pr-4 py-2.5 rounded-xl bg-slate-900/60 border border-slate-800 text-white placeholder-slate-500 text-xs focus:outline-none focus:border-emerald-500"
          />
        </div>

        <select
          value={filterVerdict}
          onChange={(e) => setFilterVerdict(e.target.value)}
          className="px-3.5 py-2.5 rounded-xl bg-slate-900/60 border border-slate-800 text-slate-300 text-xs focus:outline-none focus:border-emerald-500"
        >
          <option value="ALL">All Verdicts</option>
          <option value="PASS">PASS</option>
          <option value="PASS_WITH_WARNINGS">PASS WITH WARNINGS</option>
          <option value="FAIL">FAIL</option>
          <option value="NEEDS_REVISION">NEEDS REVISION</option>
        </select>
      </div>

      {/* Table */}
      <div className="rounded-2xl border border-slate-800 bg-slate-900/50 backdrop-blur overflow-hidden shadow-xl">
        {loading ? (
          <div className="p-12 text-center text-slate-400">Loading reviews...</div>
        ) : filtered.length === 0 ? (
          <div className="p-12 text-center">
            <Code2 className="w-10 h-10 text-slate-600 mx-auto mb-2" />
            <span className="text-sm text-slate-400">No matching reviews found.</span>
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm text-slate-300">
              <thead className="text-xs uppercase bg-slate-900/80 text-slate-400 border-b border-slate-800 font-mono">
                <tr>
                  <th className="px-6 py-3.5">Repository</th>
                  <th className="px-6 py-3.5">Project Type</th>
                  <th className="px-6 py-3.5">Status</th>
                  <th className="px-6 py-3.5">Verdict</th>
                  <th className="px-6 py-3.5">Findings</th>
                  <th className="px-6 py-3.5">Date</th>
                  <th className="px-6 py-3.5 text-right">Action</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/60">
                {filtered.map((r) => {
                  const repoName = r.repo_url.split('/').slice(-2).join('/') || r.repo_url;
                  return (
                    <tr
                      key={r.id}
                      className="hover:bg-slate-800/40 cursor-pointer transition"
                      onClick={() => onNavigate('detail', r.id)}
                    >
                      <td className="px-6 py-4">
                        <div className="font-semibold text-white flex items-center space-x-2">
                          <span className="truncate max-w-sm">{repoName}</span>
                          {r.repo_url.startsWith('http') && <ExternalLink className="w-3 h-3 text-slate-500" />}
                        </div>
                        {r.commit_sha && (
                          <span className="font-mono text-xs text-slate-500">commit: {r.commit_sha.slice(0, 7)}</span>
                        )}
                      </td>
                      <td className="px-6 py-4 font-mono text-xs">
                        <span className="px-2 py-0.5 rounded bg-slate-800 text-slate-300">
                          {r.project_type || 'auto-detect'}
                        </span>
                      </td>
                      <td className="px-6 py-4">
                        <StatusBadge status={r.status} />
                      </td>
                      <td className="px-6 py-4">
                        <VerdictBadge verdict={r.verdict} />
                      </td>
                      <td className="px-6 py-4 font-mono text-xs text-slate-300">
                        {r.findings_count} finding{r.findings_count !== 1 ? 's' : ''}
                      </td>
                      <td className="px-6 py-4 text-xs text-slate-400 font-mono">
                        {new Date(r.created_at).toLocaleDateString()}
                      </td>
                      <td className="px-6 py-4 text-right">
                        <span className="inline-flex items-center text-xs font-semibold text-emerald-400 group-hover:text-emerald-300">
                          Open Workspace <ArrowRight className="w-3.5 h-3.5 ml-1" />
                        </span>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
};
