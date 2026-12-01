import { Brain, Check, ChevronDown, ChevronRight, FileCode, Pencil, RotateCcw, X } from "lucide-react";
import { useState } from "react";
import { humanize } from "../lib/format";
import type { Finding, Severity } from "../lib/types";
import { ClassificationBadge, DecisionBadge, SeverityBadge } from "./badges";
import Markdown from "./Markdown";
import { Alert, Badge, Button, Modal, NeonIcon } from "./ui";
import { BookOpenCheck, Cpu, FlaskConical, ShieldAlert, Wrench as WrenchIcon } from "lucide-react";
import { CATEGORY_NEON } from "../lib/features";

const CATEGORY_ICON = {
  BUILD: WrenchIcon,
  TEST: FlaskConical,
  README_CLAIM: BookOpenCheck,
  BOM_HARDWARE: Cpu,
  DEPENDENCY: WrenchIcon,
  SECURITY: ShieldAlert,
} as const;

const SEVERITIES: Severity[] = ["INFO", "LOW", "MEDIUM", "HIGH", "CRITICAL"];

export default function FindingCard({
  finding,
  editable,
  onUpdate,
}: {
  finding: Finding;
  editable: boolean;
  onUpdate: (id: string, data: Partial<Finding>) => Promise<void>;
}) {
  const [showEvidence, setShowEvidence] = useState(false);
  const [editing, setEditing] = useState(false);
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [draft, setDraft] = useState({
    title: finding.title,
    description: finding.description,
    severity: finding.severity,
    reviewer_notes: finding.reviewer_notes ?? "",
  });

  const act = async (label: string, data: Partial<Finding>) => {
    setBusy(label);
    setError(null);
    try {
      await onUpdate(finding.id, data);
      return true;
    } catch (e) {
      setError(e instanceof Error ? e.message : "Update failed.");
      return false;
    } finally {
      setBusy(null);
    }
  };

  const saveEdit = async () => {
    const ok = await act("save", {
      title: draft.title.trim(),
      description: draft.description.trim(),
      severity: draft.severity,
      reviewer_notes: draft.reviewer_notes,
      reviewer_status: "MODIFIED",
    });
    if (ok) setEditing(false);
  };

  const dropped = finding.reviewer_status === "REJECTED";

  return (
    <article className={`card p-4 transition-shadow hover:shadow-[0_0_30px_-14px_var(--neon-blue)] ${dropped ? "opacity-55" : ""}`}>
      <div className="flex flex-wrap items-start gap-3">
        <NeonIcon
          icon={CATEGORY_ICON[finding.category as keyof typeof CATEGORY_ICON] ?? ShieldAlert}
          neon={CATEGORY_NEON[finding.category] ?? "blue"}
          size={36}
          state={dropped ? "dim" : "on"}
        />
        <h3 className={`min-w-0 flex-1 pt-1.5 font-medium ${dropped ? "line-through" : ""}`}>{finding.title}</h3>
        <DecisionBadge value={finding.reviewer_status} />
      </div>
      <div className="mt-2 flex flex-wrap items-center gap-1.5">
        <SeverityBadge severity={finding.severity} />
        <ClassificationBadge value={finding.classification} />
        <Badge>{humanize(finding.category)}</Badge>
        {finding.file_path && (
          <span className="inline-flex items-center gap-1 font-mono text-xs text-muted">
            <FileCode className="h-3 w-3" aria-hidden />
            {finding.file_path}
            {finding.line_number ? `:${finding.line_number}` : ""}
          </span>
        )}
      </div>

      <div className="mt-3 text-text">
        <Markdown text={finding.description} />
      </div>

      {finding.memory_hint && (
        <div className="mt-3 flex items-center gap-2 rounded-xl border border-[color:color-mix(in_srgb,var(--neon-purple)_40%,transparent)] bg-[color:color-mix(in_srgb,var(--neon-purple)_12%,transparent)] px-3 py-2 text-xs text-[color:var(--neon-purple)]">
          <Brain className="h-3.5 w-3.5 shrink-0" aria-hidden /> {finding.memory_hint}
        </div>
      )}
      {finding.reviewer_notes && (
        <p className="mt-3 text-sm">
          <span className="font-medium">Your note:</span> <span className="text-muted">{finding.reviewer_notes}</span>
        </p>
      )}

      {(finding.evidence || finding.code_snippet) && (
        <div className="mt-3">
          <button
            className="inline-flex items-center gap-1 text-xs font-medium text-muted hover:text-text"
            onClick={() => setShowEvidence((v) => !v)}
            aria-expanded={showEvidence}
          >
            {showEvidence ? <ChevronDown className="h-3.5 w-3.5" /> : <ChevronRight className="h-3.5 w-3.5" />}
            Evidence
          </button>
          {showEvidence && (
            <div className="mt-2 space-y-2">
              {finding.code_snippet && <pre className="code-block">{finding.code_snippet}</pre>}
              {finding.evidence && <pre className="code-block max-h-80 overflow-y-auto">{finding.evidence}</pre>}
            </div>
          )}
        </div>
      )}

      {error && (
        <div className="mt-3">
          <Alert>{error}</Alert>
        </div>
      )}

      {editable && (
        <div className="mt-4 flex flex-wrap gap-2 border-t border-border pt-3">
          {finding.reviewer_status !== "APPROVED" && finding.reviewer_status !== "MODIFIED" && (
            <Button size="sm" variant="success" loading={busy === "approve"} onClick={() => act("approve", { reviewer_status: "APPROVED" })}>
              <Check className="h-3.5 w-3.5" aria-hidden /> Approve
            </Button>
          )}
          <Button size="sm" onClick={() => setEditing(true)} disabled={!!busy}>
            <Pencil className="h-3.5 w-3.5" aria-hidden /> Edit
          </Button>
          {finding.reviewer_status !== "REJECTED" && (
            <Button size="sm" variant="danger" loading={busy === "drop"} onClick={() => act("drop", { reviewer_status: "REJECTED" })}>
              <X className="h-3.5 w-3.5" aria-hidden /> Drop
            </Button>
          )}
          {finding.reviewer_status !== "PENDING" && (
            <Button size="sm" variant="ghost" loading={busy === "reset"} onClick={() => act("reset", { reviewer_status: "PENDING" })}>
              <RotateCcw className="h-3.5 w-3.5" aria-hidden /> Undo
            </Button>
          )}
        </div>
      )}

      <Modal
        open={editing}
        title="Edit finding"
        onClose={() => setEditing(false)}
        footer={
          <>
            <Button onClick={() => setEditing(false)}>Cancel</Button>
            <Button variant="primary" loading={busy === "save"} onClick={saveEdit}
                    disabled={!draft.title.trim() || !draft.description.trim()}>
              Save &amp; approve
            </Button>
          </>
        }
      >
        <div className="space-y-4">
          <div>
            <label className="label" htmlFor={`t-${finding.id}`}>Title</label>
            <input id={`t-${finding.id}`} className="input" value={draft.title} maxLength={256}
                   onChange={(e) => setDraft({ ...draft, title: e.target.value })} />
          </div>
          <div>
            <label className="label" htmlFor={`d-${finding.id}`}>Description (becomes the GitHub issue text)</label>
            <textarea id={`d-${finding.id}`} className="input min-h-36" value={draft.description}
                      onChange={(e) => setDraft({ ...draft, description: e.target.value })} />
          </div>
          <div>
            <label className="label" htmlFor={`s-${finding.id}`}>Severity</label>
            <select id={`s-${finding.id}`} className="input" value={draft.severity}
                    onChange={(e) => setDraft({ ...draft, severity: e.target.value as Severity })}>
              {SEVERITIES.map((s) => (
                <option key={s} value={s}>{humanize(s)}</option>
              ))}
            </select>
          </div>
          <div>
            <label className="label" htmlFor={`n-${finding.id}`}>Note for the author (optional)</label>
            <input id={`n-${finding.id}`} className="input" value={draft.reviewer_notes}
                   onChange={(e) => setDraft({ ...draft, reviewer_notes: e.target.value })} />
          </div>
        </div>
      </Modal>
    </article>
  );
}
