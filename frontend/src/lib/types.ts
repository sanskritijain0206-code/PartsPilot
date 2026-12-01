// Types mirroring the FastAPI response schemas (backend/app/schemas).

export interface User {
  id: string;
  email: string;
  full_name: string;
  rubric: string | null;
  created_at: string;
}

export interface TokenResponse {
  access_token: string;
  token_type: string;
  expires_at: string;
  user: User;
}

export type ReviewStatus =
  | "PENDING"
  | "CLONING"
  | "ANALYZING"
  | "BUILDING"
  | "TESTING"
  | "AUDITING"
  | "AWAITING_REVIEWER"
  | "APPROVED"
  | "REJECTED"
  | "PUBLISHED"
  | "FAILED";

export type Verdict = "PASS" | "CONDITIONAL_PASS" | "FAIL";
export type Severity = "INFO" | "LOW" | "MEDIUM" | "HIGH" | "CRITICAL";
export type Classification = "VERIFIED" | "SUGGESTED";
export type ReviewerStatus = "PENDING" | "APPROVED" | "REJECTED" | "MODIFIED";

export interface ReviewSummary {
  id: string;
  repo_url: string;
  commit_sha: string | null;
  status: ReviewStatus;
  project_type: string | null;
  build_status: string | null;
  test_status: string | null;
  verdict: Verdict | null;
  verdict_summary: string | null;
  current_step: string | null;
  error_message: string | null;
  submitter_name: string | null;
  submitter_email: string | null;
  source: "web" | "n8n" | "api" | string;
  findings_count: number;
  pending_count: number;
  created_at: string;
  updated_at: string;
}

export interface Finding {
  id: string;
  review_id: string;
  title: string;
  description: string;
  category: string;
  classification: Classification;
  severity: Severity;
  file_path: string | null;
  line_number: number | null;
  code_snippet: string | null;
  evidence: string | null;
  reviewer_status: ReviewerStatus;
  reviewer_notes: string | null;
  memory_hint: string | null;
  created_at: string;
  updated_at: string;
}

export interface AgentEvent {
  id: string;
  sequence: number;
  step: string;
  level: "INFO" | "SUCCESS" | "WARNING" | "ERROR";
  message: string;
  created_at: string;
}

export interface ExecutionLog {
  id: string;
  stage: string;
  exit_code: number | null;
  stdout: string;
  stderr: string;
  duration_ms: number | null;
  is_env_failure: boolean;
  created_at: string;
}

export interface BOMRecord {
  id: string;
  component_name: string;
  part_number: string | null;
  quantity: number | null;
  designator: string | null;
  detected_in_code: boolean;
  code_references: { file?: string; line?: number; text?: string }[];
  discrepancy_type: string;
  details: string | null;
}

export interface IssueDraft {
  id: string;
  review_id: string;
  finding_id: string | null;
  kind: "ISSUE" | "NOTE";
  title: string;
  body: string;
  labels: string[];
  published: boolean;
  github_issue_url: string | null;
  created_at: string;
  published_at: string | null;
}

export interface ReviewDetail extends Omit<ReviewSummary, "findings_count" | "pending_count"> {
  justification_report: string | null;
  raw_metadata: Record<string, unknown> | null;
  rubric: string | null;
  events: AgentEvent[];
  findings: Finding[];
  logs: ExecutionLog[];
  bom_records: BOMRecord[];
  issue_drafts: IssueDraft[];
}

export interface SampleProject {
  name: string;
  url: string;
  description: string;
}

export interface PublishResult {
  review_id: string;
  published: { draft_id: string; title: string; kind: string; url: string | null }[];
  failed: { draft_id: string; title: string; kind: string; error: string | null }[];
}

export interface Health {
  status: string;
  database: string;
  docker: string;
  runner_images: Record<string, boolean>;
  llm_provider: string;
  llm_model: string;
  llm_ready: boolean;
  github_token_configured: boolean;
  agent_enabled: boolean;
  n8n_webhook_configured: boolean;
}

export interface ApiKeyInfo {
  id: string;
  name: string;
  prefix: string;
  created_at: string;
  last_used_at: string | null;
}

export interface IntegrationStatus {
  n8n_webhook_configured: boolean;
  n8n_webhook_url: string | null;
  webhook_token_configured: boolean;
  app_base_url: string;
}

export const ACTIVE_STATUSES: ReviewStatus[] = ["PENDING", "CLONING", "ANALYZING", "BUILDING", "TESTING", "AUDITING"];
