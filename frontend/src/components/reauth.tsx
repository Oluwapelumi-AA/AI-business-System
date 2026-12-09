"use client";

// Sensitive actions (role changes, removing people) need a password confirmed in the
// last 15 minutes. withReauth() runs the action; if the API answers reauth_required it
// asks for the password once and retries.

import { createContext, useCallback, useContext, useRef, useState, type FormEvent, type ReactNode } from "react";

import { api, ApiError } from "@/lib/api";
import { Button, Dialog, Field, Input, Notice } from "@/components/ui";

type Ctx = { withReauth: <T>(action: () => Promise<T>) => Promise<T> };
const ReauthContext = createContext<Ctx | null>(null);

export function useReauth(): Ctx {
  const ctx = useContext(ReauthContext);
  if (!ctx) throw new Error("useReauth outside ReauthProvider");
  return ctx;
}

export function ReauthProvider({ children }: { children: ReactNode }) {
  const [open, setOpen] = useState(false);
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const pending = useRef<{ resolve: () => void; reject: (e: unknown) => void } | null>(null);

  const ask = () =>
    new Promise<void>((resolve, reject) => {
      pending.current = { resolve, reject };
      setPassword("");
      setError(null);
      setOpen(true);
    });

  const withReauth = useCallback(async <T,>(action: () => Promise<T>): Promise<T> => {
    try {
      return await action();
    } catch (err) {
      if (err instanceof ApiError && err.code === "reauth_required") {
        await ask();
        return await action();
      }
      throw err;
    }
  }, []);

  async function submit(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await api("/v1/auth/reauthenticate", { method: "POST", body: { password } });
      setOpen(false);
      pending.current?.resolve();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Couldn't confirm your password.");
    } finally {
      setBusy(false);
    }
  }

  function cancel(v: boolean) {
    if (!v) {
      setOpen(false);
      pending.current?.reject(new ApiError(403, "reauth_cancelled", "Cancelled."));
    }
  }

  return (
    <ReauthContext.Provider value={{ withReauth }}>
      {children}
      <Dialog open={open} onOpenChange={cancel} title="Confirm your password" description="For your security, confirm it's you before changing who has access.">
        <form onSubmit={submit} className="flex flex-col gap-4">
          {error && <Notice tone="error">{error}</Notice>}
          <Field label="Password">
            {(id, d) => (
              <Input id={id} aria-describedby={d} type="password" autoComplete="current-password" autoFocus
                value={password} onChange={(e) => setPassword(e.target.value)} required />
            )}
          </Field>
          <div className="flex justify-end gap-2">
            <Button type="button" variant="quiet" onClick={() => cancel(false)}>Cancel</Button>
            <Button type="submit" busy={busy}>Confirm</Button>
          </div>
        </form>
      </Dialog>
    </ReauthContext.Provider>
  );
}
