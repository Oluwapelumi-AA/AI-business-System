"use client";

import { useState } from "react";

import { AuthShell } from "@/components/auth-shell";
import { Button, Notice } from "@/components/ui";
import { api, ApiError } from "@/lib/api";
import { hardNavigate } from "@/lib/navigate";

export function VerifyEmailGate({ email }: { email: string }) {
  const [state, setState] = useState<"idle" | "busy" | "sent" | "error">("idle");
  const [message, setMessage] = useState("");

  async function resend() {
    setState("busy");
    try {
      await api("/v1/auth/verify-email/resend", { method: "POST" });
      setState("sent");
    } catch (err) {
      setMessage(err instanceof ApiError ? err.message : "Couldn't send a new link.");
      setState("error");
    }
  }

  async function logout() {
    await api("/v1/auth/logout", { method: "POST" }).catch(() => undefined);
    hardNavigate("/login");
  }

  return (
    <AuthShell title="Confirm your email first"
      subtitle={<>Open the link we sent to <strong className="text-ink">{email}</strong>. Then you can set up your business.</>}>
      <div className="flex flex-col gap-4">
        {state === "sent" && <Notice tone="success">A new link is on its way.</Notice>}
        {state === "error" && <Notice tone="error">{message}</Notice>}
        <Button variant="secondary" onClick={resend} busy={state === "busy"} full>Send a new link</Button>
        <Button variant="quiet" onClick={logout} full>Log out</Button>
      </div>
    </AuthShell>
  );
}
