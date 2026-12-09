import { Suspense, type ReactNode } from "react";

import { BusinessShell } from "@/components/shell";

export default function BusinessLayout({ children }: { children: ReactNode }) {
  return (
    <Suspense>
      <BusinessShell>{children}</BusinessShell>
    </Suspense>
  );
}
