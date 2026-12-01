import { Copy, KeyRound, Mail, Trash2, Workflow } from "lucide-react";
import { useCallback, useEffect, useState } from "react";
import { api } from "../lib/api";
import { timeAgo } from "../lib/format";
import type { ApiKeyInfo, IntegrationStatus } from "../lib/types";
import { Alert, Badge, Button, ConfirmDialog, NeonIcon } from "./ui";

/** Settings section for the n8n integration: API keys for the intake form and a test notification. */
export default function N8nSection() {
  const [status, setStatus] = useState<IntegrationStatus | null>(null);
  const [keys, setKeys] = useState<ApiKeyInfo[]>([]);
  const [newKey, setNewKey] = useState<string | null>(null);
  const [copied, setCopied] = useState(false);
  const [msg, setMsg] = useState<{ ok: boolean; text: string } | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const [toDelete, setToDelete] = useState<ApiKeyInfo | null>(null);

  const load = useCallback(async () => {
    try {
      const [s, k] = await Promise.all([api.integrationStatus(), api.listApiKeys()]);
      setStatus(s);
      setKeys(k);
    } catch (e) {
      setMsg({ ok: false, text: (e as Error).message });
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  const createKey = async () => {
    setBusy("create");
    setMsg(null);
    try {
      const created = await api.createApiKey("n8n");
      setNewKey(created.key);
      setCopied(false);
      await load();
    } catch (e) {
      setMsg({ ok: false, text: (e as Error).message });
    } finally {
      setBusy(null);
    }
  };

  const test = async () => {
    setBusy("test");
    setMsg(null);
    try {
      const res = await api.testN8n();
      setMsg({ ok: res.ok, text: res.ok ? `${res.message} Check your inbox for "PartsPilot is connected to n8n".` : res.message });
    } catch (e) {
      setMsg({ ok: false, text: (e as Error).message });
    } finally {
      setBusy(null);
    }
  };

  const copy = async () => {
    if (!newKey) return;
    try {
      await navigator.clipboard.writeText(newKey);
      setCopied(true);
    } catch {
      setCopied(false);
    }
  };

  return (
    <section className="card grid gap-4 p-6 md:grid-cols-[240px_1fr]">
      <div>
        <NeonIcon icon={Workflow} neon="orange" size={42} className="mb-3" />
        <h2 className="text-lg font-semibold">n8n integration</h2>
        <p className="mt-1 text-sm text-muted">
          Students submit projects through an n8n form, and n8n emails you when a review is ready and emails the student when you
          publish. Setup guide: <code className="text-xs">n8n/README.md</code>.
        </p>
      </div>
      <div className="space-y-5">
        {msg && <Alert tone={msg.ok ? "success" : "danger"}>{msg.text}</Alert>}

        <div className="flex flex-wrap items-center gap-2 text-sm">
          <span className="text-muted">Notifications:</span>
          {status?.n8n_webhook_configured ? (
            <Badge tone="success">On</Badge>
          ) : (
            <Badge tone="warning" title="Set N8N_WEBHOOK_URL in .env">Off (N8N_WEBHOOK_URL not set)</Badge>
          )}
          {status?.n8n_webhook_configured && !status.webhook_token_configured && (
            <Badge tone="warning">N8N_WEBHOOK_TOKEN not set</Badge>
          )}
          <Button size="sm" className="ml-auto" onClick={test} loading={busy === "test"} disabled={!status?.n8n_webhook_configured}>
            <Mail className="h-3.5 w-3.5" aria-hidden /> Send test email
          </Button>
        </div>

        <div>
          <div className="mb-2 flex items-center justify-between">
            <span className="label mb-0">API keys for n8n</span>
            <Button size="sm" variant="primary" onClick={createKey} loading={busy === "create"}>
              <KeyRound className="h-3.5 w-3.5" aria-hidden /> Create key
            </Button>
          </div>
          {newKey && (
            <div className="mb-3 rounded-xl border border-[color:color-mix(in_srgb,var(--neon-green)_40%,transparent)] bg-success-soft p-3">
              <p className="mb-2 text-xs text-success">
                Copy this key now; it won't be shown again. Put it in <code>.env</code> as <code>N8N_PARTSPILOT_API_KEY=</code> and run{" "}
                <code>make n8n-restart</code>.
              </p>
              <div className="flex gap-2">
                <code className="code-block flex-1 !py-2" data-testid="new-api-key">{newKey}</code>
                <Button size="sm" onClick={copy}>
                  <Copy className="h-3.5 w-3.5" aria-hidden /> {copied ? "Copied" : "Copy"}
                </Button>
              </div>
            </div>
          )}
          {keys.length === 0 ? (
            <p className="text-sm text-muted">No keys yet.</p>
          ) : (
            <ul className="divide-y divide-border rounded-xl border border-border">
              {keys.map((k) => (
                <li key={k.id} className="flex items-center gap-3 px-3 py-2 text-sm">
                  <code className="font-mono text-xs">{k.prefix}…</code>
                  <span>{k.name}</span>
                  <span className="ml-auto text-xs text-muted">
                    {k.last_used_at ? `used ${timeAgo(k.last_used_at)}` : `created ${timeAgo(k.created_at)}`}
                  </span>
                  <Button size="sm" variant="ghost" aria-label={`Delete key ${k.prefix}`} onClick={() => setToDelete(k)}>
                    <Trash2 className="h-3.5 w-3.5" aria-hidden />
                  </Button>
                </li>
              ))}
            </ul>
          )}
        </div>
      </div>
      <ConfirmDialog
        open={!!toDelete}
        title="Delete this API key?"
        message="n8n will no longer be able to start reviews with it."
        confirmLabel="Delete"
        danger
        loading={busy === "delete"}
        onConfirm={async () => {
          if (!toDelete) return;
          setBusy("delete");
          try {
            await api.deleteApiKey(toDelete.id);
            setToDelete(null);
            await load();
          } finally {
            setBusy(null);
          }
        }}
        onClose={() => setToDelete(null)}
      />
    </section>
  );
}
