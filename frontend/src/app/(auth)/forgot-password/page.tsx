"use client";

import Link from "next/link";
import { useState, type FormEvent } from "react";

import { AuthShell } from "@/components/auth-shell";
import { Button, Field, Input, Notice } from "@/components/ui";
import { api, ApiError } from "@/lib/api";

export default function ForgotPasswordPage() {
  const [email, setEmail] = useState("");
  const [sent, setSent] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function submit(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await api("/v1/auth/password/forgot", { method: "POST", body: { email } });
      setSent(true);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Couldn't send the link.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <AuthShell title="Reset your password"
      subtitle={sent ? undefined : "We'll email you a link to choose a new one."}
      footer={<Link className="font-medium text-ink underline underline-offset-4" href="/login">Back to log in</Link>}>
      {sent ? (
        <Notice tone="success">If an account uses {email}, a reset link is on its way. It works for 30 minutes.</Notice>
      ) : (
        <form onSubmit={submit} className="flex flex-col gap-5">
          {error && <Notice tone="error">{error}</Notice>}
          <Field label="Email">
            {(id) => <Input id={id} type="email" autoComplete="email" required autoFocus value={email} onChange={(e) => setEmail(e.target.value)} />}
          </Field>
          <Button type="submit" busy={busy} full>Send reset link</Button>
        </form>
      )}
    </AuthShell>
  );
}
