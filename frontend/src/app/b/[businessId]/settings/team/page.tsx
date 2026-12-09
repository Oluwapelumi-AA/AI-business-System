"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";

import { useReauth } from "@/components/reauth";
import { Button, Dialog, Field, Input, Notice, PageHeader, Select, Skeleton } from "@/components/ui";
import { api, ApiError, newIdempotencyKey, type Invitation, type Member, type Role } from "@/lib/api";
import { keys, useMe } from "@/lib/queries";
import { useBusiness } from "@/lib/use-business";

const dateFmt = new Intl.DateTimeFormat(undefined, { day: "numeric", month: "short", year: "numeric" });

export default function TeamPage() {
  const { businessId, access, can, isOwner } = useBusiness();
  const qc = useQueryClient();
  const me = useMe();
  const { withReauth } = useReauth();
  const [inviteOpen, setInviteOpen] = useState(false);
  const [notice, setNotice] = useState<{ tone: "success" | "error"; text: string } | null>(null);

  const members = useQuery({ queryKey: keys.members(businessId), queryFn: () => api<Member[]>(`/v1/businesses/${businessId}/members`) });
  const roles = useQuery({ queryKey: keys.roles(businessId), queryFn: () => api<Role[]>(`/v1/businesses/${businessId}/roles`), enabled: can("roles.read") });
  const invitations = useQuery({
    queryKey: keys.invitations(businessId),
    queryFn: () => api<Invitation[]>(`/v1/businesses/${businessId}/invitations`),
    enabled: can("members.invite"),
  });

  const myPerms = new Set(access?.permissions ?? []);
  const grantable = (roles.data ?? []).filter((r) => (r.key !== "owner" || isOwner) && r.permissions.every((p) => myPerms.has(p)));
  const roleName = (id: string) => roles.data?.find((r) => r.id === id)?.name ?? "";

  const refresh = () => Promise.all([
    qc.invalidateQueries({ queryKey: keys.members(businessId) }),
    qc.invalidateQueries({ queryKey: keys.invitations(businessId) }),
  ]);

  const report = (err: unknown) => {
    if (err instanceof ApiError && err.code === "reauth_cancelled") return;
    setNotice({ tone: "error", text: err instanceof ApiError ? err.message : "Something went wrong." });
  };

  const changeRole = useMutation({
    mutationFn: ({ member, roleId }: { member: Member; roleId: string }) =>
      withReauth(() => api(`/v1/businesses/${businessId}/members/${member.id}`, { method: "PATCH", body: { role_id: roleId } })),
    onSuccess: async (_d, { member, roleId }) => {
      await refresh();
      setNotice({ tone: "success", text: `${member.display_name} is now ${roleName(roleId).toLowerCase()}.` });
    },
    onError: report,
  });

  const remove = useMutation({
    mutationFn: (member: Member) => withReauth(() => api(`/v1/businesses/${businessId}/members/${member.id}`, { method: "DELETE" })),
    onSuccess: async (_d, member) => {
      await refresh();
      setNotice({ tone: "success", text: `${member.display_name} no longer has access.` });
    },
    onError: report,
  });

  const revoke = useMutation({
    mutationFn: (inv: Invitation) => api(`/v1/businesses/${businessId}/invitations/${inv.id}`, { method: "DELETE" }),
    onSuccess: async (_d, inv) => {
      await refresh();
      setNotice({ tone: "success", text: `Invitation to ${inv.email} cancelled.` });
    },
    onError: report,
  });

  const pending = (invitations.data ?? []).filter((i) => !i.accepted_at && !i.revoked_at && new Date(i.expires_at) > new Date());
  const canManage = can("members.manage");

  return (
    <>
      <PageHeader
        title="Team"
        description="Everyone who can log in to this business, and what they're allowed to do."
        action={can("members.invite") && <Button onClick={() => setInviteOpen(true)}>Invite someone</Button>}
      />
      {notice && <div className="mb-6"><Notice tone={notice.tone}>{notice.text}</Notice></div>}

      <section aria-labelledby="members-heading">
        <h2 id="members-heading" className="sr-only">Members</h2>
        {members.isLoading ? (
          <div className="flex flex-col gap-3"><Skeleton className="h-16" /><Skeleton className="h-16" /></div>
        ) : members.isError ? (
          <Notice tone="error">Couldn&apos;t load the team.</Notice>
        ) : (
          <ul className="divide-y divide-line rounded-[var(--radius-panel)] border border-line bg-surface">
            {members.data!.map((m) => {
              const isMe = m.user_id === me.data?.id;
              const editable = canManage && !isMe && roles.data && (m.role_key !== "owner" || isOwner);
              return (
                <li key={m.id} className="flex flex-col gap-3 px-5 py-4 sm:flex-row sm:items-center">
                  <div className="min-w-0 flex-1">
                    <p className="truncate font-medium">{m.display_name}{isMe && <span className="font-normal text-muted"> (you)</span>}</p>
                    <p className="truncate text-sm text-muted">{m.email}</p>
                  </div>
                  {editable ? (
                    <div className="flex items-center gap-2">
                      <label className="sr-only" htmlFor={`role-${m.id}`}>Role for {m.display_name}</label>
                      <Select id={`role-${m.id}`} className="h-10 w-auto min-w-[200px]" value={m.role_id}
                        disabled={changeRole.isPending}
                        onChange={(e) => changeRole.mutate({ member: m, roleId: e.target.value })}>
                        {!grantable.some((r) => r.id === m.role_id) && <option value={m.role_id}>{roleName(m.role_id)}</option>}
                        {grantable.map((r) => <option key={r.id} value={r.id}>{r.name}</option>)}
                      </Select>
                      <Button variant="quiet" className="h-10 px-3 text-danger hover:bg-danger-wash"
                        onClick={() => { if (confirm(`Remove ${m.display_name} from this business?`)) remove.mutate(m); }}>
                        Remove
                      </Button>
                    </div>
                  ) : (
                    <span className="text-sm text-muted">{roleName(m.role_id) || m.role_key}</span>
                  )}
                </li>
              );
            })}
          </ul>
        )}
      </section>

      {can("members.invite") && (
        <section className="mt-10" aria-labelledby="pending-heading">
          <h2 id="pending-heading" className="text-xl font-semibold">Waiting to join</h2>
          {pending.length === 0 ? (
            <p className="mt-3 text-sm text-muted">No open invitations.</p>
          ) : (
            <ul className="mt-4 divide-y divide-line rounded-[var(--radius-panel)] border border-line bg-surface">
              {pending.map((inv) => (
                <li key={inv.id} className="flex flex-col gap-2 px-5 py-4 sm:flex-row sm:items-center">
                  <div className="min-w-0 flex-1">
                    <p className="truncate font-medium">{inv.email}</p>
                    <p className="text-sm text-muted">{roleName(inv.role_id)}, expires {dateFmt.format(new Date(inv.expires_at))}</p>
                  </div>
                  <Button variant="quiet" className="h-10 px-3" busy={revoke.isPending && revoke.variables?.id === inv.id}
                    onClick={() => revoke.mutate(inv)}>Cancel invitation</Button>
                </li>
              ))}
            </ul>
          )}
        </section>
      )}

      <InviteDialog open={inviteOpen} onOpenChange={setInviteOpen} businessId={businessId} roles={grantable}
        onInvited={async (email) => { await refresh(); setNotice({ tone: "success", text: `Invitation sent to ${email}.` }); }} />
    </>
  );
}

function InviteDialog({ open, onOpenChange, businessId, roles, onInvited }: {
  open: boolean; onOpenChange: (v: boolean) => void; businessId: string; roles: Role[]; onInvited: (email: string) => void;
}) {
  const [email, setEmail] = useState("");
  const [roleId, setRoleId] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const defaultRole = roles.find((r) => r.key === "sales") ?? roles.find((r) => r.key !== "owner");

  async function submit(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await api(`/v1/businesses/${businessId}/invitations`, {
        method: "POST", body: { email, role_id: roleId || defaultRole?.id }, idempotencyKey: newIdempotencyKey(),
      });
      onOpenChange(false);
      onInvited(email);
      setEmail("");
      setRoleId("");
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Couldn't send the invitation.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <Dialog open={open} onOpenChange={onOpenChange} title="Invite someone" description="They'll get an email with a link that works for 7 days.">
      <form onSubmit={submit} className="flex flex-col gap-5">
        {error && <Notice tone="error">{error}</Notice>}
        <Field label="Email">
          {(id) => <Input id={id} type="email" required autoFocus value={email} onChange={(e) => setEmail(e.target.value)} />}
        </Field>
        <Field label="Role" hint={roles.find((r) => r.id === (roleId || defaultRole?.id))?.description ?? undefined}>
          {(id, d) => (
            <Select id={id} aria-describedby={d} value={roleId || defaultRole?.id || ""} onChange={(e) => setRoleId(e.target.value)}>
              {roles.map((r) => <option key={r.id} value={r.id}>{r.name}</option>)}
            </Select>
          )}
        </Field>
        <div className="flex justify-end gap-2">
          <Button type="button" variant="quiet" onClick={() => onOpenChange(false)}>Cancel</Button>
          <Button type="submit" busy={busy} disabled={!roles.length}>Send invitation</Button>
        </div>
      </form>
    </Dialog>
  );
}
