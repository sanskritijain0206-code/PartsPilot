import {
  AlertTriangle,
  ArrowLeft,
  CheckCheck,
  CircleCheck,
  CircleX,
  Download,
  ExternalLink,
  Info,
  RefreshCw,
  Send,
  ThumbsDown,
  ThumbsUp,
  Trash2,
  Undo2,
} from "lucide-react";
import { useCallback, useEffect, useRef, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { CheckStatus, StatusBadge, VerdictBadge } from "../components/badges";
import FindingCard from "../components/FindingCard";
import Markdown from "../components/Markdown";
import { Alert, Badge, Button, ConfirmDialog, EmptyState, Modal, NeonIcon, PageHeader, Spinner } from "../components/ui";
import { neonVar, PIPELINE_ORDER, STEPS } from "../lib/features";
import { api, ApiError } from "../lib/api";
import { dateTime, downloadText, duration, humanize, repoName } from "../lib/format";
import { ACTIVE_STATUSES, type AgentEvent, type Finding, type PublishResult, type ReviewDetail, type Verdict } from "../lib/types";

type Tab = "findings" | "timeline" | "logs" | "bom" | "issues" | "note";

function Pipeline({ review }: { review: ReviewDetail }) {
  const seen = new Set(review.events.map((e) => e.step));
  const running = ACTIVE_STATUSES.includes(review.status);
  const errors = new Set(review.events.filter((e) => e.level === "ERROR").map((e) => e.step));
  return (
    <ol className="flex flex-wrap items-start gap-x-1 gap-y-4" aria-label="Agent progress">
      {PIPELINE_ORDER.map((step, i) => {
        const { label, icon, neon } = STEPS[step];
        const current = running && review.current_step === step;
        const done = seen.has(step) && !current;
        const failed = errors.has(step);
        const state = current ? "active" : done || failed ? "on" : "dim";
        return (
          <li key={step} className="flex items-start" aria-current={current ? "step" : undefined}>
            <div className="flex w-[74px] flex-col items-center gap-1.5 text-center">
              <NeonIcon icon={failed ? CircleX : icon} neon={failed ? "red" : neon} size={44} state={state} />
              <span className={`text-[11px] font-medium leading-tight ${state === "dim" ? "text-muted/60" : "text-text"}`}>{label}</span>
            </div>
            {i < PIPELINE_ORDER.length - 1 && (
              <span
                aria-hidden
                className="mt-[21px] hidden h-[2px] w-4 rounded-full sm:block"
                style={{ background: done ? neonVar(neon) : "var(--border)", boxShadow: done ? `0 0 8px ${neonVar(neon)}` : "none" }}
              />
            )}
          </li>
        );
      })}
    </ol>
  );
}

function EventRow({ event }: { event: AgentEvent }) {
  const style = STEPS[event.step];
  const levelColor = {
    INFO: "text-muted",
    SUCCESS: "text-success",
    WARNING: "text-warning",
    ERROR: "text-danger",
  }[event.level];
  const LevelIcon = { INFO: Info, SUCCESS: CircleCheck, WARNING: AlertTriangle, ERROR: CircleX }[event.level];
  return (
    <li className="flex gap-3 py-2.5">
      {style ? (
        <NeonIcon icon={event.level === "ERROR" ? CircleX : style.icon} neon={event.level === "ERROR" ? "red" : style.neon} size={30} />
      ) : (
        <NeonIcon icon={LevelIcon} neon={event.level === "ERROR" ? "red" : "cyan"} size={30} />
      )}
      <div className="min-w-0 flex-1">
        <div className="flex flex-wrap items-center gap-2">
          <span className="font-mono text-[11px] font-semibold uppercase tracking-wider text-muted">{event.step}</span>
          <LevelIcon className={`h-3.5 w-3.5 ${levelColor}`} aria-hidden />
          <span className="text-[11px] text-muted">{new Date(event.created_at).toLocaleTimeString()}</span>
        </div>
        <p className="break-words text-sm">{event.message}</p>
      </div>
    </li>
  );
}

export default function ReviewDetailPage() {
  const { id = "" } = useParams();
  const navigate = useNavigate();
  const [review, setReview] = useState<ReviewDetail | null>(null);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [tab, setTab] = useState<Tab>("findings");
  const [busy, setBusy] = useState<string | null>(null);
  const [confirm, setConfirm] = useState<null | "delete" | "rerun" | "reject" | "publish">(null);
  const [approveOpen, setApproveOpen] = useState(false);
  const [approveNotes, setApproveNotes] = useState("");
  const [verdictOverride, setVerdictOverride] = useState<Verdict | "">("");
  const [publishResult, setPublishResult] = useState<PublishResult | null>(null);

  const load = useCallback(async () => {
    try {
      const data = await api.getReview(id);
      setReview(data);
      setLoadError(null);
    } catch (e) {
      setLoadError(e instanceof ApiError && e.status === 404 ? "This review doesn't exist or was deleted." : (e as Error).message);
    }
  }, [id]);

  useEffect(() => {
    load();
  }, [load]);

  // Live updates while the agent works
  const active = review ? ACTIVE_STATUSES.includes(review.status) : false;
  useEffect(() => {
    if (!active) return;
    const t = window.setInterval(load, 2000);
    return () => window.clearInterval(t);
  }, [active, load]);

  // While running, show the timeline; when done, jump to the findings
  useEffect(() => {
    if (active) setTab("timeline");
  }, [active]);
  const wasActive = useRef(false);
  useEffect(() => {
    if (active) wasActive.current = true;
    else if (wasActive.current) {
      wasActive.current = false;
      setTab("findings");
    }
  }, [active]);

  const run = async (label: string, fn: () => Promise<void>) => {
    setBusy(label);
    setActionError(null);
    setNotice(null);
    try {
      await fn();
    } catch (e) {
      setActionError(e instanceof Error ? e.message : "Something went wrong.");
    } finally {
      setBusy(null);
      setConfirm(null);
    }
  };

  const updateFinding = async (fid: string, data: Partial<Finding>) => {
    const updated = await api.updateFinding(fid, data);
    setReview((prev) => prev && { ...prev, findings: prev.findings.map((f) => (f.id === fid ? updated : f)) });
    load(); // refresh drafts
  };

  if (loadError && !review) {
    return (
      <EmptyState title="Review not found">
        {loadError}
        <div className="mt-4">
          <Button onClick={() => navigate("/")}>Back to reviews</Button>
        </div>
      </EmptyState>
    );
  }
  if (!review) return <Spinner label="Loading review…" />;

  const findings = review.findings;
  const counts = {
    pending: findings.filter((f) => f.reviewer_status === "PENDING").length,
    approved: findings.filter((f) => f.reviewer_status === "APPROVED" || f.reviewer_status === "MODIFIED").length,
    dropped: findings.filter((f) => f.reviewer_status === "REJECTED").length,
    verified: findings.filter((f) => f.classification === "VERIFIED").length,
  };
  const editable = ["AWAITING_REVIEWER", "APPROVED", "REJECTED", "FAILED"].includes(review.status);
  const isGithub = review.repo_url.startsWith("https://github.com/");
  const meta = (review.raw_metadata ?? {}) as Record<string, unknown>;

  const approveAllVerified = () =>
    run("approve-verified", async () => {
      for (const f of findings.filter((x) => x.classification === "VERIFIED" && x.reviewer_status === "PENDING")) {
        await api.updateFinding(f.id, { reviewer_status: "APPROVED" });
      }
      await load();
    });

  const tabs: [Tab, string, number | null][] = [
    ["findings", "Findings", findings.length],
    ["timeline", "Agent timeline", review.events.length],
    ["logs", "Build & test logs", review.logs.length],
    ["bom", "BOM vs code", review.bom_records.length],
    ["issues", "GitHub issues", review.issue_drafts.filter((d) => d.kind === "ISSUE").length],
    ["note", "Justification", null],
  ];

  return (
    <>
      <Link to="/" className="mb-4 inline-flex items-center gap-1 text-sm text-muted hover:text-[color:var(--neon-cyan)]">
        <ArrowLeft className="h-4 w-4" aria-hidden /> All reviews
      </Link>
      <PageHeader
        title={
          <span className="flex flex-wrap items-center gap-2">
            {repoName(review.repo_url)}
            {isGithub && (
              <a href={review.repo_url} target="_blank" rel="noreferrer" className="text-muted hover:text-[color:var(--neon-cyan)]" aria-label="Open on GitHub">
                <ExternalLink className="h-4 w-4" />
              </a>
            )}
          </span>
        }
        subtitle={
          <span className="flex flex-wrap items-center gap-2">
            <StatusBadge status={review.status} step={review.current_step} />
            <span>Started {dateTime(review.created_at)}</span>
            {review.commit_sha && <span className="font-mono text-xs">@ {review.commit_sha.slice(0, 10)}</span>}
            {review.submitter_name && (
              <Badge tone="primary" title={review.submitter_email ?? undefined}>
                Submitted by {review.submitter_name}
                {review.source === "n8n" ? " via n8n" : ""}
              </Badge>
            )}
          </span>
        }
        actions={
          <>
            <Button
              onClick={() =>
                run("report", async () => {
                  const text = await api.report(review.id);
                  downloadText(`partspilot-review-${review.id.slice(0, 8)}.md`, text);
                })
              }
              loading={busy === "report"}
              disabled={active}
            >
              <Download className="h-4 w-4" aria-hidden /> Report
            </Button>
            <Button onClick={() => setConfirm("rerun")} disabled={active || review.status === "PUBLISHED"}>
              <RefreshCw className="h-4 w-4" aria-hidden /> Re-run
            </Button>
            <Button variant="danger" onClick={() => setConfirm("delete")} disabled={active} aria-label="Delete review">
              <Trash2 className="h-4 w-4" aria-hidden />
            </Button>
          </>
        }
      />

      <div className="space-y-4">
        {actionError && <Alert>{actionError}</Alert>}
        {notice && <Alert tone="success">{notice}</Alert>}

        {/* Progress / summary */}
        <section className="card p-5">
          <Pipeline review={review} />
          {active ? (
            <p className="mt-4 text-sm text-muted">
              The agent is working on this repository. This page updates live. You can leave and come back.
            </p>
          ) : review.status === "FAILED" ? (
            <div className="mt-4">
              <Alert>{review.error_message ?? "The review failed."}</Alert>
              <Button className="mt-3" variant="primary" onClick={() => setConfirm("rerun")}>
                <RefreshCw className="h-4 w-4" aria-hidden /> Try again
              </Button>
            </div>
          ) : (
            <div className="mt-5 grid gap-5 md:grid-cols-[1fr_auto]">
              <div>
                <div className="flex flex-wrap items-center gap-2">
                  <span className="text-sm font-medium">Verdict</span>
                  <VerdictBadge verdict={review.verdict} />
                </div>
                {review.verdict_summary && <p className="mt-2 text-sm">{review.verdict_summary}</p>}
                {review.error_message && (
                  <div className="mt-3">
                    <Alert tone="warning">{review.error_message}</Alert>
                  </div>
                )}
              </div>
              <div className="space-y-1.5 md:min-w-56">
                <CheckStatus label="Build" value={review.build_status} />
                <CheckStatus label="Tests" value={review.test_status} />
                <div className="text-sm text-muted">
                  Type: <span className="text-text">{review.project_type ?? "—"}</span>
                </div>
                <div className="text-sm text-muted">
                  Reasoning: <span className="text-text">{String(meta.llm_mode ?? "—")}</span>
                </div>
              </div>
            </div>
          )}
        </section>

        {/* Human approval */}
        {!active && review.status !== "FAILED" && (
          <section className="card flex flex-wrap items-center gap-3 p-4">
            <div className="flex flex-wrap gap-2 text-sm">
              <Badge tone="warning">{counts.pending} to check</Badge>
              <Badge tone="success">{counts.approved} approved</Badge>
              <Badge>{counts.dropped} dropped</Badge>
            </div>
            <div className="ml-auto flex flex-wrap gap-2">
              {review.status === "AWAITING_REVIEWER" && (
                <>
                  {findings.some((f) => f.classification === "VERIFIED" && f.reviewer_status === "PENDING") && (
                    <Button onClick={approveAllVerified} loading={busy === "approve-verified"}>
                      <CheckCheck className="h-4 w-4" aria-hidden /> Approve all verified
                    </Button>
                  )}
                  <Button variant="danger" onClick={() => setConfirm("reject")}>
                    <ThumbsDown className="h-4 w-4" aria-hidden /> Reject review
                  </Button>
                  <Button variant="primary" onClick={() => setApproveOpen(true)}>
                    <ThumbsUp className="h-4 w-4" aria-hidden /> Approve review
                  </Button>
                </>
              )}
              {(review.status === "APPROVED" || review.status === "REJECTED") && (
                <Button
                  onClick={() => run("reopen", async () => setReview(await api.decide(review.id, "REQUEST_CHANGES")))}
                  loading={busy === "reopen"}
                >
                  <Undo2 className="h-4 w-4" aria-hidden /> Reopen
                </Button>
              )}
              {review.status === "APPROVED" && (
                <Button variant="primary" onClick={() => setConfirm("publish")} disabled={!isGithub}
                        title={isGithub ? undefined : "Sample projects can't be published; download the report instead"}>
                  <Send className="h-4 w-4" aria-hidden /> Publish to GitHub
                </Button>
              )}
            </div>
            {review.status === "APPROVED" && !isGithub && (
              <p className="w-full text-xs text-muted">Sample projects aren't on GitHub, so use “Report” to download the review instead.</p>
            )}
            {review.status === "PUBLISHED" && (
              <p className="w-full text-sm text-success">Published to GitHub. See the “GitHub issues” tab for links.</p>
            )}
          </section>
        )}

        {/* Tabs */}
        <div className="card">
          <div className="flex gap-1 overflow-x-auto border-b border-border px-2" role="tablist">
            {tabs.map(([key, label, count]) => (
              <button
                key={key}
                role="tab"
                aria-selected={tab === key}
                onClick={() => setTab(key)}
                className={`whitespace-nowrap border-b-2 px-3.5 py-3.5 text-sm font-medium transition-colors ${
                  tab === key
                    ? "border-[color:var(--neon-cyan)] text-text [text-shadow:0_0_12px_var(--neon-cyan)]"
                    : "border-transparent text-muted hover:text-text"
                }`}
              >
                {label}
                {count !== null && <span className="ml-1.5 text-xs text-muted">{count}</span>}
              </button>
            ))}
          </div>

          <div className="p-4">
            {tab === "findings" &&
              (active ? (
                <Spinner label="Findings appear when the agent finishes…" />
              ) : findings.length === 0 ? (
                <EmptyState title="No findings">The agent found nothing to report for this repository.</EmptyState>
              ) : (
                <div className="space-y-3">
                  <p className="text-xs text-muted">
                    <strong className="text-text">Verified</strong> findings are backed by a build/test log or code reference.{" "}
                    <strong className="text-text">Suggested</strong> ones are the agent's judgement. Only approved findings are posted.
                  </p>
                  {findings.map((f) => (
                    <FindingCard key={f.id} finding={f} editable={editable && review.status !== "PUBLISHED"} onUpdate={updateFinding} />
                  ))}
                </div>
              ))}

            {tab === "timeline" &&
              (review.events.length === 0 ? (
                <Spinner label="Waiting for the agent to start…" />
              ) : (
                <ol className="divide-y divide-border">
                  {review.events.map((e) => (
                    <EventRow key={e.id} event={e} />
                  ))}
                </ol>
              ))}

            {tab === "logs" &&
              (review.logs.length === 0 ? (
                <EmptyState title="No sandbox runs yet">Build and test output from the Docker sandbox shows up here.</EmptyState>
              ) : (
                <div className="space-y-4">
                  {review.logs.map((log, i) => (
                    <div key={log.id}>
                      <div className="mb-1.5 flex flex-wrap items-center gap-2 text-sm">
                        <span className="font-semibold">{humanize(log.stage)} attempt {review.logs.slice(0, i + 1).filter((l) => l.stage === log.stage).length}</span>
                        <Badge tone={log.exit_code === 0 ? "success" : log.is_env_failure ? "warning" : "danger"}>
                          exit {log.exit_code}
                        </Badge>
                        {log.is_env_failure && <Badge tone="warning">environment problem</Badge>}
                        <span className="text-xs text-muted">{duration(log.duration_ms)}</span>
                      </div>
                      <pre className="code-block max-h-96 overflow-y-auto">{(log.stdout + (log.stderr ? `\n${log.stderr}` : "")).trim() || "(no output)"}</pre>
                    </div>
                  ))}
                </div>
              ))}

            {tab === "bom" &&
              (review.bom_records.length === 0 ? (
                <EmptyState title="No BOM comparison">
                  This review had no bill of materials or hardware to compare (normal for software-only projects).
                </EmptyState>
              ) : (
                <div className="overflow-x-auto">
                  <table className="w-full text-sm">
                    <thead className="bg-white/[0.03] text-left text-xs uppercase tracking-wider text-muted">
                      <tr>
                        <th className="px-3 py-2 font-medium">Part</th>
                        <th className="px-3 py-2 font-medium">Used in code</th>
                        <th className="px-3 py-2 font-medium">Status</th>
                        <th className="px-3 py-2 font-medium">Where / details</th>
                      </tr>
                    </thead>
                    <tbody>
                      {review.bom_records.map((b) => (
                        <tr key={b.id} className="border-t border-border align-top">
                          <td className="px-3 py-2.5">
                            <div className="font-medium">{b.component_name}</div>
                            {b.part_number && b.part_number !== b.component_name && <div className="text-xs text-muted">{b.part_number}</div>}
                          </td>
                          <td className="px-3 py-2.5">{b.detected_in_code ? "Yes" : "No"}</td>
                          <td className="px-3 py-2.5">
                            <Badge tone={b.discrepancy_type === "NONE" ? "success" : "danger"}>
                              {b.discrepancy_type === "NONE" ? "OK" : humanize(b.discrepancy_type)}
                            </Badge>
                          </td>
                          <td className="px-3 py-2.5 text-xs text-muted">
                            {b.details && <div>{b.details}</div>}
                            {b.code_references.slice(0, 3).map((r, i) => (
                              <div key={i} className="font-mono">
                                {r.file}
                                {r.line ? `:${r.line}` : ""} {r.text ? `- ${r.text.slice(0, 80)}` : ""}
                              </div>
                            ))}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              ))}

            {tab === "issues" && (
              <div className="space-y-3">
                <Alert tone="info">
                  These are drafts. Only issues for approved findings, plus one review note, are posted, and only when you
                  click “Publish to GitHub” after approving the review.
                </Alert>
                {review.issue_drafts.length === 0 && <p className="text-sm text-muted">No drafts yet.</p>}
                {review.issue_drafts.map((d) => {
                  const f = findings.find((x) => x.id === d.finding_id);
                  const willPost = d.kind === "NOTE" || (f && (f.reviewer_status === "APPROVED" || f.reviewer_status === "MODIFIED"));
                  return (
                    <details key={d.id} className="rounded-xl border border-border bg-white/[0.02]">
                      <summary className="flex cursor-pointer flex-wrap items-center gap-2 px-3 py-2.5 text-sm">
                        <span className="font-medium">{d.title}</span>
                        {d.kind === "NOTE" && <Badge tone="primary">Review note</Badge>}
                        {d.published ? (
                          <a href={d.github_issue_url ?? "#"} target="_blank" rel="noreferrer" className="ml-auto inline-flex items-center gap-1 text-xs text-primary hover:underline">
                            Posted <ExternalLink className="h-3 w-3" />
                          </a>
                        ) : (
                          <span className="ml-auto text-xs text-muted">{willPost ? "Will be posted" : "Won't be posted (not approved)"}</span>
                        )}
                      </summary>
                      <div className="border-t border-border p-3">
                        <Markdown text={d.body} />
                      </div>
                    </details>
                  );
                })}
              </div>
            )}

            {tab === "note" &&
              (review.justification_report ? (
                <Markdown text={review.justification_report} />
              ) : (
                <p className="text-sm text-muted">The justification note is written when the agent finishes.</p>
              ))}
          </div>
        </div>
      </div>

      {/* Dialogs */}
      <Modal
        open={approveOpen}
        title="Approve review"
        onClose={() => setApproveOpen(false)}
        footer={
          <>
            <Button onClick={() => setApproveOpen(false)}>Cancel</Button>
            <Button
              variant="primary"
              loading={busy === "approve"}
              onClick={() =>
                run("approve", async () => {
                  setReview(await api.decide(review.id, "APPROVE", approveNotes, verdictOverride || null));
                  setApproveOpen(false);
                  setNotice(isGithub ? "Review approved. You can now publish it to GitHub." : "Review approved.");
                })
              }
            >
              Approve
            </Button>
          </>
        }
      >
        <div className="space-y-4 text-sm">
          {counts.pending > 0 && (
            <Alert tone="warning">
              {counts.pending} finding(s) are still pending. Pending findings are <strong>not</strong> posted. Approve the ones you agree with first.
            </Alert>
          )}
          <p className="text-muted">{counts.approved} approved finding(s) will become GitHub issues when you publish.</p>
          <div>
            <label className="label" htmlFor="verdict">Final verdict</label>
            <select id="verdict" className="input" value={verdictOverride} onChange={(e) => setVerdictOverride(e.target.value as Verdict | "")}>
              <option value="">Keep the agent's verdict ({humanize(review.verdict)})</option>
              <option value="PASS">Pass</option>
              <option value="CONDITIONAL_PASS">Conditional pass</option>
              <option value="FAIL">Fail</option>
            </select>
          </div>
          <div>
            <label className="label" htmlFor="notes">Reviewer notes (added to the review note)</label>
            <textarea id="notes" className="input min-h-24" value={approveNotes} onChange={(e) => setApproveNotes(e.target.value)} />
          </div>
        </div>
      </Modal>

      <ConfirmDialog
        open={confirm === "publish"}
        title="Publish to GitHub?"
        message={
          <>
            This opens <strong className="text-text">{counts.approved}</strong> issue(s) for the approved findings and one review-note
            issue on <strong className="text-text">{repoName(review.repo_url)}</strong>. Posted issues say they were drafted with AI
            assistance. This can't be undone from PartsPilot.
          </>
        }
        confirmLabel="Publish"
        loading={busy === "publish"}
        onConfirm={() =>
          run("publish", async () => {
            const result = await api.publish(review.id);
            setPublishResult(result);
            await load();
            setTab("issues");
          })
        }
        onClose={() => setConfirm(null)}
      />
      <ConfirmDialog
        open={confirm === "reject"}
        title="Reject this review?"
        message="Nothing will be posted to GitHub. You can reopen the review later."
        confirmLabel="Reject review"
        danger
        loading={busy === "reject"}
        onConfirm={() => run("reject", async () => setReview(await api.decide(review.id, "REJECT")))}
        onClose={() => setConfirm(null)}
      />
      <ConfirmDialog
        open={confirm === "rerun"}
        title="Run the review again?"
        message="Current findings, your decisions on them and the logs are replaced by a fresh run of the agent."
        confirmLabel="Re-run"
        loading={busy === "rerun"}
        onConfirm={() =>
          run("rerun", async () => {
            await api.rerunReview(review.id);
            await load();
          })
        }
        onClose={() => setConfirm(null)}
      />
      <ConfirmDialog
        open={confirm === "delete"}
        title="Delete this review?"
        message="The review, its findings and logs are deleted. Issues already posted on GitHub are not affected."
        confirmLabel="Delete"
        danger
        loading={busy === "delete"}
        onConfirm={() =>
          run("delete", async () => {
            await api.deleteReview(review.id);
            navigate("/", { replace: true });
          })
        }
        onClose={() => setConfirm(null)}
      />
      <Modal open={!!publishResult} title="Publish results" onClose={() => setPublishResult(null)}
             footer={<Button variant="primary" onClick={() => setPublishResult(null)}>Done</Button>}>
        {publishResult && (
          <div className="space-y-3 text-sm">
            {publishResult.published.length > 0 && (
              <ul className="space-y-1">
                {publishResult.published.map((p) => (
                  <li key={p.draft_id} className="flex items-center gap-2">
                    <CircleCheck className="h-4 w-4 shrink-0 text-success" aria-hidden />
                    <a href={p.url ?? "#"} target="_blank" rel="noreferrer" className="truncate text-primary hover:underline">{p.title}</a>
                  </li>
                ))}
              </ul>
            )}
            {publishResult.failed.map((p) => (
              <Alert key={p.draft_id}>
                {p.title}: {p.error}
              </Alert>
            ))}
          </div>
        )}
      </Modal>
    </>
  );
}
