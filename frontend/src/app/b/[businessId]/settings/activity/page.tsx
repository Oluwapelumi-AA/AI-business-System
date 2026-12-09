"use client";

import { useInfiniteQuery, useQuery } from "@tanstack/react-query";
import { useState } from "react";

import { Button, Notice, PageHeader, Skeleton, cx } from "@/components/ui";
import { api, type AuditPage, type Member } from "@/lib/api";
import { actionLabel } from "@/lib/labels";
import { keys } from "@/lib/queries";
import { useBusiness } from "@/lib/use-business";

export default function ActivityPage() {
  const { businessId, business, can } = useBusiness();
  const [integrity, setIntegrity] = useState<"idle" | "checking" | "ok" | "broken" | "error">("idle");

  const events = useInfiniteQuery({
    queryKey: keys.audit(businessId),
    queryFn: ({ pageParam }) =>
      api<AuditPage>(`/v1/businesses/${businessId}/audit-events?limit=50${pageParam ? `&cursor=${encodeURIComponent(pageParam)}` : ""}`),
    initialPageParam: "" as string,
    getNextPageParam: (last) => last.next_cursor ?? undefined,
  });
  const members = useQuery({
    queryKey: keys.members(businessId),
    queryFn: () => api<Member[]>(`/v1/businesses/${businessId}/members`),
    enabled: can("members.read"),
  });
  const who = (id: string | null) => members.data?.find((m) => m.user_id === id)?.display_name ?? (id ? "A former member" : "The system");

  const fmt = new Intl.DateTimeFormat(undefined, {
    dateStyle: "medium", timeStyle: "short", timeZone: business?.timezone,
  });

  async function check() {
    setIntegrity("checking");
    try {
      const page = await api<AuditPage>(`/v1/businesses/${businessId}/audit-events?limit=1&verify=true`);
      setIntegrity(page.chain_intact ? "ok" : "broken");
    } catch {
      setIntegrity("error");
    }
  }

  const items = events.data?.pages.flatMap((p) => p.items) ?? [];

  return (
    <>
      <PageHeader
        title="Activity"
        description="A permanent record of sensitive actions in this business. Entries can't be edited or deleted."
        action={<Button variant="secondary" onClick={check} busy={integrity === "checking"}>Check the record is intact</Button>}
      />
      {integrity === "ok" && <div className="mb-6"><Notice tone="success">The record is intact: no entry has been changed or removed.</Notice></div>}
      {integrity === "broken" && <div className="mb-6"><Notice tone="error">The record has been altered. Contact support immediately.</Notice></div>}
      {integrity === "error" && <div className="mb-6"><Notice tone="error">Couldn&apos;t check the record. Try again.</Notice></div>}

      {events.isLoading ? (
        <div className="flex flex-col gap-3"><Skeleton className="h-14" /><Skeleton className="h-14" /><Skeleton className="h-14" /></div>
      ) : events.isError ? (
        <Notice tone="error">Couldn&apos;t load activity.</Notice>
      ) : items.length === 0 ? (
        <p className="text-muted">Nothing recorded yet.</p>
      ) : (
        <>
          <ol className="divide-y divide-line rounded-[var(--radius-panel)] border border-line bg-surface">
            {items.map((e) => (
              <li key={e.id} className="flex flex-col gap-1 px-5 py-3.5 sm:flex-row sm:items-center sm:gap-6">
                <time dateTime={e.occurred_at} className="w-44 shrink-0 text-[13px] text-muted">{fmt.format(new Date(e.occurred_at))}</time>
                <p className="flex-1">
                  <span className="font-medium">{who(e.actor_user_id)}</span>{" "}
                  <span className={cx(e.outcome !== "success" && "text-danger")}>{actionLabel(e.action).toLowerCase()}</span>
                </p>
              </li>
            ))}
          </ol>
          {events.hasNextPage && (
            <div className="mt-6 flex justify-center">
              <Button variant="secondary" onClick={() => events.fetchNextPage()} busy={events.isFetchingNextPage}>Show older activity</Button>
            </div>
          )}
        </>
      )}
    </>
  );
}
