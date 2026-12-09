import Link from "next/link";
import type { ReactNode } from "react";

import { APP_NAME } from "@/lib/labels";

/** A customer's question becoming a written-down order: what the product does, shown once on load. */
function ConversationToOrder() {
  return (
    <div className="relative mx-auto w-full max-w-[380px]" aria-hidden="true">
      <div className="flex flex-col gap-2.5">
        <div className="reveal max-w-[85%] self-start rounded-2xl rounded-bl-md bg-white/10 px-4 py-2.5 text-[14px] text-white"
          style={{ animationDelay: "250ms" }}>
          Hi! Do you still have the green Ankara dress in size 12?
        </div>
        <div className="reveal max-w-[85%] self-end rounded-2xl rounded-br-md bg-marigold px-4 py-2.5 text-[14px] text-ink"
          style={{ animationDelay: "1200ms" }}>
          Yes, 3 left in size 12 at ₦18,500. Shall I put one aside and send your invoice?
        </div>
        <div className="reveal max-w-[85%] self-start rounded-2xl rounded-bl-md bg-white/10 px-4 py-2.5 text-[14px] text-white"
          style={{ animationDelay: "2500ms" }}>
          Yes please, deliver to Lekki.
        </div>
      </div>

      <div className="reveal mt-6 rounded-2xl bg-white p-4 text-ink shadow-[0_18px_50px_rgba(0,0,0,0.35)]"
        style={{ animationDelay: "3300ms" }}>
        <div className="flex items-baseline justify-between">
          <p className="font-[family-name:var(--font-display)] text-[17px] font-semibold">Order 1042</p>
          <span className="rounded-full bg-marigold-wash px-2.5 py-0.5 text-[12px] font-medium">Waiting for payment</span>
        </div>
        <dl className="mt-3 grid grid-cols-[1fr_auto] gap-y-1.5 text-[13px]">
          <dt className="text-muted">Green Ankara dress, size 12</dt>
          <dd className="text-right">₦18,500</dd>
          <dt className="text-muted">Delivery to Lekki</dt>
          <dd className="text-right">₦2,500</dd>
          <dt className="border-t border-line pt-1.5 font-medium">Total</dt>
          <dd className="border-t border-line pt-1.5 text-right font-semibold">₦21,000</dd>
        </dl>
      </div>
    </div>
  );
}

export function AuthShell({ title, subtitle, children, footer }: {
  title: string;
  subtitle?: ReactNode;
  children: ReactNode;
  footer?: ReactNode;
}) {
  return (
    <div className="min-h-dvh lg:grid lg:grid-cols-[minmax(0,1fr)_minmax(0,1.05fr)]">
      <aside className="relative hidden overflow-hidden bg-ink px-12 py-14 text-white lg:flex lg:flex-col">
        <Link href="/" className="font-[family-name:var(--font-display)] text-lg font-semibold">{APP_NAME}</Link>
        <div className="flex flex-1 flex-col justify-center py-10">
          <h2 className="mb-10 max-w-md text-[34px] font-semibold leading-[1.1]">
            Every message answered. Every sale written down.
          </h2>
          <ConversationToOrder />
        </div>
        <p className="max-w-sm text-[13px] text-white/60">
          Your assistant answers from your real prices and stock, and you approve anything that matters.
        </p>
      </aside>

      <main className="flex min-h-dvh flex-col px-6 py-8 sm:px-10 lg:py-14">
        <Link href="/" className="font-[family-name:var(--font-display)] text-lg font-semibold lg:hidden">{APP_NAME}</Link>
        <div className="mx-auto flex w-full max-w-[400px] flex-1 flex-col justify-center py-10">
          <h1 className="text-[30px] font-semibold">{title}</h1>
          {subtitle && <p className="mt-2 text-muted">{subtitle}</p>}
          <div className="mt-8">{children}</div>
          {footer && <div className="mt-8 text-sm text-muted">{footer}</div>}
        </div>
      </main>
    </div>
  );
}
