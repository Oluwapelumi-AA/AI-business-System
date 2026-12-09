"use client";

import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";

import { Button, Dialog, Field, Input, Notice, PageHeader, Skeleton } from "@/components/ui";
import { api, ApiError, fieldErrors, newIdempotencyKey, type Customer } from "@/lib/api";
import { keys, useCustomers } from "@/lib/queries";
import { useBusiness } from "@/lib/use-business";

export default function CustomersPage() {
  const { businessId, can } = useBusiness();
  const qc = useQueryClient();
  const [statusFilter, setStatusFilter] = useState<"active" | "archived">("active");
  const [addOpen, setAddOpen] = useState(false);
  const [notice, setNotice] = useState<{ tone: "success" | "error"; text: string } | null>(null);

  const canManage = can("customers.manage");
  const customers = useCustomers(businessId, statusFilter);

  const refresh = () => qc.invalidateQueries({ queryKey: keys.customers(businessId) });

  const archive = useMutation({
    mutationFn: (c: Customer) =>
      api(`/v1/businesses/${businessId}/customers/${c.id}`, {
        method: "PATCH",
        body: { status: c.status === "active" ? "archived" : "active" },
      }),
    onSuccess: async (_d, c) => {
      await refresh();
      setNotice({ tone: "success", text: `${c.name} ${c.status === "active" ? "archived" : "restored"}.` });
    },
    onError: (err) => setNotice({ tone: "error", text: err instanceof ApiError ? err.message : "Something went wrong." }),
  });

  return (
    <>
      <PageHeader
        title="Customers"
        description="Everyone who buys from you, so your assistant and your team have their history."
        action={canManage && <Button onClick={() => setAddOpen(true)}>Add customer</Button>}
      />
      {notice && <div className="mb-6"><Notice tone={notice.tone}>{notice.text}</Notice></div>}

      <div className="mb-4 flex gap-2">
        {(["active", "archived"] as const).map((s) => (
          <button
            key={s}
            onClick={() => setStatusFilter(s)}
            className={`rounded-full border px-4 py-1.5 text-sm font-medium capitalize ${statusFilter === s ? "border-ink bg-ink text-white" : "border-line-strong text-ink"}`}
          >
            {s}
          </button>
        ))}
      </div>

      {customers.isLoading ? (
        <div className="flex flex-col gap-3"><Skeleton className="h-16" /><Skeleton className="h-16" /></div>
      ) : customers.isError ? (
        <Notice tone="error">Couldn&apos;t load customers.</Notice>
      ) : customers.data!.items.length === 0 ? (
        <p className="text-sm text-muted">{statusFilter === "active" ? "No customers yet." : "No archived customers."}</p>
      ) : (
        <ul className="divide-y divide-line rounded-[var(--radius-panel)] border border-line bg-surface">
          {customers.data!.items.map((c) => (
            <li key={c.id} className="flex flex-col gap-2 px-5 py-4 sm:flex-row sm:items-center">
              <div className="min-w-0 flex-1">
                <p className="truncate font-medium">{c.name}</p>
                <p className="truncate text-sm text-muted">{[c.email, c.phone].filter(Boolean).join(" · ") || "No contact details"}</p>
              </div>
              {canManage && (
                <Button variant="quiet" className="h-10 px-3" busy={archive.isPending && archive.variables?.id === c.id}
                  onClick={() => archive.mutate(c)}>
                  {c.status === "active" ? "Archive" : "Restore"}
                </Button>
              )}
            </li>
          ))}
        </ul>
      )}

      <AddCustomerDialog
        open={addOpen}
        onOpenChange={setAddOpen}
        businessId={businessId}
        onAdded={async (name) => {
          await refresh();
          setNotice({ tone: "success", text: `${name} added.` });
        }}
      />
    </>
  );
}

function AddCustomerDialog({
  open,
  onOpenChange,
  businessId,
  onAdded,
}: {
  open: boolean;
  onOpenChange: (v: boolean) => void;
  businessId: string;
  onAdded: (name: string) => void;
}) {
  const [form, setForm] = useState({ name: "", email: "", phone: "", notes: "" });
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function submit(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    setErrors({});
    try {
      await api(`/v1/businesses/${businessId}/customers`, {
        method: "POST",
        idempotencyKey: newIdempotencyKey(),
        body: { name: form.name, email: form.email || null, phone: form.phone || null, notes: form.notes || null },
      });
      onOpenChange(false);
      onAdded(form.name);
      setForm({ name: "", email: "", phone: "", notes: "" });
    } catch (err) {
      setErrors(fieldErrors(err));
      setError(err instanceof ApiError ? err.message : "Couldn't add this customer.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <Dialog open={open} onOpenChange={onOpenChange} title="Add customer" description="You can edit or archive this later.">
      <form onSubmit={submit} className="flex flex-col gap-5">
        {error && <Notice tone="error">{error}</Notice>}
        <Field label="Name" error={errors.name}>
          {(id, d) => <Input id={id} aria-describedby={d} required autoFocus maxLength={160} value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} />}
        </Field>
        <div className="grid gap-5 sm:grid-cols-2">
          <Field label="Email" hint="Optional" error={errors.email}>
            {(id, d) => <Input id={id} aria-describedby={d} type="email" value={form.email} onChange={(e) => setForm({ ...form, email: e.target.value })} />}
          </Field>
          <Field label="Phone" hint="Optional" error={errors.phone}>
            {(id, d) => <Input id={id} aria-describedby={d} maxLength={32} value={form.phone} onChange={(e) => setForm({ ...form, phone: e.target.value })} />}
          </Field>
        </div>
        <Field label="Notes" hint="Optional" error={errors.notes}>
          {(id, d) => <Input id={id} aria-describedby={d} maxLength={2000} value={form.notes} onChange={(e) => setForm({ ...form, notes: e.target.value })} />}
        </Field>
        <div className="flex justify-end gap-2">
          <Button type="button" variant="quiet" onClick={() => onOpenChange(false)}>Cancel</Button>
          <Button type="submit" busy={busy}>Add</Button>
        </div>
      </form>
    </Dialog>
  );
}
