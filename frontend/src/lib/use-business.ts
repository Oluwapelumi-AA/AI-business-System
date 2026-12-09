"use client";

import { useParams } from "next/navigation";

import { useAccess } from "@/lib/queries";

/** Current business, the caller's role and a permission check. Only used inside the business shell. */
export function useBusiness() {
  const { businessId } = useParams<{ businessId: string }>();
  const access = useAccess(businessId);
  const perms = new Set(access.data?.permissions ?? []);
  return {
    businessId,
    access: access.data,
    business: access.data?.business,
    can: (p: string) => perms.has(p),
    isOwner: access.data?.role_key === "owner",
  };
}
