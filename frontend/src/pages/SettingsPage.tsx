import { CircleCheck, CircleX, KeyRound, ServerCog, UserRound } from "lucide-react";
import { useEffect, useState, type FormEvent, type ReactNode } from "react";
import { useAuth } from "../auth/AuthContext";
import N8nSection from "../components/N8nSection";
import { Alert, Button, NeonIcon, PageHeader } from "../components/ui";
import type { LucideIcon } from "lucide-react";
import type { Neon } from "../lib/features";
import { api } from "../lib/api";
import type { Health } from "../lib/types";

function Section({ title, description, children, icon, neon }: { title: string; description: string; children: ReactNode; icon: LucideIcon; neon: Neon }) {
  return (
    <section className="card grid gap-4 p-6 md:grid-cols-[240px_1fr]">
      <div>
        <NeonIcon icon={icon} neon={neon} size={42} className="mb-3" />
        <h2 className="text-lg font-semibold">{title}</h2>
        <p className="mt-1 text-sm text-muted">{description}</p>
      </div>
      <div>{children}</div>
    </section>
  );
}

function StatusRow({ ok, label, detail }: { ok: boolean; label: string; detail: ReactNode }) {
  return (
    <li className="flex items-start gap-2.5 py-2">
      <NeonIcon icon={ok ? CircleCheck : CircleX} neon={ok ? "green" : "red"} size={26} />
      <div>
        <div className="text-sm font-medium">{label}</div>
        <div className="text-xs text-muted">{detail}</div>
      </div>
    </li>
  );
}

export default function SettingsPage() {
  const { user, setUser } = useAuth();
  const [name, setName] = useState(user?.full_name ?? "");
  const [rubric, setRubric] = useState(user?.rubric ?? "");
  const [profileMsg, setProfileMsg] = useState<{ ok: boolean; text: string } | null>(null);
  const [savingProfile, setSavingProfile] = useState(false);

  const [current, setCurrent] = useState("");
  const [next, setNext] = useState("");
  const [confirm, setConfirm] = useState("");
  const [pwMsg, setPwMsg] = useState<{ ok: boolean; text: string } | null>(null);
  const [savingPw, setSavingPw] = useState(false);

  const [health, setHealth] = useState<Health | null>(null);
  const [healthError, setHealthError] = useState<string | null>(null);

  useEffect(() => {
    api.health().then(setHealth).catch((e) => setHealthError(e.message));
  }, []);

  const saveProfile = async (e: FormEvent) => {
    e.preventDefault();
    setSavingProfile(true);
    setProfileMsg(null);
    try {
      const updated = await api.updateMe({ full_name: name.trim(), rubric });
      setUser(updated);
      setProfileMsg({ ok: true, text: "Saved." });
    } catch (err) {
      setProfileMsg({ ok: false, text: (err as Error).message });
    } finally {
      setSavingProfile(false);
    }
  };

  const changePassword = async (e: FormEvent) => {
    e.preventDefault();
    setPwMsg(null);
    if (next.length < 8) return setPwMsg({ ok: false, text: "New password must be at least 8 characters." });
    if (next !== confirm) return setPwMsg({ ok: false, text: "New passwords don't match." });
    setSavingPw(true);
    try {
      await api.changePassword(current, next);
      setCurrent("");
      setNext("");
      setConfirm("");
      setPwMsg({ ok: true, text: "Password changed." });
    } catch (err) {
      setPwMsg({ ok: false, text: (err as Error).message });
    } finally {
      setSavingPw(false);
    }
  };

  const images = health?.runner_images ?? {};

  return (
    <>
      <PageHeader title="Settings" subtitle={user?.email} />
      <div className="space-y-6">
        <Section icon={UserRound} neon="blue" title="Profile & rubric" description="Your rubric is applied to every new review and included in the justification note.">
          <form onSubmit={saveProfile} className="space-y-4">
            {profileMsg && <Alert tone={profileMsg.ok ? "success" : "danger"}>{profileMsg.text}</Alert>}
            <div>
              <label className="label" htmlFor="name">Full name</label>
              <input id="name" className="input" value={name} onChange={(e) => setName(e.target.value)} />
            </div>
            <div>
              <label className="label" htmlFor="rubric">Default review rubric</label>
              <textarea id="rubric" className="input min-h-36" value={rubric} maxLength={8000} onChange={(e) => setRubric(e.target.value)}
                        placeholder={"e.g.\n- The project must build from a clean checkout.\n- Every BOM part must be used in the firmware.\n- Tests are required for software projects."} />
            </div>
            <Button type="submit" variant="primary" loading={savingProfile} disabled={!name.trim()}>
              Save
            </Button>
          </form>
        </Section>

        <Section icon={KeyRound} neon="yellow" title="Password" description="Use at least 8 characters.">
          <form onSubmit={changePassword} className="space-y-4">
            {pwMsg && <Alert tone={pwMsg.ok ? "success" : "danger"}>{pwMsg.text}</Alert>}
            <div>
              <label className="label" htmlFor="cur">Current password</label>
              <input id="cur" type="password" className="input" autoComplete="current-password" value={current} onChange={(e) => setCurrent(e.target.value)} />
            </div>
            <div className="grid gap-4 sm:grid-cols-2">
              <div>
                <label className="label" htmlFor="new">New password</label>
                <input id="new" type="password" className="input" autoComplete="new-password" value={next} onChange={(e) => setNext(e.target.value)} />
              </div>
              <div>
                <label className="label" htmlFor="conf">Confirm new password</label>
                <input id="conf" type="password" className="input" autoComplete="new-password" value={confirm} onChange={(e) => setConfirm(e.target.value)} />
              </div>
            </div>
            <Button type="submit" loading={savingPw} disabled={!current || !next}>
              Change password
            </Button>
          </form>
        </Section>

        <N8nSection />

        <Section icon={ServerCog} neon="cyan" title="System status" description="What the server can do right now. Secrets are configured in the backend's .env file, never in the browser.">
          {healthError && <Alert>{healthError}</Alert>}
          {health && (
            <ul className="divide-y divide-border">
              <StatusRow ok={health.database === "ok"} label="Database" detail={health.database} />
              <StatusRow ok={health.docker === "ok"} label="Docker sandbox"
                         detail={health.docker === "ok" ? "Running" : `${health.docker}. Start Docker Desktop to build and test repositories.`} />
              {Object.entries(images).map(([name, ok]) => (
                <StatusRow key={name} ok={ok} label={name}
                           detail={ok ? "Built" : "Not built. Run `make docker-build-runners` (see README)."} />
              ))}
              <StatusRow ok={health.llm_ready} label={`AI model (${health.llm_model})`}
                         detail={health.llm_ready ? "Gemini is configured." : "No GEMINI_API_KEY, so the agent uses its built-in heuristics."} />
              <StatusRow ok={health.n8n_webhook_configured} label="n8n notifications"
                         detail={health.n8n_webhook_configured ? "N8N_WEBHOOK_URL is set." : "Set N8N_WEBHOOK_URL in .env to get emails through n8n."} />
              <StatusRow ok={health.github_token_configured} label="GitHub publishing"
                         detail={health.github_token_configured ? "GITHUB_TOKEN is set." : "Set GITHUB_TOKEN in .env to post approved issues."} />
            </ul>
          )}
        </Section>
      </div>
    </>
  );
}
