import { FolderGit2, Plus, RefreshCw, Search, Trash2 } from "lucide-react";
import { useCallback, useEffect, useMemo, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { useAuth } from "../auth/AuthContext";
import { StatusBadge, VerdictBadge } from "../components/badges";
import { Alert, Button, ConfirmDialog, EmptyState, PageHeader, Spinner } from "../components/ui";
import { api } from "../lib/api";
import { repoName, timeAgo } from "../lib/format";
import { ACTIVE_STATUSES, type ReviewSummary } from "../lib/types";

type Filter = "all" | "active" | "needs_review" | "done";

export default function DashboardPage() {
  const { user } = useAuth();
  const navigate = useNavigate();
  const [reviews, setReviews] = useState<ReviewSummary[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [filter, setFilter] = useState<Filter>("all");
  const [query, setQuery] = useState("");
  const [toDelete, setToDelete] = useState<ReviewSummary | null>(null);
  const [deleting, setDeleting] = useState(false);

  const load = useCallback(async () => {
    try {
      setReviews(await api.listReviews());
      setError(null);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not load reviews.");
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  // Refresh automatically while any review is still running
  const anyActive = reviews?.some((r) => ACTIVE_STATUSES.includes(r.status));
  useEffect(() => {
    if (!anyActive) return;
    const id = window.setInterval(load, 3000);
    return () => window.clearInterval(id);
  }, [anyActive, load]);

  const stats = useMemo(() => {
    const list = reviews ?? [];
    return {
      total: list.length,
      active: list.filter((r) => ACTIVE_STATUSES.includes(r.status)).length,
      needsReview: list.filter((r) => r.status === "AWAITING_REVIEWER").length,
      published: list.filter((r) => r.status === "PUBLISHED").length,
    };
  }, [reviews]);

  const visible = useMemo(() => {
    const q = query.trim().toLowerCase();
    return (reviews ?? []).filter((r) => {
      if (q && !r.repo_url.toLowerCase().includes(q)) return false;
      if (filter === "active") return ACTIVE_STATUSES.includes(r.status);
      if (filter === "needs_review") return r.status === "AWAITING_REVIEWER";
      if (filter === "done") return ["APPROVED", "PUBLISHED", "REJECTED", "FAILED"].includes(r.status);
      return true;
    });
  }, [reviews, filter, query]);

  const confirmDelete = async () => {
    if (!toDelete) return;
    setDeleting(true);
    try {
      await api.deleteReview(toDelete.id);
      setReviews((prev) => prev?.filter((r) => r.id !== toDelete.id) ?? null);
      setToDelete(null);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not delete the review.");
      setToDelete(null);
    } finally {
      setDeleting(false);
    }
  };

  const firstName = user?.full_name.split(" ")[0];

  return (
    <>
      <PageHeader
        title={firstName ? `Welcome back, ${firstName}` : "Reviews"}
        subtitle="Every repository you've asked PartsPilot to review."
        actions={
          <>
            <Button onClick={load} aria-label="Refresh">
              <RefreshCw className="h-4 w-4" aria-hidden /> Refresh
            </Button>
            <Button variant="primary" onClick={() => navigate("/reviews/new")}>
              <Plus className="h-4 w-4" aria-hidden /> New review
            </Button>
          </>
        }
      />

      <div className="mb-6 grid grid-cols-2 gap-3 md:grid-cols-4">
        {[
          ["Total reviews", stats.total],
          ["Running now", stats.active],
          ["Waiting for you", stats.needsReview],
          ["Published", stats.published],
        ].map(([label, value]) => (
          <div key={label} className="card px-4 py-3">
            <div className="text-xs font-medium text-muted">{label}</div>
            <div className="mt-1 text-2xl font-semibold">{value}</div>
          </div>
        ))}
      </div>

      {error && (
        <div className="mb-4">
          <Alert>{error}</Alert>
        </div>
      )}

      {reviews === null && !error ? (
        <Spinner label="Loading reviews…" />
      ) : reviews && reviews.length === 0 ? (
        <EmptyState icon={<FolderGit2 className="h-8 w-8" />} title="No reviews yet">
          Paste a GitHub repository link, or try one of the bundled sample projects.
          <div className="mt-4">
            <Button variant="primary" onClick={() => navigate("/reviews/new")}>
              <Plus className="h-4 w-4" aria-hidden /> Start your first review
            </Button>
          </div>
        </EmptyState>
      ) : (
        <div className="card overflow-hidden">
          <div className="flex flex-wrap items-center gap-2 border-b border-border px-4 py-3">
            {(
              [
                ["all", "All"],
                ["active", "Running"],
                ["needs_review", "Needs review"],
                ["done", "Finished"],
              ] as [Filter, string][]
            ).map(([key, label]) => (
              <button
                key={key}
                onClick={() => setFilter(key)}
                className={`rounded-full px-3 py-1 text-xs font-medium ${
                  filter === key ? "bg-primary-soft text-primary" : "text-muted hover:bg-surface-muted"
                }`}
              >
                {label}
              </button>
            ))}
            <div className="relative ml-auto w-full sm:w-64">
              <Search className="pointer-events-none absolute left-2.5 top-2.5 h-4 w-4 text-muted" aria-hidden />
              <input
                className="input pl-8"
                placeholder="Search repositories"
                value={query}
                onChange={(e) => setQuery(e.target.value)}
                aria-label="Search repositories"
              />
            </div>
          </div>
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead className="bg-surface-muted text-left text-xs uppercase tracking-wide text-muted">
                <tr>
                  <th className="px-4 py-2.5 font-medium">Repository</th>
                  <th className="px-4 py-2.5 font-medium">Status</th>
                  <th className="px-4 py-2.5 font-medium">Verdict</th>
                  <th className="px-4 py-2.5 font-medium">Findings</th>
                  <th className="px-4 py-2.5 font-medium">Started</th>
                  <th className="px-4 py-2.5" />
                </tr>
              </thead>
              <tbody>
                {visible.map((r) => (
                  <tr key={r.id} className="border-t border-border hover:bg-surface-muted/60">
                    <td className="max-w-xs px-4 py-3">
                      <Link to={`/reviews/${r.id}`} className="font-medium text-text hover:text-primary hover:underline">
                        {repoName(r.repo_url)}
                      </Link>
                      {r.project_type && <div className="text-xs text-muted">{r.project_type}</div>}
                    </td>
                    <td className="px-4 py-3">
                      <StatusBadge status={r.status} step={r.current_step} />
                    </td>
                    <td className="px-4 py-3">
                      <VerdictBadge verdict={r.verdict} />
                    </td>
                    <td className="px-4 py-3 text-muted">
                      {r.findings_count}
                      {r.pending_count > 0 && r.status === "AWAITING_REVIEWER" && (
                        <span className="ml-1 text-warning">({r.pending_count} to check)</span>
                      )}
                    </td>
                    <td className="whitespace-nowrap px-4 py-3 text-muted">{timeAgo(r.created_at)}</td>
                    <td className="px-4 py-3 text-right">
                      <Button
                        variant="ghost"
                        size="sm"
                        aria-label={`Delete review of ${repoName(r.repo_url)}`}
                        disabled={ACTIVE_STATUSES.includes(r.status)}
                        title={ACTIVE_STATUSES.includes(r.status) ? "Wait until the review finishes" : "Delete review"}
                        onClick={() => setToDelete(r)}
                      >
                        <Trash2 className="h-4 w-4" aria-hidden />
                      </Button>
                    </td>
                  </tr>
                ))}
                {visible.length === 0 && (
                  <tr>
                    <td colSpan={6} className="px-4 py-10 text-center text-muted">
                      No reviews match this filter.
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>
        </div>
      )}

      <ConfirmDialog
        open={!!toDelete}
        title="Delete this review?"
        message={
          <>
            The review of <strong className="text-text">{toDelete && repoName(toDelete.repo_url)}</strong> and all its
            findings and logs will be deleted. Issues already posted on GitHub are not affected.
          </>
        }
        confirmLabel="Delete"
        danger
        loading={deleting}
        onConfirm={confirmDelete}
        onClose={() => setToDelete(null)}
      />
    </>
  );
}
