import { Suspense } from "react";

import { AuthShell } from "@/components/auth-shell";
import { LoginForm } from "./login-form";

export const metadata = { title: "Log in" };

export default function LoginPage() {
  return (
    <AuthShell title="Log in" subtitle="Welcome back.">
      <Suspense>
        <LoginForm />
      </Suspense>
    </AuthShell>
  );
}
