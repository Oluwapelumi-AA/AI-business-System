"use client";

import { useRouter, useSearchParams } from "next/navigation";
import { Suspense, useState, type FormEvent } from "react";

import { AuthShell } from "@/components/auth-shell";
import { Button, Field, Input, Notice } from "@/components/ui";
import { api, ApiError } from "@/lib/api";
import { safeNext } from "@/lib/safe-next";

function VerifyForm() {
  const router = useRouter();
  const next = safeNext(useSearchParams().get("next"));
  const [useRecovery, setUseRecovery] = useState(false);
  const [value, setValue] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function submit(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await api("/v1/auth/mfa/verify", {
        method: "POST",
        body: useRecovery ? { recovery_code: value.trim() } : { code: value.replace(/\s/g, "") },
      });
      setBusy(false);
      setValue("");
      router.replace(next);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Couldn't check the code.");
      setBusy(false);
    }
  }

  return (
    <form onSubmit={submit} className="flex flex-col gap-5">
      {error && <Notice tone="error">{error}</Notice>}
      {useRecovery ? (
        <Field label="Recovery code" hint="One of the codes you saved when you turned on two-step sign-in. Each works once.">
          {(id, d) => <Input id={id} aria-describedby={d} autoComplete="one-time-code" autoFocus required value={value} onChange={(e) => setValue(e.target.value)} />}
        </Field>
      ) : (
        <Field label="6-digit code" hint="From your authenticator app.">
          {(id, d) => <Input id={id} aria-describedby={d} inputMode="numeric" pattern="\d{6}" maxLength={6} autoComplete="one-time-code" autoFocus required
            className="tracking-[0.3em] text-lg" value={value} onChange={(e) => setValue(e.target.value)} />}
        </Field>
      )}
      <Button type="submit" busy={busy} full>Continue</Button>
      <button type="button" className="text-sm text-muted underline underline-offset-4 hover:text-ink"
        onClick={() => { setUseRecovery(!useRecovery); setValue(""); setError(null); }}>
        {useRecovery ? "Use your authenticator app instead" : "Use a recovery code instead"}
      </button>
    </form>
  );
}

export default function VerifyPage() {
  return (
    <AuthShell title="Two-step sign-in" subtitle="Enter the code to finish logging in.">
      <Suspense><VerifyForm /></Suspense>
    </AuthShell>
  );
}
