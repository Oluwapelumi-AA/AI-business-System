"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useMemo, useRef, useState, type FormEvent } from "react";
import { useQueryClient } from "@tanstack/react-query";

import { Button, Field, Input, Notice, Select, Skeleton, cx } from "@/components/ui";
import { api, ApiError, fieldErrors, newIdempotencyKey, type Business, type Country } from "@/lib/api";
import { APP_NAME, INDUSTRIES, LANGUAGES, POPULAR_COUNTRIES, industryLabel, languageLabel } from "@/lib/labels";
import { keys, rememberBusiness, useCountries, useMe } from "@/lib/queries";

const STEPS = ["Your business", "Where you sell", "Check and create"] as const;

type Draft = {
  name: string;
  industry: string;
  country_code: string;
  currency: string;
  timezone: string;
  default_language: string;
};

const EMPTY_DRAFT: Draft = { name: "", industry: "", country_code: "", currency: "", timezone: "", default_language: "en" };

function guessCountry(countries: Country[]): Country | undefined {
  const tz = Intl.DateTimeFormat().resolvedOptions().timeZone;
  return countries.find((c) => c.signup_available && c.timezones.includes(tz));
}

export default function OnboardingPage() {
  const router = useRouter();
  const qc = useQueryClient();
  const me = useMe();
  const countries = useCountries();
  const [step, setStep] = useState(0);
  const [chosen, setChosen] = useState<Draft>(EMPTY_DRAFT);
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const idemKey = useRef<string | null>(null); // one business per wizard, even if "Create" is pressed twice
  const headingRef = useRef<HTMLHeadingElement>(null);

  const byCode = useMemo(() => new Map((countries.data ?? []).map((c) => [c.code, c])), [countries.data]);
  // Until the person picks a country, suggest one from the browser's time zone.
  const guess = useMemo(() => (countries.data ? guessCountry(countries.data) : undefined), [countries.data]);
  const draft: Draft = chosen.country_code || !guess
    ? chosen
    : { ...chosen, country_code: guess.code, currency: guess.currencies[0].code, timezone: guess.timezones[0] };
  const country = byCode.get(draft.country_code);

  function setDraft(nextDraft: Draft) {
    setErrors((errs) => {
      const kept = { ...errs };
      for (const k of Object.keys(nextDraft) as (keyof Draft)[]) if (nextDraft[k] !== chosen[k]) delete kept[k];
      return kept;
    });
    setChosen(nextDraft);
  }

  useEffect(() => headingRef.current?.focus(), [step]);

  function chooseCountry(code: string) {
    const c = byCode.get(code);
    setDraft({
      ...draft,
      country_code: code,
      currency: c?.currencies[0]?.code ?? "",
      timezone: c?.timezones.includes(draft.timezone) ? draft.timezone : (c?.timezones[0] ?? ""),
    });
  }

  function next(e: FormEvent) {
    e.preventDefault();
    const errs: Record<string, string> = {};
    if (step === 0) {
      if (!draft.name.trim()) errs.name = "Enter the name customers know you by.";
      if (!draft.industry) errs.industry = "Choose what you sell.";
    }
    if (step === 1) {
      if (!draft.country_code) errs.country_code = "Choose a country.";
      else if (country && !country.signup_available) errs.country_code = "We can't open accounts in this country yet.";
    }
    setErrors(errs);
    if (!Object.keys(errs).length) setStep((s) => s + 1);
  }

  async function create() {
    idemKey.current ??= newIdempotencyKey();
    setBusy(true);
    setError(null);
    try {
      const biz = await api<Business>("/v1/businesses", { method: "POST", body: { ...draft, name: draft.name.trim() }, idempotencyKey: idemKey.current! });
      rememberBusiness(biz.id);
      await qc.invalidateQueries({ queryKey: keys.businesses });
      // Next.js keeps this page's state after navigating away; start fresh for "Create another business".
      setBusy(false);
      setStep(0);
      setDraft(EMPTY_DRAFT);
      idemKey.current = null;
      router.replace(`/b/${biz.id}?welcome=1`);
    } catch (err) {
      const fe = fieldErrors(err);
      if (Object.keys(fe).length) {
        setErrors(fe);
        setStep(fe.name || fe.industry ? 0 : 1);
      } else if (err instanceof ApiError && err.code === "email_not_verified") {
        router.replace("/app");
      } else {
        setError(err instanceof ApiError ? err.message : "Couldn't create your business.");
      }
      setBusy(false);
    }
  }

  const popular = (countries.data ?? []).filter((c) => POPULAR_COUNTRIES.includes(c.code))
    .sort((a, b) => POPULAR_COUNTRIES.indexOf(a.code) - POPULAR_COUNTRIES.indexOf(b.code));

  return (
    <div className="min-h-dvh">
      <header className="flex items-center justify-between px-6 py-5 sm:px-10">
        <span className="font-[family-name:var(--font-display)] text-lg font-semibold">{APP_NAME}</span>
        {me.data && <span className="text-sm text-muted">{me.data.email}</span>}
      </header>

      <main className="mx-auto max-w-[560px] px-6 pb-20 pt-4 sm:pt-10">
        <ol className="mb-10 grid grid-cols-3 gap-2" aria-label="Setup steps">
          {STEPS.map((label, i) => (
            <li key={label} aria-current={i === step ? "step" : undefined}>
              <div className={cx("h-1.5 rounded-full", i <= step ? "bg-ink" : "bg-line")} />
              <p className={cx("mt-2 text-[13px]", i === step ? "font-medium text-ink" : "text-muted")}>
                {i + 1}. {label}
              </p>
            </li>
          ))}
        </ol>

        {step === 0 && (
          <form onSubmit={next} className="flex flex-col gap-6" noValidate>
            <div>
              <h1 ref={headingRef} tabIndex={-1} className="text-[30px] font-semibold outline-none">Tell us about your business</h1>
              <p className="mt-2 text-muted">This is how your assistant will introduce you to customers.</p>
            </div>
            <Field label="Business name" error={errors.name}>
              {(id, d) => <Input id={id} aria-describedby={d} invalid={!!errors.name} autoFocus maxLength={160}
                placeholder="e.g. Adaeze Fabrics" value={draft.name} onChange={(e) => setDraft({ ...draft, name: e.target.value })} />}
            </Field>
            <fieldset>
              <legend className="text-sm font-medium">What do you sell?</legend>
              <div className="mt-2 grid gap-2 sm:grid-cols-2">
                {INDUSTRIES.map((ind) => (
                  <label key={ind.value}
                    className={cx("flex cursor-pointer items-center gap-3 rounded-[var(--radius-field)] border px-3.5 py-3 text-[15px] transition-colors",
                      draft.industry === ind.value ? "border-ink bg-surface ring-1 ring-ink" : "border-line-strong bg-surface hover:border-ink/50")}>
                    <input type="radio" name="industry" value={ind.value} className="accent-[var(--color-ink)]"
                      checked={draft.industry === ind.value} onChange={() => setDraft({ ...draft, industry: ind.value })} />
                    {ind.label}
                  </label>
                ))}
              </div>
              {errors.industry && <p className="mt-2 text-[13px] text-danger">{errors.industry}</p>}
            </fieldset>
            <div className="flex justify-end"><Button type="submit">Continue</Button></div>
          </form>
        )}

        {step === 1 && (
          <form onSubmit={next} className="flex flex-col gap-6" noValidate>
            <div>
              <h1 ref={headingRef} tabIndex={-1} className="text-[30px] font-semibold outline-none">Where do you sell?</h1>
              <p className="mt-2 text-muted">Prices, invoices and reminders will use this currency and time zone.</p>
            </div>
            {countries.isLoading ? (
              <div className="flex flex-col gap-4"><Skeleton className="h-11" /><Skeleton className="h-11" /><Skeleton className="h-11" /></div>
            ) : countries.isError ? (
              <Notice tone="error">Couldn&apos;t load the list of countries. Refresh the page to try again.</Notice>
            ) : (
              <>
                <Field label="Country" error={errors.country_code}>
                  {(id, d) => (
                    <Select id={id} aria-describedby={d} invalid={!!errors.country_code} value={draft.country_code} onChange={(e) => chooseCountry(e.target.value)}>
                      <option value="" disabled>Choose a country</option>
                      <optgroup label="Most used">
                        {popular.map((c) => <option key={`p-${c.code}`} value={c.code} disabled={!c.signup_available}>{c.name}</option>)}
                      </optgroup>
                      <optgroup label="All countries">
                        {(countries.data ?? []).map((c) => (
                          <option key={c.code} value={c.code} disabled={!c.signup_available}>
                            {c.name}{c.signup_available ? "" : " (not available yet)"}
                          </option>
                        ))}
                      </optgroup>
                    </Select>
                  )}
                </Field>
                <div className="grid gap-6 sm:grid-cols-2">
                  <Field label="Currency" hint={country && country.currencies.length === 1 ? "The currency you price in." : undefined} error={errors.currency}>
                    {(id, d) => (
                      <Select id={id} aria-describedby={d} value={draft.currency} disabled={!country}
                        onChange={(e) => setDraft({ ...draft, currency: e.target.value })}>
                        {country?.currencies.map((c) => <option key={c.code} value={c.code}>{c.code} ({c.name})</option>)}
                      </Select>
                    )}
                  </Field>
                  <Field label="Time zone" error={errors.timezone}>
                    {(id, d) => (
                      <Select id={id} aria-describedby={d} value={draft.timezone} disabled={!country}
                        onChange={(e) => setDraft({ ...draft, timezone: e.target.value })}>
                        {country?.timezones.map((z) => <option key={z} value={z}>{z.replaceAll("_", " ")}</option>)}
                      </Select>
                    )}
                  </Field>
                </div>
                <Field label="Language for customers" hint="The language your assistant starts conversations in.">
                  {(id, d) => (
                    <Select id={id} aria-describedby={d} value={draft.default_language} onChange={(e) => setDraft({ ...draft, default_language: e.target.value })}>
                      {LANGUAGES.map((l) => <option key={l.value} value={l.value}>{l.label}</option>)}
                    </Select>
                  )}
                </Field>
                <p className="text-[13px] text-muted">Country and currency can&apos;t be changed later, because past invoices depend on them.</p>
              </>
            )}
            <div className="flex justify-between">
              <Button type="button" variant="quiet" onClick={() => setStep(0)}>Back</Button>
              <Button type="submit" disabled={!country}>Continue</Button>
            </div>
          </form>
        )}

        {step === 2 && (
          <div className="flex flex-col gap-6">
            <div>
              <h1 ref={headingRef} tabIndex={-1} className="text-[30px] font-semibold outline-none">Check your details</h1>
              <p className="mt-2 text-muted">You can change the name, time zone and language later in settings.</p>
            </div>
            {error && <Notice tone="error">{error}</Notice>}
            <dl className="divide-y divide-line rounded-[var(--radius-panel)] border border-line bg-surface">
              {[
                ["Business name", draft.name, 0],
                ["What you sell", industryLabel(draft.industry), 0],
                ["Country", country?.name ?? draft.country_code, 1],
                ["Currency", draft.currency, 1],
                ["Time zone", draft.timezone.replaceAll("_", " "), 1],
                ["Language", languageLabel(draft.default_language), 1],
              ].map(([label, value, s]) => (
                <div key={label as string} className="flex items-center justify-between gap-4 px-5 py-3.5">
                  <dt className="text-sm text-muted">{label}</dt>
                  <dd className="flex items-center gap-3 text-right font-medium">
                    {value}
                    <button type="button" className="text-sm font-normal text-muted underline underline-offset-4 hover:text-ink"
                      onClick={() => setStep(s as number)} aria-label={`Change ${(label as string).toLowerCase()}`}>Change</button>
                  </dd>
                </div>
              ))}
            </dl>
            <div className="flex justify-between">
              <Button type="button" variant="quiet" onClick={() => setStep(1)}>Back</Button>
              <Button onClick={create} busy={busy}>Create business</Button>
            </div>
          </div>
        )}

        <p className="mt-16 text-center text-sm text-muted">
          Joining someone else&apos;s business instead? Open the invitation link from your email.
        </p>
        <p className="mt-2 text-center text-sm">
          <Link href="/account/security" className="text-muted underline underline-offset-4 hover:text-ink">Account and security</Link>
        </p>
      </main>
    </div>
  );
}
