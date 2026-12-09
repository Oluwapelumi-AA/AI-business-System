"use client";

import { MutationCache, QueryCache, QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { useState, type ReactNode } from "react";

import { ApiError } from "@/lib/api";
import { hardNavigate } from "@/lib/navigate";
import { ReauthProvider } from "@/components/reauth";

function onAuthError(err: unknown) {
  if (!(err instanceof ApiError) || err.status !== 401 || typeof window === "undefined") return;
  const here = window.location.pathname + window.location.search;
  if (err.code === "mfa_required") {
    hardNavigate(`/login/verify?next=${encodeURIComponent(here)}`);
  } else if (!window.location.pathname.startsWith("/login")) {
    hardNavigate(`/login?next=${encodeURIComponent(here)}`);
  }
}

export function Providers({ children }: { children: ReactNode }) {
  const [client] = useState(
    () =>
      new QueryClient({
        queryCache: new QueryCache({ onError: onAuthError }),
        mutationCache: new MutationCache({ onError: onAuthError }),
        defaultOptions: {
          queries: {
            staleTime: 30_000,
            refetchOnWindowFocus: false,
            retry: (count, err) => !(err instanceof ApiError && err.status < 500) && count < 2,
          },
        },
      }),
  );
  return (
    <QueryClientProvider client={client}>
      <ReauthProvider>{children}</ReauthProvider>
    </QueryClientProvider>
  );
}
