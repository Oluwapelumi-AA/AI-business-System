"use client";

import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { Suspense, useEffect, useRef, useState } from "react";

import { AuthShell } from "@/components/auth-shell";
import { Notice, Spinner } from "@/components/ui";
import { api, ApiError } from "@/lib/api";

function Verify() {
  const token = useSearchParams().get("token");
  const [state, setState] = useState<"working" | "done" | "failed">(token ? "working" : "failed");
  const [message, setMessage] = useState("This link is missing its code.");
  const ran = useRef(false);

  useEffect(() => {
    if (!token || ran.current) return;
    ran.current = true;
    api("/v1/auth/verify-email", { method: "POST", body: { token } })
      .then(() => setState("done"))
      .catch((err) => {
        setMessage(err instanceof ApiError ? err.message : "Couldn't confirm your email.");
        setState("failed");
      });
  }, [token]);

  if (state === "working") return <p className="flex items-center gap-2 text-muted"><Spinner /> Confirming…</p>;
  if (state === "done")
    return (
      <div className="flex flex-col gap-5">
        <Notice tone="success">Your email is confirmed.</Notice>
        <Link href="/app" className="inline-flex h-11 items-center justify-center rounded-full bg-marigold px-5 font-semibold text-ink hover:bg-marigold-deep">
          Continue
        </Link>
      </div>
    );
  return (
    <div className="flex flex-col gap-4">
      <Notice tone="error">{message}</Notice>
      <p className="text-sm text-muted">Log in and ask for a new link from the banner at the top of the page.</p>
      <Link href="/login" className="text-sm font-medium underline underline-offset-4">Log in</Link>
    </div>
  );
}

export default function VerifyEmailPage() {
  return (
    <AuthShell title="Confirm your email">
      <Suspense><Verify /></Suspense>
    </AuthShell>
  );
}
