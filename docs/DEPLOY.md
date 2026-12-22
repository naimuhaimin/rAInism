# Putting rAInism online (Vercel + Supabase)

The web system runs on **Vercel** (the Flask app as one Python function) with its data in **Supabase** (Postgres).
Your laptop setup does not change: `python -m rwh_server` still uses `instance/rwh.db`, background runs and Chrome PDFs.

| | On your laptop | Online (Vercel) |
|---|---|---|
| Database | SQLite file `instance/rwh.db` | Supabase Postgres (`DATABASE_URL`) |
| Secret key | `instance/secret_key` (made automatically) | `SECRET_KEY` environment variable |
| GA runs, explanations | background, page shows progress | inside the request (a run takes about 15 s; the page waits) |
| PDF report, MSMA sheet | downloaded PDF (Chrome/Edge) | opens the page and your browser's **Save as PDF** |
| LLM keys | `.env` | `GEMINI_API_KEY`, `GROQ_API_KEY` in Vercel |

Accounts on the online site are separate from the ones on your laptop (different database).

---

## 1. Supabase: create the database

1. Sign up at <https://supabase.com> and click **New project**.
   - Name: `rainism`. The project uses region **eu-west-1 (Ireland)**, so the Vercel function runs in Dublin
     (`dub1` in `vercel.json`) next to the database: each page makes several queries, and a short trip per query
     matters more than the one long trip from Malaysia to the server.
   - Database password: let Supabase generate a strong one and keep it in your password manager.
2. When the project is ready, click **Connect** (top of the project page) and choose **Transaction pooler**
   (port **6543**; serverless functions need the pooler). Copy the URI. It looks like
   `postgresql://postgres.<project-ref>:[YOUR-PASSWORD]@aws-1-eu-west-1.pooler.supabase.com:6543/postgres`
   (for this project the host is `aws-1-eu-west-1.pooler.supabase.com`; `aws-0-…` answers "tenant not found")
   and replace `[YOUR-PASSWORD]` with your database password.
   If the password contains characters such as `@ : / ? #`, URL-encode them (or generate a new password without them).
3. Optional check from your laptop: add the line `DATABASE_URL=<that URI>` to your `.env`, then run

   ```powershell
   C:\Users\Naim\anaconda3\envs\rainism\python.exe -m rwh_server.check_db
   ```

   It creates the tables, turns on Row Level Security for each one (so Supabase's public REST API cannot read
   them; the app itself is not affected), does a test write that it rolls back, and prints table names only.
   Your local server ignores `DATABASE_URL`; it only matters for this check and for Vercel.

## 2. GitHub: put the code online

The repository is <https://github.com/naimuhaimin/rAInism> (**public**, default branch `master`).
Because it is public, it never receives the local history: older commits contain the thesis drafts (`report/`)
and the raw JPS workbook, which stay on this computer only (both are git-ignored now). Instead,
`tools/publish_github.py` sends main's **current files** as one new commit:

```powershell
C:\Users\Naim\anaconda3\envs\rainism\python.exe tools\publish_github.py
```

Run it from the project folder after committing to `main`. It refuses to publish `report/`, raw data, `.env`,
`instance/` or database files. (The first publish used `--replace`, which replaced the old repository's content;
a backup of the old repository is `..\rAInism-old-github-backup-2026-12-22.bundle`.)

## 3. Vercel: deploy

1. Sign up at <https://vercel.com> with your GitHub account (the free **Hobby** plan is for personal,
   non-commercial projects; a Final Year Project fits).
2. **Add New → Project**, import the `rAInism` repository (production branch: `master`). Framework preset: **Other**. Leave build settings empty.
3. Open **Environment Variables** and add, for Production (and Preview if you use it):

   | Name | Value |
   |---|---|
   | `DATABASE_URL` | the Supabase transaction-pooler URI from step 1 |
   | `SECRET_KEY` | a long random string: run `C:\Users\Naim\anaconda3\envs\rainism\python.exe -c "import secrets; print(secrets.token_hex(32))"` and paste the output |
   | `GEMINI_API_KEY` | your Google AI Studio key (same as in `.env`) |
   | `GROQ_API_KEY` | your Groq key (same as in `.env`) |

   Never paste these into the code, a commit or a chat.
4. Click **Deploy**. When it finishes you get an address like `https://rainism-<something>.vercel.app`,
   which works on any device.
5. On the site: **Create account**, start a run, open it, ask the design assistant, try **Download report**.

Every publish (`tools/publish_github.py`) redeploys automatically.

## 4. What to know

- **Who can sign up:** anyone with the link can create an account (your choice). Every user can use your free
  Gemini/Groq quota; the assistant is limited to 60 questions per user per day (`configs/genai.yaml`).
  To close sign-ups later, ask for an invite-code setting.
- **Time limit:** a Vercel function may run for at most 300 s. A normal run takes about 15 s. An explanation for
  all three models and several readers can take one to a few minutes and may hit the limit when a model is
  rate-limited; ask for fewer models or readers at a time.
- **First visit after a quiet spell** takes a few seconds longer (the function starts cold).
- **Supabase free projects pause after about a week without use.** Open the Supabase dashboard and click
  **Restore** before a demo. The free database holds 500 MB, far more than this app needs.
- **Logs:** Vercel → your project → **Logs** shows errors from the server. Supabase → **Table Editor** shows the data
  (the app's tables are under `public`).
- **Honesty labels** (assumed layout, illustrative prices, JPS 2024 rainfall) are on every page, as on the laptop.

## Files that make this work

- `api/index.py`: Vercel entry point (builds the Flask app).
- `api/requirements.txt`: packages the online server needs (the full development list stays in `requirements.txt`).
- `vercel.json`: sends every address to the app, region `dub1` (next to the database), 300 s limit, files to include.
- `.vercelignore`: keeps `.env`, `instance/`, raw data, docs and tests out of the upload.
- `.python-version`: Python 3.12.
- `rwh_server/db.py`: same SQL on SQLite (laptop) or Postgres (online).
- `rwh_server/check_db.py`: the database check in step 1.
