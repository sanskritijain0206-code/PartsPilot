export type ReviewStatus =
  | 'PENDING'
  | 'CLONING'
  | 'ANALYZING'
  | 'BUILDING'
  | 'TESTING'
  | 'AUDITING'
  | 'AWAITING_REVIEWER'
  | 'APPROVED'
  | 'REJECTED'
  | 'PUBLISHED'
  | 'FAILED';

export type Verdict =
  | 'PASS'
  | 'PASS_WITH_WARNINGS'
  | 'CONDITIONAL_PASS'
  | 'NEEDS_REVISION'
  | 'FAIL'
  | 'INCONCLUSIVE';

export type FindingSeverity = 'CRITICAL' | 'HIGH' | 'MEDIUM' | 'LOW' | 'INFO';
export type FindingCategory =
  | 'FUNCTIONALITY'
  | 'BOM_HARDWARE'
  | 'BUILD'
  | 'TEST'
  | 'DEPENDENCY'
  | 'DOCUMENTATION'
  | 'SECURITY'
  | 'OTHER';

export type FindingClassification = 'VERIFIED' | 'SUGGESTED';
export type ReviewerStatus = 'PENDING' | 'APPROVED' | 'REJECTED' | 'MODIFIED';

export type EvidenceStatus =
  | 'SUPPORTED'
  | 'VERIFIED'
  | 'CONTRADICTED'
  | 'INSUFFICIENT_EVIDENCE';

export type BOMVerificationStatus =
  | 'VERIFIED'
  | 'MISMATCHED'
  | 'NOT_FOUND'
  | 'NEEDS_MANUAL_VERIFICATION';

export interface Finding {
  id: string;
  review_id: string;
  title: string;
  description: string;
  category: FindingCategory;
  classification: FindingClassification;
  severity: FindingSeverity;
  file_path?: string;
  line_number?: number;
  code_snippet?: string;
  evidence?: string;
  why_it_matters?: string;
  recommended_fix?: string;
  reviewer_status: ReviewerStatus;
  reviewer_notes?: string;
  created_at: string;
  updated_at: string;
}

export interface BOMRecord {
  id: string;
  review_id: string;
  component_name: string;
  part_number?: string;
  quantity: number;
  designator?: string;
  detected_in_code: boolean;
  code_references: any[];
  discrepancy_type: string;
  details?: string;
  created_at: string;
}

export interface BOMVerificationItem {
  component_name: string;
  part_number?: string;
  designator?: string;
  quantity: number;
  category: string;
  status: BOMVerificationStatus;
  pin_assignment?: string;
  code_references: any[];
  explanation: string;
  raw_source: string;
}

export interface BOMVerificationSummary {
  total_components: number;
  verified_count: number;
  mismatched_count: number;
  not_found_count: number;
  needs_manual_count: number;
  items: BOMVerificationItem[];
  source_files: string[];
}

export interface ExtractedClaim {
  claim_id: string;
  original_text: string;
  category: string;
  source_file: string;
  line_number?: number;
  keywords: string[];
}

export interface CodeEvidenceItem {
  file_path: string;
  line_number: number;
  line_end?: number;
  snippet: string;
  supports_claim: boolean;
  explanation: string;
}

export interface ClaimEvidenceResult {
  claim_id: string;
  claim_text: string;
  status: EvidenceStatus;
  confidence: number;
  evidence_items: CodeEvidenceItem[];
  reasoning: string;
  detected_placeholders: string[];
}

export interface GitHubIssueDraft {
  id: string;
  review_id: string;
  title: string;
  body: string;
  labels: string[];
  published: boolean;
  github_issue_url?: string;
  created_at: string;
  published_at?: string;
}

export interface ExecutionLog {
  id: string;
  stage: string;
  exit_code?: number;
  stdout: string;
  stderr: string;
  duration_ms?: number;
  is_env_failure: boolean;
  created_at: string;
}

export interface ReviewSummary {
  id: string;
  repo_url: string;
  commit_sha?: string;
  status: ReviewStatus;
  project_type?: string;
  build_status: string;
  test_status: string;
  verdict?: Verdict;
  verdict_summary?: string;
  findings_count: number;
  created_at: string;
  updated_at: string;
}

export interface ReviewDetail extends ReviewSummary {
  justification_report?: string;
  error_message?: string;
  raw_metadata?: Record<string, any>;
  findings: Finding[];
  logs: ExecutionLog[];
  bom_records: BOMRecord[];
  issue_drafts: GitHubIssueDraft[];
}

export interface ReviewProgress {
  review_id: string;
  status: ReviewStatus;
  current_stage: string;
  completed_stages: string[];
  total_stages: number;
  percent_complete: number;
  latest_message: string;
  build_status: string;
  test_status: string;
  verdict?: Verdict;
}

export interface ReviewReport {
  review_id: string;
  repo_url: string;
  project_type?: string;
  verdict?: Verdict;
  verdict_summary?: string;
  justification_report?: string;
  findings: Finding[];
  bom_summary?: BOMVerificationSummary;
  build_test_report?: any;
  issue_drafts: any[];
}

export interface HealthStatus {
  status: string;
  app_name: string;
  environment: string;
  database: string;
  docker: string;
  llm_provider: string;
  llm_model: string;
  github_token_configured: boolean;
}

// =============================================================================
// PARTSPILOT HARDWARE PLATFORM TYPES
// =============================================================================

export type FeasibilityCategory =
  | 'VERIFIED_FEASIBLE'
  | 'CONDITIONALLY_FEASIBLE'
  | 'NOT_FEASIBLE';

export type CheckResult = 'PASS' | 'FAIL' | 'WARNING' | 'UNKNOWN';
export type CheckSeverity = 'INFO' | 'LOW' | 'MEDIUM' | 'HIGH' | 'CRITICAL';

export interface InventoryItem {
  id: string;
  component_name: string;
  category: string;
  model?: string;
  quantity: number;
  voltage_min?: number;
  voltage_max?: number;
  logic_voltage?: number;
  current_draw_ma?: number;
  requires_external_power: boolean;
  interfaces: string[];
  pin_count?: number;
  pin_definitions: Record<string, string>;
  datasheet_url?: string;
  notes?: string;
  spec_status: 'USER_PROVIDED' | 'VERIFIED_DATASHEET' | 'INFERRED' | 'UNKNOWN';
  created_at: string;
  updated_at: string;
}

export interface CatalogItem {
  catalog_id: string;
  name: string;
  aliases: string[];
  category: string;
  manufacturer?: string;
  model?: string;
  voltage_min: number;
  voltage_max: number;
  logic_voltage: number;
  is_5v_tolerant: boolean;
  current_draw_ma: number;
  requires_external_power: boolean;
  interfaces: string[];
  i2c_addresses: string[];
  pin_count?: number;
  pin_definitions: Record<string, string>;
  required_libraries: string[];
  limitations: string[];
  datasheet_reference: string;
  notes?: string;
}

export interface WiringConnection {
  component: string;
  component_pin: string;
  board_pin: string;
  wire_type: string;
  electrical_note?: string;
}

export interface CompatibilityCheck {
  id?: string;
  check_category: string;
  check_name: string;
  result: CheckResult;
  evidence: string;
  explanation: string;
  severity: CheckSeverity;
  required_correction?: string;
}

export interface OnePartAwayDetails {
  missing_component: string;
  category: string;
  required_specs: string;
  why_needed: string;
  suggested_alternatives: string[];
}

export interface ProjectCandidate {
  id: string;
  title: string;
  description: string;
  working_principle: string;
  target_board: string;
  difficulty: 'BEGINNER' | 'INTERMEDIATE' | 'ADVANCED';
  estimated_complexity: 'LOW' | 'MEDIUM' | 'HIGH';
  required_components: Array<{
    name: string;
    quantity: number;
    category?: string;
    notes?: string;
  }>;
  available_components: Array<{
    name: string;
    quantity: number;
    available_quantity?: number;
  }>;
  missing_components: Array<{
    name: string;
    quantity: number;
    notes?: string;
  }>;
  is_one_part_away: boolean;
  one_part_away_details?: OnePartAwayDetails;
  feasibility_category: FeasibilityCategory;
  ranking_score: number;
  ranking_reasons: string[];
  wiring_plan: WiringConnection[];
  safety_warnings: string[];
  generated_code?: string;
  required_libraries: string[];
  build_status: 'PENDING' | 'SUCCESS' | 'FAILED' | 'SKIPPED';
  build_stdout?: string;
  build_stderr?: string;
  repair_attempts: number;
  repair_history: Array<{
    attempt: number;
    action: string;
    status: string;
    error_sample?: string;
    fix_description?: string;
    note?: string;
  }>;
  reviewer_approved: boolean;
  reviewer_notes?: string;
  is_saved: boolean;
  created_at: string;
  updated_at: string;
  compatibility_checks: CompatibilityCheck[];
}

export interface ProjectGenerateResponse {
  generated_count: number;
  projects: ProjectCandidate[];
  one_part_away_projects: ProjectCandidate[];
}

export interface ProjectBuildResponse {
  project_id: string;
  build_status: string;
  exit_code?: number;
  build_stdout: string;
  build_stderr: string;
  repair_attempts: number;
  success: boolean;
}

export interface ProjectReportResponse {
  project_id: string;
  title: string;
  verdict: string;
  feasibility_category: string;
  reviewer_approved: boolean;
  summary: string;
  required_components: Array<{ name: string; quantity: number }>;
  wiring_plan: WiringConnection[];
  safety_warnings: string[];
  compatibility_checks: CompatibilityCheck[];
  generated_code?: string;
  build_status: string;
  markdown_report: string;
}
