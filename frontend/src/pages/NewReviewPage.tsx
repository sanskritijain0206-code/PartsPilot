import { Boxes, FolderGit2, Play } from "lucide-react";
import { useEffect, useState, type FormEvent } from "react";
import { useNavigate } from "react-router-dom";
import { useAuth } from "../auth/AuthContext";
import { Alert, Button, PageHeader } from "../components/ui";
import { api } from "../lib/api";
import type { SampleProject } from "../lib/types";

const GITHUB_RE = /^https?:\/\/(www\.)?github\.com\/[A-Za-z0-9-]+\/[A-Za-z0-9._-]+?(\.git)?\/?$/;

export default function NewReviewPage() {
  const { user } = useAuth();
  const navigate = useNavigate();
  const [repoUrl, setRepoUrl] = useState("");
  const [revision, setRevision] = useState("");
  const [rubric, setRubric] = useState(user?.rubric ?? "");
  const [showAdvanced, setShowAdvanced] = useState(false);
  const [samples, setSamples] = useState<SampleProject[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState<string | null>(null);

  useEffect(() => {
    api.samples().then(setSamples).catch(() => setSamples([]));
  }, []);

  const start = async (url: string) => {
    setError(null);
    setBusy(url);
    try {
      const review = await api.createReview(url, revision.trim(), rubric.trim());
      navigate(`/reviews/${review.id}`);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not start the review.");
      setBusy(null);
    }
  };

  const submit = (e: FormEvent) => {
    e.preventDefault();
    const url = repoUrl.trim();
    if (!GITHUB_RE.test(url)) {
      setError("Enter a GitHub repository URL like https://github.com/owner/repo");
      return;
    }
    start(url);
  };

  return (
    <>
      <PageHeader
        title="New review"
        subtitle="PartsPilot clones the repository into a sandbox, builds it, runs its tests, checks the README and BOM, and drafts findings for you to approve."
      />
      <div className="grid gap-6 lg:grid-cols-[1fr_340px]">
        <form onSubmit={submit} className="card space-y-5 p-6" noValidate>
          {error && <Alert>{error}</Alert>}
          <div>
            <label className="label" htmlFor="repo">GitHub repository</label>
            <div className="relative">
              <FolderGit2 className="pointer-events-none absolute left-3 top-2.5 h-4 w-4 text-muted" aria-hidden />
              <input
                id="repo"
                className="input pl-9"
                placeholder="https://github.com/owner/repo"
                value={repoUrl}
                onChange={(e) => setRepoUrl(e.target.value)}
                autoFocus
              />
            </div>
            <p className="mt-1 text-xs text-muted">Public repositories only. Nothing is posted to GitHub until you approve it.</p>
          </div>

          <button type="button" className="text-sm font-medium text-primary hover:underline"
                  onClick={() => setShowAdvanced((v) => !v)} aria-expanded={showAdvanced}>
            {showAdvanced ? "Hide options" : "More options (branch, rubric)"}
          </button>

          {showAdvanced && (
            <div className="space-y-5">
              <div>
                <label className="label" htmlFor="rev">Branch, tag or commit (optional)</label>
                <input id="rev" className="input" placeholder="main" value={revision}
                       onChange={(e) => setRevision(e.target.value)} />
              </div>
              <div>
                <label className="label" htmlFor="rubric">Rubric for this review (optional)</label>
                <textarea id="rubric" className="input min-h-28" value={rubric} onChange={(e) => setRubric(e.target.value)}
                          placeholder="e.g. Projects must include tests. Every BOM part must be used in the firmware." />
                <p className="mt-1 text-xs text-muted">Pre-filled from your default rubric in Settings.</p>
              </div>
            </div>
          )}

          <Button type="submit" variant="primary" loading={busy === repoUrl.trim()} disabled={!repoUrl.trim() || !!busy}>
            <Play className="h-4 w-4" aria-hidden /> Start review
          </Button>
        </form>

        <aside className="card p-5">
          <div className="mb-1 flex items-center gap-2 font-semibold">
            <Boxes className="h-4 w-4 text-muted" aria-hidden /> Try a sample
          </div>
          <p className="mb-4 text-sm text-muted">Bundled projects with known problems. These work without internet access, so they're good for demos.</p>
          <ul className="space-y-2">
            {samples.map((s) => (
              <li key={s.name}>
                <button
                  className="w-full rounded-[var(--radius)] border border-border p-3 text-left transition-colors hover:border-primary hover:bg-primary-soft disabled:opacity-50"
                  disabled={!!busy}
                  onClick={() => start(s.url)}
                >
                  <div className="font-mono text-xs font-semibold">{s.name}</div>
                  <div className="mt-0.5 text-xs text-muted">{busy === s.url ? "Starting…" : s.description}</div>
                </button>
              </li>
            ))}
            {samples.length === 0 && <li className="text-sm text-muted">No samples available.</li>}
          </ul>
        </aside>
      </div>
    </>
  );
}
