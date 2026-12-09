"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";

import { useReauth } from "@/components/reauth";
import { Button, Dialog, Field, Input, Notice, PageHeader, Skeleton } from "@/components/ui";
import { api, ApiError, type Role } from "@/lib/api";
import { PERMISSIONS } from "@/lib/labels";
import { keys } from "@/lib/queries";
import { useBusiness } from "@/lib/use-business";

export default function RolesPage() {
  const { businessId, access, can } = useBusiness();
  const qc = useQueryClient();
  const { withReauth } = useReauth();
  const [editing, setEditing] = useState<Role | "new" | null>(null);
  const [notice, setNotice] = useState<{ tone: "success" | "error"; text: string } | null>(null);
  const roles = useQuery({ queryKey: keys.roles(businessId), queryFn: () => api<Role[]>(`/v1/businesses/${businessId}/roles`) });
  const canManage = can("roles.manage");

  const del = useMutation({
    mutationFn: (r: Role) => withReauth(() => api(`/v1/businesses/${businessId}/roles/${r.id}`, { method: "DELETE" })),
    onSuccess: async (_d, r) => {
      await qc.invalidateQueries({ queryKey: keys.roles(businessId) });
      setNotice({ tone: "success", text: `Deleted “${r.name}”.` });
    },
    onError: (err) => {
      if (err instanceof ApiError && err.code === "reauth_cancelled") return;
      setNotice({ tone: "error", text: err instanceof ApiError ? err.message : "Couldn't delete the role." });
    },
  });

  return (
    <>
      <PageHeader
        title="Roles"
        description="A role is a set of things a person is allowed to do. Built-in roles can't be edited; make your own when you need something different."
        action={canManage && <Button onClick={() => setEditing("new")}>Create a role</Button>}
      />
      {notice && <div className="mb-6"><Notice tone={notice.tone}>{notice.text}</Notice></div>}
      {roles.isLoading ? (
        <div className="flex flex-col gap-3"><Skeleton className="h-24" /><Skeleton className="h-24" /></div>
      ) : roles.isError ? (
        <Notice tone="error">Couldn&apos;t load roles.</Notice>
      ) : (
        <ul className="divide-y divide-line rounded-[var(--radius-panel)] border border-line bg-surface">
          {roles.data!.map((r) => (
            <li key={r.id} className="px-5 py-5">
              <div className="flex flex-col gap-2 sm:flex-row sm:items-start sm:justify-between">
                <div>
                  <p className="font-medium">
                    {r.name}
                    {!r.is_system && <span className="ml-2 rounded-full bg-marigold-wash px-2 py-0.5 text-[12px] font-normal">Custom</span>}
                  </p>
                  {r.description && <p className="mt-0.5 text-sm text-muted">{r.description}</p>}
                </div>
                {canManage && !r.is_system && (
                  <div className="flex gap-1">
                    <Button variant="quiet" className="h-9 px-3 text-sm" onClick={() => setEditing(r)}>Edit</Button>
                    <Button variant="quiet" className="h-9 px-3 text-sm text-danger hover:bg-danger-wash"
                      onClick={() => { if (confirm(`Delete the role “${r.name}”?`)) del.mutate(r); }}>Delete</Button>
                  </div>
                )}
              </div>
              <ul className="mt-3 flex flex-wrap gap-1.5" aria-label={`What ${r.name} can do`}>
                {r.permissions.map((p) => (
                  <li key={p} className="rounded-full border border-line px-2.5 py-0.5 text-[13px] text-ink">{PERMISSIONS[p]?.label ?? p}</li>
                ))}
              </ul>
            </li>
          ))}
        </ul>
      )}
      {editing && (
        <RoleDialog role={editing === "new" ? null : editing} businessId={businessId} myPermissions={access?.permissions ?? []}
          onClose={() => setEditing(null)}
          onSaved={async (name) => {
            await qc.invalidateQueries({ queryKey: keys.roles(businessId) });
            setNotice({ tone: "success", text: `Saved “${name}”.` });
          }} />
      )}
    </>
  );
}

function RoleDialog({ role, businessId, myPermissions, onClose, onSaved }: {
  role: Role | null; businessId: string; myPermissions: string[]; onClose: () => void; onSaved: (name: string) => void;
}) {
  const { withReauth } = useReauth();
  const [name, setName] = useState(role?.name ?? "");
  const [description, setDescription] = useState(role?.description ?? "");
  const [perms, setPerms] = useState<Set<string>>(new Set(role?.permissions ?? ["business.read"]));
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const allowed = new Set(myPermissions);

  async function submit(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    const body = { name, description: description || null, permissions: [...perms] };
    try {
      await withReauth(() =>
        role
          ? api(`/v1/businesses/${businessId}/roles/${role.id}`, { method: "PATCH", body })
          : api(`/v1/businesses/${businessId}/roles`, { method: "POST", body }),
      );
      onSaved(name);
      onClose();
    } catch (err) {
      if (!(err instanceof ApiError && err.code === "reauth_cancelled"))
        setError(err instanceof ApiError ? err.message : "Couldn't save the role.");
      setBusy(false);
    }
  }

  return (
    <Dialog open onOpenChange={(v) => !v && onClose()} title={role ? `Edit ${role.name}` : "Create a role"}>
      <form onSubmit={submit} className="flex flex-col gap-5">
        {error && <Notice tone="error">{error}</Notice>}
        <Field label="Name">
          {(id) => <Input id={id} required maxLength={80} value={name} onChange={(e) => setName(e.target.value)} />}
        </Field>
        <Field label="Description" hint="Optional. Helps others pick the right role.">
          {(id, d) => <Input id={id} aria-describedby={d} maxLength={300} value={description} onChange={(e) => setDescription(e.target.value)} />}
        </Field>
        <fieldset>
          <legend className="text-sm font-medium">Allowed to</legend>
          <div className="mt-2 flex max-h-[40vh] flex-col gap-1 overflow-y-auto">
            {Object.entries(PERMISSIONS).map(([key, p]) => (
              <label key={key} className="flex cursor-pointer gap-3 rounded-lg px-2 py-2 hover:bg-paper has-[:disabled]:cursor-not-allowed has-[:disabled]:opacity-50">
                <input type="checkbox" className="mt-1 accent-[var(--color-ink)]" disabled={!allowed.has(key)} checked={perms.has(key)}
                  onChange={(e) => {
                    const nextSet = new Set(perms);
                    if (e.target.checked) nextSet.add(key); else nextSet.delete(key);
                    setPerms(nextSet);
                  }} />
                <span>
                  <span className="block text-[15px]">{p.label}</span>
                  <span className="block text-[13px] text-muted">{p.hint}</span>
                </span>
              </label>
            ))}
          </div>
          <p className="mt-2 text-[13px] text-muted">You can only give out what your own role allows.</p>
        </fieldset>
        <div className="flex justify-end gap-2">
          <Button type="button" variant="quiet" onClick={onClose}>Cancel</Button>
          <Button type="submit" busy={busy} disabled={perms.size === 0}>{role ? "Save role" : "Create role"}</Button>
        </div>
      </form>
    </Dialog>
  );
}
