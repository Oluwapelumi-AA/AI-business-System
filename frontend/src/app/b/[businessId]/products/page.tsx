"use client";

import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";

import { Button, Dialog, Field, Input, Notice, PageHeader, Select, Skeleton } from "@/components/ui";
import { api, ApiError, fieldErrors, newIdempotencyKey, type Product, type ProductCategory } from "@/lib/api";
import { keys, useCategories, useCountries, useProducts } from "@/lib/queries";
import { useBusiness } from "@/lib/use-business";

function minorUnits(currency: string, countries: ReturnType<typeof useCountries>["data"]): number {
  for (const country of countries ?? []) {
    const match = country.currencies.find((c) => c.code === currency);
    if (match) return match.minor_units;
  }
  return 2;
}

function formatPrice(minor: number, currency: string, units: number): string {
  return new Intl.NumberFormat(undefined, { style: "currency", currency, minimumFractionDigits: units }).format(
    minor / 10 ** units,
  );
}

export default function ProductsPage() {
  const { businessId, business, can } = useBusiness();
  const qc = useQueryClient();
  const countries = useCountries();
  const [statusFilter, setStatusFilter] = useState<"active" | "archived">("active");
  const [addOpen, setAddOpen] = useState(false);
  const [categoriesOpen, setCategoriesOpen] = useState(false);
  const [notice, setNotice] = useState<{ tone: "success" | "error"; text: string } | null>(null);

  const canManage = can("catalog.manage");
  const products = useProducts(businessId, statusFilter);
  const categories = useCategories(businessId);
  const categoryName = (id: string | null) => categories.data?.find((c) => c.id === id)?.name ?? "Uncategorised";
  const units = business ? minorUnits(business.currency, countries.data) : 2;

  const refresh = () => qc.invalidateQueries({ queryKey: keys.products(businessId) });

  const archive = useMutation({
    mutationFn: (p: Product) =>
      api(`/v1/businesses/${businessId}/products/${p.id}`, {
        method: "PATCH",
        body: { status: p.status === "active" ? "archived" : "active" },
      }),
    onSuccess: async (_d, p) => {
      await refresh();
      setNotice({ tone: "success", text: `${p.name} ${p.status === "active" ? "archived" : "restored"}.` });
    },
    onError: (err) => setNotice({ tone: "error", text: err instanceof ApiError ? err.message : "Something went wrong." }),
  });

  if (!business) return null;

  return (
    <>
      <PageHeader
        title="Products and services"
        description="What you sell, with prices your assistant can quote from."
        action={
          canManage && (
            <div className="flex gap-2">
              <Button variant="secondary" onClick={() => setCategoriesOpen(true)}>Manage categories</Button>
              <Button onClick={() => setAddOpen(true)}>Add product</Button>
            </div>
          )
        }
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

      {products.isLoading ? (
        <div className="flex flex-col gap-3"><Skeleton className="h-16" /><Skeleton className="h-16" /></div>
      ) : products.isError ? (
        <Notice tone="error">Couldn&apos;t load products.</Notice>
      ) : products.data!.items.length === 0 ? (
        <p className="text-sm text-muted">{statusFilter === "active" ? "No products yet." : "No archived products."}</p>
      ) : (
        <ul className="divide-y divide-line rounded-[var(--radius-panel)] border border-line bg-surface">
          {products.data!.items.map((p) => (
            <li key={p.id} className="flex flex-col gap-2 px-5 py-4 sm:flex-row sm:items-center">
              <div className="min-w-0 flex-1">
                <p className="truncate font-medium">
                  {p.name} <span className="font-normal text-muted">({p.kind})</span>
                </p>
                <p className="truncate text-sm text-muted">
                  {categoryName(p.category_id)}
                  {p.sku ? ` · SKU ${p.sku}` : ""}
                  {p.track_inventory ? ` · ${p.stock_qty} in stock` : ""}
                </p>
              </div>
              <div className="flex items-center gap-4">
                <span className="font-medium">{formatPrice(p.price_minor, business.currency, units)}</span>
                {canManage && (
                  <Button variant="quiet" className="h-10 px-3" busy={archive.isPending && archive.variables?.id === p.id}
                    onClick={() => archive.mutate(p)}>
                    {p.status === "active" ? "Archive" : "Restore"}
                  </Button>
                )}
              </div>
            </li>
          ))}
        </ul>
      )}

      <AddProductDialog
        open={addOpen}
        onOpenChange={setAddOpen}
        businessId={businessId}
        categories={categories.data ?? []}
        priceUnits={units}
        onAdded={async (name) => {
          await refresh();
          setNotice({ tone: "success", text: `${name} added.` });
        }}
      />
      <CategoriesDialog open={categoriesOpen} onOpenChange={setCategoriesOpen} businessId={businessId} categories={categories.data ?? []} />
    </>
  );
}

function AddProductDialog({
  open,
  onOpenChange,
  businessId,
  categories,
  priceUnits,
  onAdded,
}: {
  open: boolean;
  onOpenChange: (v: boolean) => void;
  businessId: string;
  categories: ProductCategory[];
  priceUnits: number;
  onAdded: (name: string) => void;
}) {
  const [form, setForm] = useState({
    kind: "product" as "product" | "service",
    name: "",
    sku: "",
    categoryId: "",
    price: "",
    trackInventory: false,
    stockQty: "0",
  });
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function submit(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    setErrors({});
    try {
      await api(`/v1/businesses/${businessId}/products`, {
        method: "POST",
        idempotencyKey: newIdempotencyKey(),
        body: {
          kind: form.kind,
          name: form.name,
          sku: form.sku || null,
          category_id: form.categoryId || null,
          price_minor: Math.round(Number(form.price || 0) * 10 ** priceUnits),
          track_inventory: form.kind === "product" ? form.trackInventory : false,
          stock_qty: form.trackInventory ? Number(form.stockQty || 0) : 0,
        },
      });
      onOpenChange(false);
      onAdded(form.name);
      setForm({ kind: "product", name: "", sku: "", categoryId: "", price: "", trackInventory: false, stockQty: "0" });
    } catch (err) {
      setErrors(fieldErrors(err));
      setError(err instanceof ApiError ? err.message : "Couldn't add this item.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <Dialog open={open} onOpenChange={onOpenChange} title="Add product or service" description="You can edit or archive this later.">
      <form onSubmit={submit} className="flex flex-col gap-5">
        {error && <Notice tone="error">{error}</Notice>}
        <Field label="Type">
          {(id) => (
            <Select id={id} value={form.kind} onChange={(e) => setForm({ ...form, kind: e.target.value as "product" | "service" })}>
              <option value="product">Product</option>
              <option value="service">Service</option>
            </Select>
          )}
        </Field>
        <Field label="Name" error={errors.name}>
          {(id, d) => <Input id={id} aria-describedby={d} required autoFocus maxLength={200} value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} />}
        </Field>
        <Field label="Category">
          {(id) => (
            <Select id={id} value={form.categoryId} onChange={(e) => setForm({ ...form, categoryId: e.target.value })}>
              <option value="">Uncategorised</option>
              {categories.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
            </Select>
          )}
        </Field>
        <div className="grid gap-5 sm:grid-cols-2">
          <Field label="Price" error={errors.price_minor}>
            {(id, d) => <Input id={id} aria-describedby={d} type="number" min={0} step="0.01" required value={form.price} onChange={(e) => setForm({ ...form, price: e.target.value })} />}
          </Field>
          <Field label="SKU" hint="Optional" error={errors.sku}>
            {(id, d) => <Input id={id} aria-describedby={d} maxLength={64} value={form.sku} onChange={(e) => setForm({ ...form, sku: e.target.value })} />}
          </Field>
        </div>
        {form.kind === "product" && (
          <div className="flex flex-col gap-3 rounded-[var(--radius-field)] border border-line bg-surface p-4">
            <label className="flex items-center gap-2 text-sm font-medium">
              <input type="checkbox" checked={form.trackInventory} onChange={(e) => setForm({ ...form, trackInventory: e.target.checked })} />
              Track stock for this product
            </label>
            {form.trackInventory && (
              <Field label="Starting stock quantity">
                {(id) => <Input id={id} type="number" min={0} step="1" value={form.stockQty} onChange={(e) => setForm({ ...form, stockQty: e.target.value })} />}
              </Field>
            )}
          </div>
        )}
        <div className="flex justify-end gap-2">
          <Button type="button" variant="quiet" onClick={() => onOpenChange(false)}>Cancel</Button>
          <Button type="submit" busy={busy}>Add</Button>
        </div>
      </form>
    </Dialog>
  );
}

function CategoriesDialog({
  open,
  onOpenChange,
  businessId,
  categories,
}: {
  open: boolean;
  onOpenChange: (v: boolean) => void;
  businessId: string;
  categories: ProductCategory[];
}) {
  const qc = useQueryClient();
  const [name, setName] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const refresh = () => qc.invalidateQueries({ queryKey: keys.categories(businessId) });

  async function add(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await api(`/v1/businesses/${businessId}/categories`, { method: "POST", body: { name } });
      setName("");
      await refresh();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Couldn't add this category.");
    } finally {
      setBusy(false);
    }
  }

  async function remove(id: string) {
    try {
      await api(`/v1/businesses/${businessId}/categories/${id}`, { method: "DELETE" });
      await refresh();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Couldn't remove this category.");
    }
  }

  return (
    <Dialog open={open} onOpenChange={onOpenChange} title="Categories" description="Group products so they're easier to find.">
      <div className="flex flex-col gap-4">
        {error && <Notice tone="error">{error}</Notice>}
        {categories.length > 0 && (
          <ul className="flex flex-col divide-y divide-line rounded-[var(--radius-field)] border border-line">
            {categories.map((c) => (
              <li key={c.id} className="flex items-center justify-between px-3 py-2 text-sm">
                {c.name}
                <button type="button" onClick={() => remove(c.id)} className="text-muted hover:text-danger">Remove</button>
              </li>
            ))}
          </ul>
        )}
        <form onSubmit={add} className="flex gap-2">
          <Input aria-label="New category name" required maxLength={120} value={name} onChange={(e) => setName(e.target.value)} />
          <Button type="submit" busy={busy}>Add</Button>
        </form>
      </div>
    </Dialog>
  );
}
