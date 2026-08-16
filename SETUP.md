# Hunt environment setup

Hunt’s backend is **FastAPI**. Production data lives on **Supabase** (Postgres + Storage). Redis can stay local or use any hosted Redis later.

Copy `.env.example` to `.env`, then fill keys from the sections below. Never commit `.env`.

After keys are in, restart the API (`uvicorn`) and open [http://localhost:3000](http://localhost:3000).

Check what is wired: [http://localhost:8000/api/health](http://localhost:8000/api/health) — `backends` shows true/false, no secrets.

---

## 1. App secret (required)

Used to sign login cookies.

```bash
python3 -c "import secrets; print(secrets.token_urlsafe(48))"
```

Put the output in `APP_SECRET`. For production set `APP_ENV=prod` and `COOKIE_SECURE=true`.

---

## 2. Supabase — database + user data + resumes (required for production)

This is where Hunt stores **users, sessions, resumes metadata, parsed profiles, jobs, matches, applications, notifications, billing rows**. Resume **files** go in Supabase Storage.

1. Create a project at [https://supabase.com/dashboard](https://supabase.com/dashboard) (free tier is fine).
2. **Project Settings → API**
   - `SUPABASE_URL` = Project URL (`https://xxxx.supabase.co`)
   - `SUPABASE_ANON_KEY` = `anon` `public` key (browser-safe; Hunt API does not need it for writes)
   - `SUPABASE_SERVICE_ROLE_KEY` = `service_role` key — **server only, never put this in Next.js**
3. **Project Settings → Database**
   - Copy the **URI** under Connection string.
   - Prefer **Direct connection** (`db.<ref>.supabase.co:5432`) for Hunt.
   - Replace `[YOUR-PASSWORD]` with the database password you set at project create.
   - Paste into `DATABASE_URL`. Either of these works:
     - `postgresql://postgres:...@db.xxxx.supabase.co:5432/postgres`
     - `postgresql+psycopg://postgres:...@db.xxxx.supabase.co:5432/postgres`
   - Hunt adds `sslmode=require` automatically for `supabase.co` hosts.
4. **SQL Editor** — paste and run [`supabase/setup.sql`](supabase/setup.sql). That enables `vector` and creates a private `resumes` bucket.
5. Restart the API. On boot it creates tables (`users`, `sessions`, `candidate_profiles`, …) and seed plans/companies.

Local Docker Postgres is only a fallback if `DATABASE_URL` still points at `localhost:5433`.

---

## 3. OpenAI — LangChain resume + matching (required for intelligent Hunt)

1. [https://platform.openai.com/api-keys](https://platform.openai.com/api-keys)
2. Create a key. Needs billing enabled on the OpenAI account.
3. `OPENAI_API_KEY=sk-...`

Without this key, Hunt still extracts titles/skills heuristically. With it, LangChain builds the structured profile and scores jobs.

Optional traces: [https://smith.langchain.com](https://smith.langchain.com) → API key → `LANGSMITH_API_KEY`.

---

## 4. Razorpay — subscriptions + credit packs (India payments)

1. [https://dashboard.razorpay.com](https://dashboard.razorpay.com) → Sign up (KYC for live mode).
2. **Account & Settings → API Keys**
   - Test mode first: `RAZORPAY_KEY_ID` (`rzp_test_...`) and `RAZORPAY_KEY_SECRET`.
3. **Account & Settings → Webhooks**
   - URL: `https://YOUR_API_HOST/api/billing/webhook`
   - Secret → `RAZORPAY_WEBHOOK_SECRET`
   - Events: `payment.captured`, `subscription.activated`, `subscription.charged`, `subscription.cancelled`
4. **Products → Subscriptions** — create a monthly Plan, copy Plan ID into the `plans.razorpay_plan_id` row (or set it in the Supabase `plans` table for `pro`).

Local `APP_ENV=dev` without these keys still **grants** Pro/credits so you can test the paywall.

---

## 5. Google OAuth — Sign in with Google (optional)

1. [https://console.cloud.google.com/apis/credentials](https://console.cloud.google.com/apis/credentials)
2. Create a project → **OAuth consent screen** (External, add your email as test user).
3. **Create credentials → OAuth client ID → Web application**
   - Authorized JavaScript origin: `http://localhost:3000`
   - Authorized redirect URI: `http://localhost:8000/api/auth/google/callback` (and your prod API URL later)
4. `GOOGLE_CLIENT_ID` and `GOOGLE_CLIENT_SECRET`

Email/password works without this.

---

## 6. Resend — verify email + password reset (required before live Razorpay checkout)

1. [https://resend.com/api-keys](https://resend.com/api-keys)
2. `RESEND_API_KEY=re_...`
3. Verify a domain under **Domains**, then `RESEND_FROM=Hunt <noreply@yourdomain.com>`

Without Resend, verify/reset links are printed in the API terminal.

---

## 7. Search APIs — Naukri / LinkedIn / Glassdoor indexed hits

Pick **one**:

**Bing (simpler)**  
1. [https://www.microsoft.com/en-us/bing/apis/bing-web-search-api](https://www.microsoft.com/en-us/bing/apis/bing-web-search-api)  
2. Azure Portal → create a **Bing Search v7** resource → Keys  
3. `BING_SEARCH_KEY=...`

**Google Programmable Search**  
1. [https://programmablesearchengine.google.com/controlpanel/create](https://programmablesearchengine.google.com/controlpanel/create) — search the whole web  
2. Copy Search engine ID → `GOOGLE_CSE_ID`  
3. [https://developers.google.com/custom-search/v1/introduction](https://developers.google.com/custom-search/v1/introduction) → Get a Key → `GOOGLE_CSE_KEY`

Without either, Hunt still stores **Open on Naukri/LinkedIn** deep links. It cannot list real indexed titles.

---

## 8. Redis (already running locally)

`REDIS_URL=redis://localhost:6379/0` if you use `docker compose up -d redis`.

Production: Upstash or Redis Cloud — paste their URL.

---

## `.env` checklist

```
APP_ENV=dev
APP_SECRET=                # section 1
PUBLIC_WEB_URL=http://localhost:3000

DATABASE_URL=              # section 2 (Supabase URI)
SUPABASE_URL=
SUPABASE_ANON_KEY=
SUPABASE_SERVICE_ROLE_KEY=

OPENAI_API_KEY=            # section 3
RAZORPAY_KEY_ID=           # section 4
RAZORPAY_KEY_SECRET=
RAZORPAY_WEBHOOK_SECRET=
GOOGLE_CLIENT_ID=          # section 5
GOOGLE_CLIENT_SECRET=
RESEND_API_KEY=            # section 6
RESEND_FROM=
BING_SEARCH_KEY=           # section 7 (or GOOGLE_CSE_*)
REDIS_URL=redis://localhost:6379/0
```

What is stored on Supabase once `DATABASE_URL` + storage keys are set:

| Table / bucket | What |
| --- | --- |
| `users` | email, password hash, country, prefs, plan, credits |
| `sessions` | hashed refresh tokens |
| `resumes` + Storage `resumes/` | file + extracted text |
| `candidate_profiles` | LangChain profile JSON + embedding |
| `job_listings`, `job_snapshots`, `companies` | shared job graph |
| `matches`, `applications`, `notifications` | per-user |
| `plans`, `subscriptions`, `usage_events`, `credit_ledger` | billing |

Restart after editing `.env`:

```bash
# API (from repo root)
.venv/bin/uvicorn api.main:app --reload --port 8000
```
