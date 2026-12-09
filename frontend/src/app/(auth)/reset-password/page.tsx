"use client";

import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { Suspense, useState, type FormEvent } from "react";

import { AuthShell } from "@/components/auth-shell";
import { Button, Field, Input, Notice } from "@/components/ui";
import { api, ApiError } from "@/lib/api";

function ResetForm() {
  const token = useSearchParams().get("token") ?? "";
  const [password, setPassword] = useState("");
  const [confirm, setConfirm] = useState("");
  const [done, setDone] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function submit(e: FormEvent) {
    e.preventDefault();
    if (password !== confirm) {
      setError("The two passwords don't match.");
      return;
    }
    setBusy(true);
    setError(null);
    try {
      await api("/v1/auth/password/reset", { method: "POST", body: { token, new_password: password } });
      setDone(true);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Couldn't reset your password.");
    } finally {
      setBusy(false);
    }
  }

  if (done)
    return (
      <div className="flex flex-col gap-5">
        <Notice tone="success">Password changed. You&apos;ve been logged out everywhere else.</Notice>
        <Link href="/login" className="inline-flex h-11 items-center justify-center rounded-full bg-marigold px-5 font-semibold text-ink hover:bg-marigold-deep">Log in</Link>
      </div>
    );

  return (
    <form onSubmit={submit} className="flex flex-col gap-5">
      {!token && <Notice tone="error">This link is missing its code. Ask for a new one.</Notice>}
      {error && <Notice tone="error">{error}</Notice>}
      <Field label="New password" hint="At least 12 characters.">
        {(id, d) => <Input id={id} aria-describedby={d} type="password" autoComplete="new-password" required minLength={12} value={password} onChange={(e) => setPassword(e.target.value)} />}
      </Field>
      <Field label="Type it again">
        {(id) => <Input id={id} type="password" autoComplete="new-password" required value={confirm} onChange={(e) => setConfirm(e.target.value)} />}
      </Field>
      <Button type="submit" busy={busy} disabled={!token} full>Change password</Button>
    </form>
  );
}

export default function ResetPasswordPage() {
  return (
    <AuthShell title="Choose a new password">
      <Suspense><ResetForm /></Suspense>
    </AuthShell>
  );
}
