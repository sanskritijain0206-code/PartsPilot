import { Activity, BellRing, FolderGit2, Plus, RefreshCw, Rocket, Search, Trash2 } from "lucide-react";
import { useCallback, useEffect, useMemo, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { useAuth } from "../auth/AuthContext";
import { StatusBadge, VerdictBadge } from "../components/badges";
import { Alert, Button, ConfirmDialog, EmptyState, NeonIcon, PageHeader, Spinner } from "../components/ui";
import type { Neon } from "../lib/features";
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
        {(
          [
            ["Total reviews", stats.total, FolderGit2, "blue"],
            ["Running now", stats.active, Activity, "cyan"],
            ["Waiting for you", stats.needsReview, BellRing, "yellow"],
            ["Published", stats.published, Rocket, "green"],
          ] as const
        ).map(([label, value, icon, neon]) => (
          <div key={label} className="card neon-hover flex items-center gap-4 px-4 py-4">
            <NeonIcon icon={icon} neon={neon as Neon} size={46} state={neon === "cyan" && value > 0 ? "active" : "on"} />
            <div>
              <div className="text-xs font-medium text-muted">{label}</div>
              <div className="mt-0.5 text-3xl font-semibold leading-none">{value}</div>
            </div>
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
        <EmptyState icon={<NeonIcon icon={Rocket} neon="cyan" size={72} state="active" />} title="No reviews yet">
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
                className={`rounded-full border px-3.5 py-1 text-xs font-medium transition-all ${
                  filter === key
                    ? "border-[color:var(--neon-blue)] bg-primary-soft text-text shadow-[0_0_14px_-4px_var(--neon-blue)]"
                    : "border-transparent text-muted hover:bg-white/5"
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
              <thead className="bg-white/[0.03] text-left text-xs uppercase tracking-wider text-muted">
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
                  <tr key={r.id} className="border-t border-border transition-colors hover:bg-primary-soft/60">
                    <td className="max-w-xs px-4 py-3">
                      <Link to={`/reviews/${r.id}`} className="font-medium text-text hover:text-[color:var(--neon-cyan)]">
                        {repoName(r.repo_url)}
                      </Link>
                      <div className="text-xs text-muted">
                        {[r.project_type, r.submitter_name && `by ${r.submitter_name}`, r.source === "n8n" && "via n8n"]
                          .filter(Boolean)
                          .join(" · ")}
                      </div>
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
