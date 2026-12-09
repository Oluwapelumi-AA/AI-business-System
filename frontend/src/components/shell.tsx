"use client";

import * as Menu from "@radix-ui/react-dropdown-menu";
import * as RDialog from "@radix-ui/react-dialog";
import Link from "next/link";
import { useParams, usePathname, useRouter } from "next/navigation";
import { useEffect, useState, type ReactNode } from "react";

import { cx, Notice, Spinner } from "@/components/ui";
import { api, ApiError } from "@/lib/api";
import { hardNavigate } from "@/lib/navigate";
import { APP_NAME } from "@/lib/labels";
import { rememberBusiness, useAccess, useMe, useMyBusinesses } from "@/lib/queries";

type NavItem = { label: string; href?: string; perm?: string; soon?: string };

function navFor(id: string): { main: NavItem[]; settings: NavItem[] } {
  return {
    main: [
      { label: "Home", href: `/b/${id}` },
      { label: "Products", href: `/b/${id}/products`, perm: "catalog.read" },
      { label: "Customers", href: `/b/${id}/customers`, perm: "customers.read" },
      { label: "Conversations", soon: "Soon" },
      { label: "Orders", soon: "Soon" },
    ],
    settings: [
      { label: "Business details", href: `/b/${id}/settings/business`, perm: "business.read" },
      { label: "Team", href: `/b/${id}/settings/team`, perm: "members.read" },
      { label: "Roles", href: `/b/${id}/settings/roles`, perm: "roles.read" },
      { label: "Activity", href: `/b/${id}/settings/activity`, perm: "audit.read" },
    ],
  };
}

function BusinessSwitcher({ currentId, currentName }: { currentId: string; currentName: string }) {
  const router = useRouter();
  const businesses = useMyBusinesses();
  return (
    <Menu.Root>
      <Menu.Trigger className="flex w-full items-center justify-between gap-2 rounded-[var(--radius-field)] border border-line bg-surface px-3 py-2.5 text-left hover:border-ink/40">
        <span className="min-w-0">
          <span className="block text-[12px] text-muted">Business</span>
          <span className="block truncate font-medium">{currentName}</span>
        </span>
        <svg viewBox="0 0 20 20" className="h-4 w-4 shrink-0 fill-ink" aria-hidden="true"><path d="M6 8l4-4 4 4M6 12l4 4 4-4" stroke="currentColor" fill="none" strokeWidth="1.6" /></svg>
      </Menu.Trigger>
      <Menu.Portal>
        <Menu.Content align="start" sideOffset={6} className="z-50 min-w-[240px] rounded-[var(--radius-field)] border border-line bg-surface p-1.5 shadow-[0_12px_32px_rgba(27,26,58,0.14)]">
          {(businesses.data ?? []).map((b) => (
            <Menu.Item key={b.id} onSelect={() => router.push(`/b/${b.id}`)}
              className={cx("flex cursor-pointer items-center justify-between gap-4 rounded-md px-3 py-2 text-[14px] outline-none data-[highlighted]:bg-paper",
                b.id === currentId && "font-medium")}>
              <span className="truncate">{b.name}</span>
              <span className="text-[12px] text-muted">{b.role_name}</span>
            </Menu.Item>
          ))}
          <Menu.Separator className="my-1 h-px bg-line" />
          <Menu.Item onSelect={() => router.push("/onboarding")} className="cursor-pointer rounded-md px-3 py-2 text-[14px] outline-none data-[highlighted]:bg-paper">
            Create another business
          </Menu.Item>
        </Menu.Content>
      </Menu.Portal>
    </Menu.Root>
  );
}

function NavList({ items, perms, pathname, onNavigate }: { items: NavItem[]; perms: Set<string>; pathname: string; onNavigate?: () => void }) {
  return (
    <ul className="flex flex-col gap-0.5">
      {items.filter((i) => !i.perm || perms.has(i.perm)).map((item) =>
        item.href ? (
          <li key={item.label}>
            <Link href={item.href} onClick={onNavigate} aria-current={pathname === item.href ? "page" : undefined}
              className={cx("block rounded-lg px-3 py-2 text-[15px] transition-colors",
                pathname === item.href ? "bg-ink text-white" : "text-ink hover:bg-ink/5")}>
              {item.label}
            </Link>
          </li>
        ) : (
          <li key={item.label} className="flex items-center justify-between rounded-lg px-3 py-2 text-[15px] text-muted/80">
            {item.label}
            <span className="text-[12px]">{item.soon}</span>
          </li>
        ),
      )}
    </ul>
  );
}

function SidebarBody({ businessId, businessName, perms, onNavigate }: { businessId: string; businessName: string; perms: Set<string>; onNavigate?: () => void }) {
  const pathname = usePathname();
  const me = useMe();
  const nav = navFor(businessId);

  async function logout() {
    await api("/v1/auth/logout", { method: "POST" }).catch(() => undefined);
    hardNavigate("/login");
  }

  return (
    <div className="flex h-full flex-col gap-6">
      <span className="px-1 font-[family-name:var(--font-display)] text-lg font-semibold">{APP_NAME}</span>
      <BusinessSwitcher currentId={businessId} currentName={businessName} />
      <nav aria-label="Main" className="flex flex-col gap-6">
        <NavList items={nav.main} perms={perms} pathname={pathname} onNavigate={onNavigate} />
        <div>
          <p className="mb-1.5 px-3 text-[13px] font-medium text-muted">Settings</p>
          <NavList items={nav.settings} perms={perms} pathname={pathname} onNavigate={onNavigate} />
        </div>
      </nav>
      <div className="mt-auto border-t border-line pt-4">
        <p className="truncate px-3 text-sm font-medium">{me.data?.display_name}</p>
        <p className="truncate px-3 text-[13px] text-muted">{me.data?.email}</p>
        <div className="mt-2 flex flex-col">
          <Link href="/account/security" onClick={onNavigate} className="rounded-lg px-3 py-2 text-[14px] hover:bg-ink/5">Account and security</Link>
          <button onClick={logout} className="rounded-lg px-3 py-2 text-left text-[14px] hover:bg-ink/5">Log out</button>
        </div>
      </div>
    </div>
  );
}

export function BusinessShell({ children }: { children: ReactNode }) {
  const { businessId } = useParams<{ businessId: string }>();
  const access = useAccess(businessId);
  const [menuOpen, setMenuOpen] = useState(false);

  useEffect(() => {
    if (access.data) rememberBusiness(businessId);
  }, [access.data, businessId]);

  if (access.isLoading) {
    return <div className="flex min-h-dvh items-center justify-center gap-2 text-muted"><Spinner /> Loading…</div>;
  }
  if (access.isError) {
    const notFound = access.error instanceof ApiError && access.error.status === 404;
    const suspended = access.error instanceof ApiError && access.error.code === "business_suspended";
    return (
      <div className="mx-auto flex min-h-dvh max-w-md flex-col justify-center gap-4 px-6">
        <Notice tone="error">
          {suspended ? "This business is suspended. Contact support to restore access."
            : notFound ? "This business doesn't exist, or you're not a member of it."
            : "Couldn't load this business. Refresh to try again."}
        </Notice>
        <Link href="/app" className="text-sm font-medium underline underline-offset-4">Go to your businesses</Link>
      </div>
    );
  }

  const perms = new Set(access.data!.permissions);
  const name = access.data!.business.name;

  return (
    <div className="min-h-dvh lg:grid lg:grid-cols-[264px_minmax(0,1fr)]">
      <aside className="sticky top-0 hidden h-dvh border-r border-line bg-paper px-4 py-6 lg:block">
        <SidebarBody businessId={businessId} businessName={name} perms={perms} />
      </aside>

      <div className="flex items-center justify-between border-b border-line bg-paper px-4 py-3 lg:hidden">
        <span className="truncate font-medium">{name}</span>
        <RDialog.Root open={menuOpen} onOpenChange={setMenuOpen}>
          <RDialog.Trigger className="rounded-lg border border-line-strong px-3 py-1.5 text-sm font-medium">Menu</RDialog.Trigger>
          <RDialog.Portal>
            <RDialog.Overlay className="fixed inset-0 z-40 bg-ink/40" />
            <RDialog.Content className="fixed inset-y-0 left-0 z-50 w-[86%] max-w-[320px] overflow-y-auto bg-paper px-4 py-6">
              <RDialog.Title className="sr-only">Menu</RDialog.Title>
              <RDialog.Description className="sr-only">Navigation</RDialog.Description>
              <SidebarBody businessId={businessId} businessName={name} perms={perms} onNavigate={() => setMenuOpen(false)} />
            </RDialog.Content>
          </RDialog.Portal>
        </RDialog.Root>
      </div>

      <main className="px-5 py-8 sm:px-10 lg:py-12">
        <div className="mx-auto max-w-[920px]">{children}</div>
      </main>
    </div>
  );
}
