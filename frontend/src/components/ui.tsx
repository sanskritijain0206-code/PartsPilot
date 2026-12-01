// Shared UI building blocks. Styling comes from theme.css variables via Tailwind utilities.
import { Loader2, X, type LucideIcon } from "lucide-react";
import { useEffect, type ButtonHTMLAttributes, type CSSProperties, type ReactNode } from "react";
import { neonVar, type Neon } from "../lib/features";

type Variant = "primary" | "secondary" | "danger" | "ghost" | "success";

const variants: Record<Variant, string> = {
  primary: "btn-gradient text-primary-fg border-transparent",
  secondary:
    "bg-white/5 text-text border-border hover:border-[color:var(--primary)] hover:bg-primary-soft hover:shadow-[0_0_18px_-6px_var(--primary)]",
  danger:
    "bg-transparent text-danger border-[color:color-mix(in_srgb,var(--neon-red)_45%,transparent)] hover:bg-danger-soft hover:shadow-[0_0_18px_-4px_var(--neon-red)]",
  success:
    "bg-success-soft text-success border-[color:color-mix(in_srgb,var(--neon-green)_45%,transparent)] hover:shadow-[0_0_18px_-4px_var(--neon-green)]",
  ghost: "bg-transparent text-muted border-transparent hover:bg-white/5 hover:text-text",
};

export function Button({
  variant = "secondary",
  loading = false,
  size = "md",
  className = "",
  children,
  disabled,
  ...props
}: ButtonHTMLAttributes<HTMLButtonElement> & { variant?: Variant; loading?: boolean; size?: "sm" | "md" }) {
  const sizing = size === "sm" ? "px-3 py-1.5 text-xs" : "px-4 py-2 text-sm";
  return (
    <button
      className={`inline-flex items-center justify-center gap-1.5 rounded-full border font-medium transition-all duration-200 disabled:cursor-not-allowed disabled:opacity-45 ${sizing} ${variants[variant]} ${className}`}
      disabled={disabled || loading}
      {...props}
    >
      {loading && <Loader2 className="h-4 w-4 animate-spin" aria-hidden />}
      {children}
    </button>
  );
}

type Tone = "neutral" | "primary" | "success" | "warning" | "danger" | "info";
const tones: Record<Tone, string> = {
  neutral: "bg-white/5 text-muted border-white/10",
  primary: "bg-primary-soft text-[color:var(--neon-blue)] border-[color:color-mix(in_srgb,var(--neon-blue)_35%,transparent)]",
  success: "bg-success-soft text-success border-[color:color-mix(in_srgb,var(--neon-green)_35%,transparent)]",
  warning: "bg-warning-soft text-warning border-[color:color-mix(in_srgb,var(--neon-yellow)_35%,transparent)]",
  danger: "bg-danger-soft text-danger border-[color:color-mix(in_srgb,var(--neon-red)_35%,transparent)]",
  info: "bg-info-soft text-info border-[color:color-mix(in_srgb,var(--neon-cyan)_35%,transparent)]",
};

export function Badge({ tone = "neutral", children, title }: { tone?: Tone; children: ReactNode; title?: string }) {
  return (
    <span
      title={title}
      className={`inline-flex items-center gap-1 whitespace-nowrap rounded-full border px-2.5 py-0.5 text-xs font-medium ${tones[tone]}`}
    >
      {children}
    </span>
  );
}

export function Spinner({ label }: { label?: string }) {
  return (
    <div className="flex items-center justify-center gap-2 py-10 text-sm text-muted" role="status">
      <Loader2 className="h-5 w-5 animate-spin" aria-hidden />
      {label ?? "Loading…"}
    </div>
  );
}

export function Alert({ tone = "danger", children }: { tone?: Exclude<Tone, "neutral" | "primary">; children: ReactNode }) {
  const map = {
    danger: "bg-danger-soft text-danger border-[color:color-mix(in_srgb,var(--neon-red)_35%,transparent)]",
    warning: "bg-warning-soft text-warning border-[color:color-mix(in_srgb,var(--neon-yellow)_35%,transparent)]",
    success: "bg-success-soft text-success border-[color:color-mix(in_srgb,var(--neon-green)_35%,transparent)]",
    info: "bg-info-soft text-info border-[color:color-mix(in_srgb,var(--neon-cyan)_35%,transparent)]",
  };
  return (
    <div role="alert" className={`rounded-xl border px-3.5 py-2.5 text-sm ${map[tone]}`}>
      {children}
    </div>
  );
}

export function EmptyState({ icon, title, children }: { icon?: ReactNode; title: string; children?: ReactNode }) {
  return (
    <div className="card flex flex-col items-center gap-3 px-6 py-12 text-center">
      {icon && <div>{icon}</div>}
      <h3 className="font-semibold">{title}</h3>
      {children && <div className="max-w-md text-sm text-muted">{children}</div>}
    </div>
  );
}

export function Modal({
  open,
  title,
  onClose,
  children,
  footer,
}: {
  open: boolean;
  title: string;
  onClose: () => void;
  children: ReactNode;
  footer?: ReactNode;
}) {
  useEffect(() => {
    if (!open) return;
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && onClose();
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [open, onClose]);

  if (!open) return null;
  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-[#030817]/75 p-4 backdrop-blur-sm" onMouseDown={onClose}>
      <div
        role="dialog"
        aria-modal="true"
        aria-label={title}
        className="w-full max-w-lg rounded-[var(--radius)] border border-border bg-surface-solid shadow-[0_0_60px_-20px_var(--primary)]"
        onMouseDown={(e) => e.stopPropagation()}
      >
        <div className="flex items-center justify-between border-b border-border px-5 py-3.5">
          <h2 className="font-semibold">{title}</h2>
          <button onClick={onClose} className="rounded-full p-1 text-muted hover:bg-white/10 hover:text-text" aria-label="Close">
            <X className="h-4 w-4" />
          </button>
        </div>
        <div className="px-5 py-4">{children}</div>
        {footer && <div className="flex justify-end gap-2 border-t border-border px-5 py-3">{footer}</div>}
      </div>
    </div>
  );
}

export function ConfirmDialog({
  open,
  title,
  message,
  confirmLabel = "Confirm",
  danger = false,
  loading = false,
  onConfirm,
  onClose,
}: {
  open: boolean;
  title: string;
  message: ReactNode;
  confirmLabel?: string;
  danger?: boolean;
  loading?: boolean;
  onConfirm: () => void;
  onClose: () => void;
}) {
  return (
    <Modal
      open={open}
      title={title}
      onClose={onClose}
      footer={
        <>
          <Button onClick={onClose}>Cancel</Button>
          <Button variant={danger ? "danger" : "primary"} loading={loading} onClick={onConfirm}>
            {confirmLabel}
          </Button>
        </>
      }
    >
      <div className="text-sm text-muted">{message}</div>
    </Modal>
  );
}

export function PageHeader({ title, subtitle, actions }: { title: ReactNode; subtitle?: ReactNode; actions?: ReactNode }) {
  return (
    <div className="mb-6 flex flex-wrap items-start justify-between gap-3">
      <div className="min-w-0">
        <h1 className="gradient-text text-2xl font-semibold tracking-tight sm:text-3xl">{title}</h1>
        {subtitle && <div className="mt-1 text-sm text-muted">{subtitle}</div>}
      </div>
      {actions && <div className="flex flex-wrap items-center gap-2">{actions}</div>}
    </div>
  );
}

/** Glowing neon ring with an icon inside (the "superhero badge" look). */
export function NeonIcon({
  icon: Icon,
  neon = "blue",
  size = 44,
  state = "on",
  className = "",
  title,
}: {
  icon: LucideIcon;
  neon?: Neon;
  size?: number;
  state?: "on" | "dim" | "active";
  className?: string;
  title?: string;
}) {
  const style = { "--ring": neonVar(neon), width: size, height: size } as CSSProperties;
  const stateClass = state === "dim" ? "is-dim" : state === "active" ? "is-active" : "";
  return (
    <span className={`neon-ring shrink-0 ${stateClass} ${className}`} style={style} title={title} aria-hidden={!title}>
      <Icon style={{ width: size * 0.46, height: size * 0.46 }} strokeWidth={2.2} />
    </span>
  );
}
