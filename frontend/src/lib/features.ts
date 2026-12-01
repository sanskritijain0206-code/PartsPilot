// One neon colour + icon per feature, used everywhere so each part of the agent is recognisable.
import {
  BookOpenCheck,
  Cpu,
  FlaskConical,
  FolderGit2,
  ListChecks,
  Radar,
  ScanSearch,
  Send,
  ShieldCheck,
  Sparkles,
  Wrench,
  type LucideIcon,
} from "lucide-react";

export type Neon = "blue" | "orange" | "green" | "yellow" | "purple" | "red" | "cyan";

export const neonVar = (n: Neon) => `var(--neon-${n})`;

export interface StepStyle {
  label: string;
  icon: LucideIcon;
  neon: Neon;
}

// Agent pipeline steps (matches the backend's event steps)
export const STEPS: Record<string, StepStyle> = {
  CLONE: { label: "Clone", icon: FolderGit2, neon: "cyan" },
  INVENTORY: { label: "Inventory", icon: ScanSearch, neon: "blue" },
  PLAN: { label: "Plan", icon: Radar, neon: "blue" },
  CLAIMS: { label: "README claims", icon: BookOpenCheck, neon: "yellow" },
  BUILD: { label: "Build", icon: Wrench, neon: "orange" },
  TEST: { label: "Tests", icon: FlaskConical, neon: "green" },
  VERIFY: { label: "Verify claims", icon: ShieldCheck, neon: "yellow" },
  BOM: { label: "BOM vs code", icon: Cpu, neon: "purple" },
  DRAFT: { label: "Draft", icon: Sparkles, neon: "blue" },
  NOTIFY: { label: "n8n", icon: Send, neon: "cyan" },
};

export const PIPELINE_ORDER = ["CLONE", "INVENTORY", "PLAN", "CLAIMS", "BUILD", "TEST", "VERIFY", "BOM", "DRAFT"];

// Finding categories
export const CATEGORY_NEON: Record<string, Neon> = {
  BUILD: "orange",
  TEST: "green",
  README_CLAIM: "yellow",
  BOM_HARDWARE: "purple",
  DEPENDENCY: "orange",
  SECURITY: "red",
};

export const FindingsIcon = ListChecks;
