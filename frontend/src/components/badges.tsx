import { FlaskConical, Lightbulb, Loader2, ShieldCheck, Wrench } from "lucide-react";
import { humanize } from "../lib/format";
import type { Classification, ReviewStatus, ReviewerStatus, Severity, Verdict } from "../lib/types";
import { ACTIVE_STATUSES } from "../lib/types";
import { Badge, NeonIcon } from "./ui";

export function StatusBadge({ status, step }: { status: ReviewStatus; step?: string | null }) {
  if (ACTIVE_STATUSES.includes(status)) {
    return (
      <Badge tone="info">
        <Loader2 className="h-3 w-3 animate-spin" aria-hidden />
        {humanize(status)}
        {step && status !== "PENDING" ? ` · ${humanize(step)}` : ""}
      </Badge>
    );
  }
  const tone = {
    AWAITING_REVIEWER: "warning",
    APPROVED: "primary",
    PUBLISHED: "success",
    REJECTED: "neutral",
    FAILED: "danger",
  }[status as string] as "warning" | "primary" | "success" | "neutral" | "danger";
  const label = status === "AWAITING_REVIEWER" ? "Needs your review" : humanize(status);
  return <Badge tone={tone ?? "neutral"}>{label}</Badge>;
}

export function VerdictBadge({ verdict }: { verdict: Verdict | null }) {
  if (!verdict) return <span className="text-sm text-muted">—</span>;
  const map = {
    PASS: { tone: "success", label: "Pass" },
    CONDITIONAL_PASS: { tone: "warning", label: "Conditional pass" },
    FAIL: { tone: "danger", label: "Fail" },
  } as const;
  return <Badge tone={map[verdict].tone}>{map[verdict].label}</Badge>;
}

export function SeverityBadge({ severity }: { severity: Severity }) {
  const tone = { INFO: "neutral", LOW: "info", MEDIUM: "warning", HIGH: "danger", CRITICAL: "danger" }[severity] as
    | "neutral"
    | "info"
    | "warning"
    | "danger";
  return <Badge tone={tone}>{humanize(severity)}</Badge>;
}

export function ClassificationBadge({ value }: { value: Classification }) {
  return value === "VERIFIED" ? (
    <Badge tone="success" title="Backed by a build/test log or a code reference">
      <ShieldCheck className="h-3 w-3" aria-hidden /> Verified
    </Badge>
  ) : (
    <Badge tone="neutral" title="The agent's judgement only - double-check before approving">
      <Lightbulb className="h-3 w-3" aria-hidden /> Suggested
    </Badge>
  );
}

export function DecisionBadge({ value }: { value: ReviewerStatus }) {
  const map = {
    PENDING: { tone: "neutral", label: "Pending" },
    APPROVED: { tone: "success", label: "Approved" },
    MODIFIED: { tone: "primary", label: "Edited & approved" },
    REJECTED: { tone: "danger", label: "Dropped" },
  } as const;
  return <Badge tone={map[value].tone}>{map[value].label}</Badge>;
}

export function CheckStatus({ label, value }: { label: string; value: string | null }) {
  const good = value === "SUCCESS" || value === "PASSED";
  const bad = value === "FAILED";
  const tone = good ? "text-success" : bad ? "text-danger" : value === "PENDING" || !value ? "text-muted" : "text-warning";
  const Icon = label === "Tests" ? FlaskConical : Wrench;
  const neon = good ? "green" : bad ? "red" : value === "PENDING" || !value ? "blue" : "yellow";
  return (
    <div className="flex items-center gap-2.5">
      <NeonIcon icon={Icon} neon={neon} size={28} state={value === "PENDING" || !value ? "dim" : "on"} />
      <span className="text-sm text-muted">{label}</span>
      <span className={`text-sm font-medium ${tone}`}>{humanize(value)}</span>
    </div>
  );
}
