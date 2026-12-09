"use client";

import Link from "next/link";
import { useState, type FormEvent } from "react";

import { AuthShell } from "@/components/auth-shell";
import { Button, Field, Input, Notice } from "@/components/ui";
import { api, ApiError, fieldErrors } from "@/lib/api";

export default function SignupPage() {
  const [form, setForm] = useState({ display_name: "", email: "", password: "" });
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [sentTo, setSentTo] = useState<string | null>(null);

  async function submit(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    setErrors({});
    try {
      await api("/v1/auth/register", { method: "POST", body: form });
      setSentTo(form.email);
    } catch (err) {
      const fe = fieldErrors(err);
      if (err instanceof ApiError && err.code === "weak_password") fe.password = err.message;
      setErrors(fe);
      if (!Object.keys(fe).length) setError(err instanceof ApiError ? err.message : "Couldn't create your account.");
    } finally {
      setBusy(false);
    }
  }

  if (sentTo) {
    return (
      <AuthShell title="Check your email" subtitle={<>We sent a link to <strong className="text-ink">{sentTo}</strong>. Open it within 24 hours to confirm your address.</>}
        footer={<>Already confirmed? <Link className="font-medium text-ink underline underline-offset-4" href="/login">Log in</Link></>}>
        {process.env.NODE_ENV === "development" && (
          <Notice tone="warning">Development: emails are not sent. The link is printed in the worker log as <code>dev_email</code>.</Notice>
        )}
      </AuthShell>
    );
  }

  return (
    <AuthShell title="Create your account" subtitle="Set up your business in a few minutes."
      footer={<>Already have an account? <Link className="font-medium text-ink underline underline-offset-4" href="/login">Log in</Link></>}>
      <form onSubmit={submit} className="flex flex-col gap-5" noValidate>
        {error && <Notice tone="error">{error}</Notice>}
        <Field label="Your name" error={errors.display_name}>
          {(id, d) => <Input id={id} aria-describedby={d} invalid={!!errors.display_name} autoComplete="name" required
            value={form.display_name} onChange={(e) => setForm({ ...form, display_name: e.target.value })} />}
        </Field>
        <Field label="Email" error={errors.email}>
          {(id, d) => <Input id={id} aria-describedby={d} invalid={!!errors.email} type="email" autoComplete="email" required
            value={form.email} onChange={(e) => setForm({ ...form, email: e.target.value })} />}
        </Field>
        <Field label="Password" hint="At least 12 characters. A short sentence works well." error={errors.password}>
          {(id, d) => <Input id={id} aria-describedby={d} invalid={!!errors.password} type="password" autoComplete="new-password" required minLength={12}
            value={form.password} onChange={(e) => setForm({ ...form, password: e.target.value })} />}
        </Field>
        <Button type="submit" busy={busy} full>Create account</Button>
      </form>
    </AuthShell>
  );
}
