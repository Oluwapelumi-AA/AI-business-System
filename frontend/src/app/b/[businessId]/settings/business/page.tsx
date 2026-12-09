"use client";

import { useQueryClient } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";

import { Button, Field, Input, Notice, PageHeader, Select } from "@/components/ui";
import { api, ApiError, fieldErrors, type Business } from "@/lib/api";
import { INDUSTRIES, LANGUAGES } from "@/lib/labels";
import { keys, useCountries } from "@/lib/queries";
import { useBusiness } from "@/lib/use-business";

export default function BusinessSettingsPage() {
  const { businessId, business, can } = useBusiness();
  if (!business) return null;
  return <BusinessForm key={business.id} businessId={businessId} business={business} editable={can("business.update")} />;
}

function BusinessForm({ businessId, business, editable }: { businessId: string; business: Business; editable: boolean }) {
  const qc = useQueryClient();
  const countries = useCountries();
  const [form, setForm] = useState({
    name: business.name,
    legal_name: business.legal_name ?? "",
    timezone: business.timezone,
    default_language: business.default_language.split("-")[0],
    industry: business.industry ?? "",
  });
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [status, setStatus] = useState<{ tone: "success" | "error"; text: string } | null>(null);
  const [busy, setBusy] = useState(false);
  const country = countries.data?.find((c) => c.code === business.country_code);

  async function save(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setStatus(null);
    setErrors({});
    try {
      await api<Business>(`/v1/businesses/${businessId}`, {
        method: "PATCH",
        body: { ...form, legal_name: form.legal_name || null, industry: form.industry || null },
      });
      await Promise.all([
        qc.invalidateQueries({ queryKey: keys.access(businessId) }),
        qc.invalidateQueries({ queryKey: keys.businesses }),
      ]);
      setStatus({ tone: "success", text: "Changes saved." });
    } catch (err) {
      setErrors(fieldErrors(err));
      setStatus({ tone: "error", text: err instanceof ApiError ? err.message : "Couldn't save changes." });
    } finally {
      setBusy(false);
    }
  }

  return (
    <>
      <PageHeader title="Business details" description="How your business appears to customers and on invoices." />
      <form onSubmit={save} className="flex max-w-xl flex-col gap-6">
        {!editable && <Notice>Only people who can edit business details can change these.</Notice>}
        {status && <Notice tone={status.tone}>{status.text}</Notice>}
        <Field label="Business name" error={errors.name}>
          {(id, d) => <Input id={id} aria-describedby={d} disabled={!editable} required maxLength={160} value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} />}
        </Field>
        <Field label="Registered name" hint="Optional. Shown on invoices if different from the business name." error={errors.legal_name}>
          {(id, d) => <Input id={id} aria-describedby={d} disabled={!editable} maxLength={200} value={form.legal_name} onChange={(e) => setForm({ ...form, legal_name: e.target.value })} />}
        </Field>
        <Field label="What you sell">
          {(id) => (
            <Select id={id} disabled={!editable} value={form.industry} onChange={(e) => setForm({ ...form, industry: e.target.value })}>
              <option value="">Not set</option>
              {INDUSTRIES.map((i) => <option key={i.value} value={i.value}>{i.label}</option>)}
            </Select>
          )}
        </Field>
        <div className="grid gap-6 sm:grid-cols-2">
          <Field label="Time zone" error={errors.timezone}>
            {(id, d) => (
              <Select id={id} aria-describedby={d} disabled={!editable} value={form.timezone} onChange={(e) => setForm({ ...form, timezone: e.target.value })}>
                {(country?.timezones ?? [business.timezone]).map((z) => <option key={z} value={z}>{z.replaceAll("_", " ")}</option>)}
              </Select>
            )}
          </Field>
          <Field label="Customer language">
            {(id) => (
              <Select id={id} disabled={!editable} value={form.default_language} onChange={(e) => setForm({ ...form, default_language: e.target.value })}>
                {LANGUAGES.map((l) => <option key={l.value} value={l.value}>{l.label}</option>)}
              </Select>
            )}
          </Field>
        </div>
        <div className="grid gap-6 rounded-[var(--radius-field)] border border-line bg-surface p-4 sm:grid-cols-2">
          <div>
            <p className="text-[13px] text-muted">Country</p>
            <p className="font-medium">{country?.name ?? business.country_code}</p>
          </div>
          <div>
            <p className="text-[13px] text-muted">Currency</p>
            <p className="font-medium">{business.currency}</p>
          </div>
          <p className="text-[13px] text-muted sm:col-span-2">These are fixed because invoices and prices depend on them.</p>
        </div>
        {editable && <div><Button type="submit" busy={busy}>Save changes</Button></div>}
      </form>
    </>
  );
}
