"use client";

import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { Suspense } from "react";
import { useQuery } from "@tanstack/react-query";

import { Notice, cx } from "@/components/ui";
import { api, type Member } from "@/lib/api";
import { industryLabel, languageLabel } from "@/lib/labels";
import { keys, useCountries, useMe, useProducts } from "@/lib/queries";
import { useBusiness } from "@/lib/use-business";

function greeting(timezone: string): string {
  const hour = Number(new Intl.DateTimeFormat("en-GB", { hour: "numeric", hourCycle: "h23", timeZone: timezone }).format(new Date()));
  return hour < 12 ? "Good morning" : hour < 17 ? "Good afternoon" : "Good evening";
}

type Step = { title: string; body: string; state: "done" | "todo" | "later"; href?: string; cta?: string };

function Banner() {
  const params = useSearchParams();
  if (params.get("welcome")) return <div className="mb-8"><Notice tone="success">Your business is set up. Here&apos;s what comes next.</Notice></div>;
  if (params.get("joined")) return <div className="mb-8"><Notice tone="success">You&apos;ve joined the team.</Notice></div>;
  return null;
}

export default function HomePage() {
  const { businessId, business, access, can } = useBusiness();
  const me = useMe();
  const countries = useCountries();
  const members = useQuery({
    queryKey: keys.members(businessId),
    queryFn: () => api<Member[]>(`/v1/businesses/${businessId}/members`),
    enabled: can("members.read"),
  });
  const products = useProducts(businessId, "active", can("catalog.read"));
  if (!business || !access) return null;

  const countryName = countries.data?.find((c) => c.code === business.country_code)?.name ?? business.country_code;
  const teamDone = (members.data?.length ?? 0) > 1;
  const firstName = me.data?.display_name.split(" ")[0];
  const hasProducts = (products.data?.items.length ?? 0) > 0;

  const steps: Step[] = [
    { title: "Create your business", body: `${business.name} is set up to sell in ${countryName} in ${business.currency}.`, state: "done" },
    can("catalog.manage")
      ? {
          title: "Add your products",
          body: hasProducts ? "Your catalogue has products and services in it." : "Prices and stock, so your assistant can answer from real numbers.",
          state: hasProducts ? "done" : "todo",
          href: `/b/${businessId}/products`,
          cta: "Add products",
        }
      : { title: "Add your products", body: "An owner or admin sets up the catalogue.", state: "later" },
    { title: "Connect WhatsApp or Instagram", body: "Let your assistant reply to customers where they already message you.", state: "later" },
    can("members.invite")
      ? {
          title: "Invite your team",
          body: teamDone ? "Your team has access." : "Give staff their own login, with only the access they need.",
          state: teamDone ? "done" : "todo",
          href: `/b/${businessId}/settings/team`,
          cta: "Invite someone",
        }
      : { title: "Invite your team", body: "An owner or admin invites staff and chooses what they can do.", state: "later" },
  ];

  return (
    <>
      <Suspense><Banner /></Suspense>
      <h1 className="text-[30px] font-semibold sm:text-[36px]">
        {greeting(business.timezone)}{firstName ? `, ${firstName}` : ""}
      </h1>
      <p className="mt-2 text-muted">You&apos;re signed in to {business.name} as {access.role_name.toLowerCase()}.</p>

      <section className="mt-10" aria-labelledby="setup-heading">
        <h2 id="setup-heading" className="text-xl font-semibold">Get ready to sell</h2>
        <ol className="mt-4 divide-y divide-line rounded-[var(--radius-panel)] border border-line bg-surface">
          {steps.map((s, i) => (
            <li key={s.title} className="flex gap-4 px-5 py-5">
              <span aria-hidden="true"
                className={cx("flex h-8 w-8 shrink-0 items-center justify-center rounded-full text-sm font-semibold",
                  s.state === "done" ? "bg-leaf text-white" : s.state === "todo" ? "bg-marigold text-ink" : "border border-line-strong text-muted")}>
                {s.state === "done" ? "✓" : i + 1}
              </span>
              <div className="min-w-0 flex-1">
                <p className={cx("font-medium", s.state === "later" && "text-muted")}>
                  {s.title}
                  <span className="sr-only">{s.state === "done" ? " (done)" : s.state === "later" ? " (not available yet)" : ""}</span>
                </p>
                <p className="mt-0.5 text-sm text-muted">{s.body}</p>
              </div>
              {s.state === "todo" && s.href && (
                <Link href={s.href} className="self-center whitespace-nowrap rounded-full border border-line-strong px-4 py-2 text-sm font-medium hover:border-ink">
                  {s.cta}
                </Link>
              )}
            </li>
          ))}
        </ol>
      </section>

      <section className="mt-10" aria-labelledby="details-heading">
        <div className="flex items-baseline justify-between">
          <h2 id="details-heading" className="text-xl font-semibold">Business details</h2>
          {can("business.update") && (
            <Link href={`/b/${businessId}/settings/business`} className="text-sm text-muted underline underline-offset-4 hover:text-ink">Edit</Link>
          )}
        </div>
        <dl className="mt-4 grid gap-x-8 gap-y-4 sm:grid-cols-3">
          {[
            ["What you sell", industryLabel(business.industry)],
            ["Country", countryName],
            ["Currency", business.currency],
            ["Time zone", business.timezone.replaceAll("_", " ")],
            ["Customer language", languageLabel(business.default_language)],
          ].map(([k, v]) => (
            <div key={k}>
              <dt className="text-[13px] text-muted">{k}</dt>
              <dd className="mt-0.5 font-medium">{v}</dd>
            </div>
          ))}
        </dl>
      </section>
    </>
  );
}
