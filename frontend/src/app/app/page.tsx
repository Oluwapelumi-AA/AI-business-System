"use client";

import { useRouter } from "next/navigation";
import { useEffect } from "react";

import { Spinner } from "@/components/ui";
import { lastBusiness, useMe, useMyBusinesses } from "@/lib/queries";
import { VerifyEmailGate } from "./verify-gate";

/** Sends a signed-in person to the right place: confirm email, create a business, or their last business. */
export default function AppEntry() {
  const router = useRouter();
  const me = useMe();
  const verified = me.data?.email_verified === true;
  const businesses = useMyBusinesses(verified);

  useEffect(() => {
    if (!businesses.data) return;
    if (businesses.data.length === 0) {
      router.replace("/onboarding");
      return;
    }
    const last = lastBusiness();
    const target = businesses.data.find((b) => b.id === last) ?? businesses.data[0];
    router.replace(`/b/${target.id}`);
  }, [businesses.data, router]);

  if (me.data && !verified) return <VerifyEmailGate email={me.data.email} />;
  return (
    <div className="flex min-h-dvh items-center justify-center gap-2 text-muted">
      <Spinner /> Opening your workspace…
    </div>
  );
}
