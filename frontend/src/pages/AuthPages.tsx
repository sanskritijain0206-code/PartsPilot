import { useState, type FormEvent, type ReactNode } from "react";
import { Link, Navigate, useLocation, useNavigate } from "react-router-dom";
import { useAuth } from "../auth/AuthContext";
import { BookOpenCheck, Cpu, FlaskConical, ShieldCheck, Wrench } from "lucide-react";
import Backdrop from "../components/Backdrop";
import { Logo } from "../components/Layout";
import { Alert, Button, NeonIcon } from "../components/ui";

const HERO_FEATURES = [
  { icon: Wrench, neon: "orange", label: "Builds it" },
  { icon: FlaskConical, neon: "green", label: "Runs tests" },
  { icon: BookOpenCheck, neon: "yellow", label: "Checks README" },
  { icon: Cpu, neon: "purple", label: "Audits BOM" },
  { icon: ShieldCheck, neon: "blue", label: "You approve" },
] as const;

function AuthShell({ title, subtitle, children, footer }: { title: string; subtitle: string; children: ReactNode; footer: ReactNode }) {
  return (
    <div className="relative min-h-screen">
      <Backdrop intensity="hero" />
      <div className="mx-auto grid min-h-screen max-w-6xl items-center gap-12 px-6 py-10 lg:grid-cols-[1.15fr_1fr]">
        <section className="hidden lg:block">
          <Logo />
          <h1 className="mt-10 text-5xl font-semibold leading-[1.1] xl:text-6xl">
            <span className="gradient-text">Review every project</span>
            <br />
            <span className="text-text">like a pro.</span>
          </h1>
          <p className="mt-5 max-w-md text-lg text-muted">
            An AI agent that builds the code, runs the tests, checks the README and the parts list, and drafts the review.
            You stay in control of what gets posted.
          </p>
          <ul className="mt-10 flex flex-wrap gap-6">
            {HERO_FEATURES.map((f) => (
              <li key={f.label} className="flex flex-col items-center gap-2 text-xs font-medium text-muted">
                <NeonIcon icon={f.icon} neon={f.neon} size={56} className="is-hoverable" />
                {f.label}
              </li>
            ))}
          </ul>
        </section>
        <section className="flex flex-col items-center">
          <div className="mb-8 lg:hidden">
            <Logo />
          </div>
          <div className="card w-full max-w-sm p-7 shadow-[0_0_70px_-25px_var(--primary)]">
            <h2 className="text-2xl font-semibold">{title}</h2>
            <p className="mb-6 mt-1 text-sm text-muted">{subtitle}</p>
            {children}
          </div>
          <p className="mt-5 text-sm text-muted">{footer}</p>
        </section>
      </div>
    </div>
  );
}

export function LoginPage() {
  const { user, signIn } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const from = (location.state as { from?: string } | null)?.from ?? "/";

  if (user) return <Navigate to={from} replace />;

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    setError(null);
    setBusy(true);
    try {
      await signIn(email.trim(), password);
      navigate(from, { replace: true });
    } catch (err) {
      setError(err instanceof Error ? err.message : "Sign-in failed.");
    } finally {
      setBusy(false);
    }
  };

  return (
    <AuthShell
      title="Sign in"
      subtitle="Review hardware and software project submissions with an AI agent."
      footer={
        <>
          New to PartsPilot?{" "}
          <Link to="/signup" className="font-medium text-[color:var(--neon-cyan)] hover:underline">
            Create an account
          </Link>
        </>
      }
    >
      <form onSubmit={submit} className="space-y-4" noValidate>
        {error && <Alert>{error}</Alert>}
        <div>
          <label className="label" htmlFor="email">Email</label>
          <input id="email" type="email" className="input" autoComplete="email" required value={email}
                 onChange={(e) => setEmail(e.target.value)} />
        </div>
        <div>
          <label className="label" htmlFor="password">Password</label>
          <input id="password" type="password" className="input" autoComplete="current-password" required
                 value={password} onChange={(e) => setPassword(e.target.value)} />
        </div>
        <Button type="submit" variant="primary" className="w-full" loading={busy} disabled={!email || !password}>
          Sign in
        </Button>
      </form>
    </AuthShell>
  );
}

export function SignupPage() {
  const { user, signUp } = useAuth();
  const navigate = useNavigate();
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [confirm, setConfirm] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  if (user) return <Navigate to="/" replace />;

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    setError(null);
    if (password.length < 8) return setError("Password must be at least 8 characters.");
    if (password !== confirm) return setError("Passwords don't match.");
    setBusy(true);
    try {
      await signUp(email.trim(), password, name.trim());
      navigate("/", { replace: true });
    } catch (err) {
      setError(err instanceof Error ? err.message : "Sign-up failed.");
    } finally {
      setBusy(false);
    }
  };

  return (
    <AuthShell
      title="Create your account"
      subtitle="Each reviewer has their own reviews, rubric and decision history."
      footer={
        <>
          Already have an account?{" "}
          <Link to="/login" className="font-medium text-[color:var(--neon-cyan)] hover:underline">
            Sign in
          </Link>
        </>
      }
    >
      <form onSubmit={submit} className="space-y-4" noValidate>
        {error && <Alert>{error}</Alert>}
        <div>
          <label className="label" htmlFor="name">Full name</label>
          <input id="name" className="input" autoComplete="name" required value={name} onChange={(e) => setName(e.target.value)} />
        </div>
        <div>
          <label className="label" htmlFor="email">Email</label>
          <input id="email" type="email" className="input" autoComplete="email" required value={email}
                 onChange={(e) => setEmail(e.target.value)} />
        </div>
        <div>
          <label className="label" htmlFor="password">Password</label>
          <input id="password" type="password" className="input" autoComplete="new-password" required minLength={8}
                 value={password} onChange={(e) => setPassword(e.target.value)} />
          <p className="mt-1 text-xs text-muted">At least 8 characters.</p>
        </div>
        <div>
          <label className="label" htmlFor="confirm">Confirm password</label>
          <input id="confirm" type="password" className="input" autoComplete="new-password" required value={confirm}
                 onChange={(e) => setConfirm(e.target.value)} />
        </div>
        <Button type="submit" variant="primary" className="w-full" loading={busy} disabled={!name || !email || !password}>
          Create account
        </Button>
      </form>
    </AuthShell>
  );
}
