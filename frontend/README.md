# Frontend (Next.js)

The web app for business owners and staff: sign-up and log in, two-step sign-in, business onboarding, the workspace home, and settings for business details, team, roles and activity.

- Next.js 16 (App Router, Cache Components), React 19, TypeScript, Tailwind CSS 4
- TanStack Query for server data; Radix UI for dialogs and menus
- The browser only talks to this app. `/api/*` is proxied to the FastAPI backend, so the session cookie stays first-party.

## Run

```bash
npm install
API_ORIGIN=http://127.0.0.1:8000 npm run dev      # API must be running
```

`API_ORIGIN` is read by `next.config.ts`. For `next build`, it is compiled into the build, so set it when building.

## Check

```bash
npx tsc --noEmit
npx eslint src
npm run build
```

## Browser tests

Needs the API on :8000 (development settings), this app on :3000 and `psql` access to the API's database, because development emails are read from the outbox.

```bash
npx playwright install chromium        # or set CHROME_PATH to an installed Chrome
E2E_PSQL_ARGS="-h localhost -U postgres -d business_os" npx playwright test
```

Set `E2E_SCREENSHOTS=<dir>` to save screenshots of each screen.

## Layout

```
src/app/(auth)/        sign up, log in, two-step check, verify email, reset password, accept invitation
src/app/app/           entry: routes to email check, onboarding or the last business
src/app/onboarding/    create-business wizard
src/app/b/[businessId] workspace: home and settings (business, team, roles, activity)
src/app/account/       security: two-step sign-in, password, other devices
src/components/        UI kit, workspace shell, sign-in shell, password re-check dialog
src/lib/               API client and types, queries, labels
src/proxy.ts           redirects signed-out visitors to log in (optimistic; the API decides)
e2e/                   Playwright tests
```
