"use client";

import Link from "next/link";
import QRCode from "qrcode";
import { useQueryClient } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";

import { Button, Field, Input, Notice, PageHeader } from "@/components/ui";
import { api, ApiError } from "@/lib/api";
import { APP_NAME } from "@/lib/labels";
import { keys, useMe } from "@/lib/queries";

type Msg = { tone: "success" | "error"; text: string } | null;
const errText = (err: unknown, fallback: string) => (err instanceof ApiError ? err.message : fallback);

export default function SecurityPage() {
  const me = useMe();
  return (
    <div className="min-h-dvh">
      <header className="flex items-center justify-between border-b border-line px-6 py-4 sm:px-10">
        <span className="font-[family-name:var(--font-display)] text-lg font-semibold">{APP_NAME}</span>
        <Link href="/app" className="text-sm font-medium underline underline-offset-4">Back to your business</Link>
      </header>
      <main className="mx-auto max-w-[640px] px-6 py-10 sm:py-14">
        <PageHeader title="Account and security" description={me.data ? `Signed in as ${me.data.email}` : undefined} />
        <div className="flex flex-col gap-12">
          <TwoStep enabled={me.data?.mfa_enabled ?? false} />
          <ChangePassword />
          <OtherDevices />
        </div>
      </main>
    </div>
  );
}

function Section({ title, description, children }: { title: string; description: string; children: React.ReactNode }) {
  return (
    <section className="border-t border-line pt-8">
      <h2 className="text-xl font-semibold">{title}</h2>
      <p className="mt-1 text-sm text-muted">{description}</p>
      <div className="mt-5">{children}</div>
    </section>
  );
}

function TwoStep({ enabled }: { enabled: boolean }) {
  const qc = useQueryClient();
  const [stage, setStage] = useState<"idle" | "scan" | "codes" | "disable">("idle");
  const [qr, setQr] = useState("");
  const [secret, setSecret] = useState("");
  const [code, setCode] = useState("");
  const [password, setPassword] = useState("");
  const [codes, setCodes] = useState<string[]>([]);
  const [msg, setMsg] = useState<Msg>(null);
  const [busy, setBusy] = useState(false);

  async function start() {
    setBusy(true);
    setMsg(null);
    try {
      const res = await api<{ secret: string; otpauth_uri: string }>("/v1/auth/mfa/enrol", { method: "POST" });
      setSecret(res.secret);
      setQr(await QRCode.toDataURL(res.otpauth_uri, { margin: 1, width: 200, color: { dark: "#1b1a3a", light: "#ffffff" } }));
      setStage("scan");
    } catch (err) {
      setMsg({ tone: "error", text: errText(err, "Couldn't start setup.") });
    } finally {
      setBusy(false);
    }
  }

  async function confirm(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setMsg(null);
    try {
      const res = await api<{ recovery_codes: string[] }>("/v1/auth/mfa/confirm", { method: "POST", body: { code } });
      setCodes(res.recovery_codes);
      setStage("codes");
      setCode("");
      await qc.invalidateQueries({ queryKey: keys.me });
    } catch (err) {
      setMsg({ tone: "error", text: errText(err, "Couldn't check the code.") });
    } finally {
      setBusy(false);
    }
  }

  async function disable(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setMsg(null);
    try {
      await api("/v1/auth/mfa/disable", { method: "POST", body: { password, code } });
      setStage("idle");
      setPassword("");
      setCode("");
      await qc.invalidateQueries({ queryKey: keys.me });
      setMsg({ tone: "success", text: "Two-step sign-in is off." });
    } catch (err) {
      setMsg({ tone: "error", text: errText(err, "Couldn't turn it off.") });
    } finally {
      setBusy(false);
    }
  }

  function downloadCodes() {
    const blob = new Blob([`${APP_NAME} recovery codes\nEach code works once.\n\n${codes.join("\n")}\n`], { type: "text/plain" });
    const a = document.createElement("a");
    a.href = URL.createObjectURL(blob);
    a.download = "recovery-codes.txt";
    a.click();
    URL.revokeObjectURL(a.href);
  }

  return (
    <Section title="Two-step sign-in"
      description="Ask for a code from your phone as well as your password. Strongly recommended for owners and anyone handling money.">
      <div className="flex flex-col gap-5">
        {msg && <Notice tone={msg.tone}>{msg.text}</Notice>}

        {stage === "idle" && !enabled && <div><Button onClick={start} busy={busy}>Turn on two-step sign-in</Button></div>}
        {stage === "idle" && enabled && (
          <div className="flex flex-wrap items-center gap-4">
            <span className="rounded-full bg-leaf-wash px-3 py-1 text-sm font-medium text-leaf">On</span>
            <Button variant="secondary" onClick={() => { setStage("disable"); setMsg(null); }}>Turn off</Button>
          </div>
        )}

        {stage === "scan" && (
          <form onSubmit={confirm} className="flex flex-col gap-5">
            <ol className="flex flex-col gap-5">
              <li>
                <p className="font-medium">1. Scan this with an authenticator app</p>
                <p className="text-sm text-muted">Google Authenticator, Microsoft Authenticator or 1Password all work.</p>
                {/* eslint-disable-next-line @next/next/no-img-element */}
                <img src={qr} alt="QR code for your authenticator app" width={200} height={200} className="mt-3 rounded-lg border border-line" />
                <p className="mt-2 text-sm text-muted">Can&apos;t scan? Enter this key: <code className="break-all font-medium text-ink">{secret}</code></p>
              </li>
              <li>
                <Field label="2. Enter the 6-digit code it shows">
                  {(id) => <Input id={id} inputMode="numeric" pattern="\d{6}" maxLength={6} required autoComplete="one-time-code"
                    className="max-w-[180px] text-lg tracking-[0.3em]" value={code} onChange={(e) => setCode(e.target.value)} />}
                </Field>
              </li>
            </ol>
            <div className="flex gap-2">
              <Button type="submit" busy={busy}>Turn on</Button>
              <Button type="button" variant="quiet" onClick={() => setStage("idle")}>Cancel</Button>
            </div>
          </form>
        )}

        {stage === "codes" && (
          <div className="flex flex-col gap-4">
            <Notice tone="warning">
              Save these recovery codes somewhere safe. If you lose your phone, each one lets you sign in once. This is the only time they&apos;re shown.
            </Notice>
            <ul className="grid grid-cols-2 gap-2 rounded-[var(--radius-field)] border border-line bg-surface p-4 font-mono text-[15px]">
              {codes.map((c) => <li key={c}>{c}</li>)}
            </ul>
            <div className="flex gap-2">
              <Button variant="secondary" onClick={downloadCodes}>Download codes</Button>
              <Button onClick={() => { setStage("idle"); setMsg({ tone: "success", text: "Two-step sign-in is on." }); }}>I&apos;ve saved them</Button>
            </div>
          </div>
        )}

        {stage === "disable" && (
          <form onSubmit={disable} className="flex max-w-sm flex-col gap-4">
            <Field label="Password">
              {(id) => <Input id={id} type="password" autoComplete="current-password" required value={password} onChange={(e) => setPassword(e.target.value)} />}
            </Field>
            <Field label="Code from your authenticator app">
              {(id) => <Input id={id} inputMode="numeric" pattern="\d{6}" maxLength={6} required autoComplete="one-time-code" value={code} onChange={(e) => setCode(e.target.value)} />}
            </Field>
            <div className="flex gap-2">
              <Button type="submit" variant="danger" busy={busy}>Turn off two-step sign-in</Button>
              <Button type="button" variant="quiet" onClick={() => setStage("idle")}>Cancel</Button>
            </div>
          </form>
        )}
      </div>
    </Section>
  );
}

function ChangePassword() {
  const [current, setCurrent] = useState("");
  const [next, setNext] = useState("");
  const [msg, setMsg] = useState<Msg>(null);
  const [busy, setBusy] = useState(false);

  async function submit(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setMsg(null);
    try {
      await api("/v1/auth/password/change", { method: "POST", body: { current_password: current, new_password: next } });
      setCurrent("");
      setNext("");
      setMsg({ tone: "success", text: "Password changed. Other devices have been logged out." });
    } catch (err) {
      setMsg({ tone: "error", text: errText(err, "Couldn't change your password.") });
    } finally {
      setBusy(false);
    }
  }

  return (
    <Section title="Password" description="Changing it logs you out on every other device.">
      <form onSubmit={submit} className="flex max-w-sm flex-col gap-4">
        {msg && <Notice tone={msg.tone}>{msg.text}</Notice>}
        <Field label="Current password">
          {(id) => <Input id={id} type="password" autoComplete="current-password" required value={current} onChange={(e) => setCurrent(e.target.value)} />}
        </Field>
        <Field label="New password" hint="At least 12 characters.">
          {(id, d) => <Input id={id} aria-describedby={d} type="password" autoComplete="new-password" required minLength={12} value={next} onChange={(e) => setNext(e.target.value)} />}
        </Field>
        <div><Button type="submit" busy={busy}>Change password</Button></div>
      </form>
    </Section>
  );
}

function OtherDevices() {
  const [msg, setMsg] = useState<Msg>(null);
  const [busy, setBusy] = useState(false);
  async function run() {
    setBusy(true);
    setMsg(null);
    try {
      await api("/v1/auth/sessions/revoke-others", { method: "POST" });
      setMsg({ tone: "success", text: "Every other device has been logged out." });
    } catch (err) {
      setMsg({ tone: "error", text: errText(err, "Couldn't log out other devices.") });
    } finally {
      setBusy(false);
    }
  }
  return (
    <Section title="Other devices" description="Lost a phone or used a shared computer? Log out everywhere except here.">
      <div className="flex flex-col gap-4">
        {msg && <Notice tone={msg.tone}>{msg.text}</Notice>}
        <div><Button variant="secondary" onClick={run} busy={busy}>Log out other devices</Button></div>
      </div>
    </Section>
  );
}
