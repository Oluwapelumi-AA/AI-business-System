"use client";

import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { Suspense, useState } from "react";

import { AuthShell } from "@/components/auth-shell";
import { Button, Notice } from "@/components/ui";
import { api, ApiError, type MyBusiness } from "@/lib/api";

function Accept() {
  const router = useRouter();
  const params = useSearchParams();
  const token = params.get("token") ?? "";
  const here = `/invitations/accept?token=${encodeURIComponent(token)}`;
  const [error, setError] = useState<{ code: string; message: string } | null>(null);
  const [busy, setBusy] = useState(false);

  async function accept() {
    setBusy(true);
    setError(null);
    try {
      const biz = await api<MyBusiness>("/v1/invitations/accept", { method: "POST", body: { token } });
      setBusy(false);
      router.replace(`/b/${biz.id}?joined=1`);
    } catch (err) {
      if (err instanceof ApiError && (err.status === 401 || err.code === "unauthenticated")) {
        setBusy(false); // this page's state is kept while the person logs in
        router.replace(`/login?next=${encodeURIComponent(here)}`);
        return;
      }
      setError(err instanceof ApiError ? { code: err.code, message: err.message } : { code: "error", message: "Couldn't accept the invitation." });
      setBusy(false);
    }
  }

  return (
    <div className="flex flex-col gap-5">
      {error && (
        <Notice tone="error">
          {error.code === "invalid_token"
            ? "This invitation has expired, was cancelled, or was sent to a different email address. Ask for a new one, and make sure you're logged in with the address it was sent to."
            : error.message}
        </Notice>
      )}
      <Button onClick={accept} busy={busy} disabled={!token} full>Accept invitation</Button>
      <p className="text-sm text-muted">
        No account yet? <Link className="font-medium text-ink underline underline-offset-4" href={`/signup`}>Create one</Link> with the email address the invitation was sent to, then open the link again.
      </p>
    </div>
  );
}

export default function AcceptInvitationPage() {
  return (
    <AuthShell title="Join the team" subtitle="You've been invited to help run a business.">
      <Suspense><Accept /></Suspense>
    </AuthShell>
  );
}
