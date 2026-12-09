"use client";

import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { useState, type FormEvent } from "react";

import { Button, Field, Input, Notice } from "@/components/ui";
import { api, ApiError } from "@/lib/api";
import { safeNext } from "@/lib/safe-next";

export function LoginForm() {
  const router = useRouter();
  const params = useSearchParams();
  const next = safeNext(params.get("next"));
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function submit(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const res = await api<{ mfa_required: boolean }>("/v1/auth/login", { method: "POST", body: { email, password } });
      setBusy(false); // Next.js keeps page state across navigations; don't leave the button stuck
      setPassword("");
      router.replace(res.mfa_required ? `/login/verify?next=${encodeURIComponent(next)}` : next);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Couldn't log you in.");
      setBusy(false);
    }
  }

  return (
    <form onSubmit={submit} className="flex flex-col gap-5">
      {error && <Notice tone="error">{error}</Notice>}
      <Field label="Email">
        {(id) => <Input id={id} type="email" autoComplete="email" required autoFocus value={email} onChange={(e) => setEmail(e.target.value)} />}
      </Field>
      <Field label="Password">
        {(id) => <Input id={id} type="password" autoComplete="current-password" required value={password} onChange={(e) => setPassword(e.target.value)} />}
      </Field>
      <div className="-mt-2 text-right">
        <Link href="/forgot-password" className="text-sm text-muted underline underline-offset-4 hover:text-ink">Forgot password?</Link>
      </div>
      <Button type="submit" busy={busy} full>Log in</Button>
      <p className="text-center text-sm text-muted">
        New here? <Link className="font-medium text-ink underline underline-offset-4" href="/signup">Create an account</Link>
      </p>
    </form>
  );
}
