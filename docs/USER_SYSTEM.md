# rAInism web system (P7): design

Written from scratch on 7 Dec 2026: the old server and its design document were deleted (student, 7 Dec 2026).
Follows BLUEPRINT P7: 19-gene engine, real JPS 2024 rainfall as the default (synthetic only as an explicit test
option), defaults from `configs/case_study.yaml`, the designer page served in "server mode", scrypt password hashes,
CSRF, login throttling, per-user filtering, audit log, fresh database, tests for every API route.
All results: assumed site layout, illustrative prices, real JPS 2024 rainfall (one year).

## 1. Purpose and users
A multi-user web version of the designer. Each user keeps their own sites and GA runs; a run's best design can be
explained for three readers by the O3 layer. One role ("user"); every record belongs to one user.

## 2. Architecture
```
browser --HTTPS/HTTP--> Flask app (rwh_server)
                          |- auth + security (sessions, CSRF, throttle, audit)
                          |- pages (Jinja templates) + designer page in server mode (rwh_ui template + engine.js)
                          |- JSON API (/api/...)
                          |- job runner: background threads run the Python GA (rwh_proto) per run
                          |- O3: rwh_proto.genai (fact sheet -> LLM -> validator -> fallback); keys from .env only
                          '- SQLite database instance/rwh.db (fresh), secret key instance/secret_key (never printed)
```
The GA always runs on the server in Python (the engine of record). The page draws results with `engine.js`, which is
checked against Python by `parity_check.py`. No API key ever reaches the browser.

## 3. Data model (SQLite)
| Table | Columns (main) |
|---|---|
| users | id, username (unique, 3-32 chars), pw_hash (scrypt), created |
| sites | id, user_id, name, roofs JSON (ids, areas m2, N x M distances m), params JSON (demand terms, runoff, first flush, budget, prices, volume table), created, updated |
| runs | id, user_id, site_id, site_snapshot JSON, settings JSON (target, GA, seeds, rainfall), status (queued/running/done/failed/cancelled), progress, results JSON, created, finished |
| explanations | id, run_id, user_id, model, model_id, persona, text, source, fallback, api_failed, matched JSON, record JSON, created |
| explain_jobs | id, run_id, user_id, models JSON, personas JSON, status (queued/running/done/failed), progress, message, created, finished |
| login_attempts | username, ip, at, ok |
| audit | id, user_id (nullable), action, detail, ip, at |

A run stores a snapshot of the site, so later site edits never change a finished run.

## 4. Security rules
1. Passwords: at least 10 characters; stored only as `werkzeug.security` scrypt hashes; never logged.
2. Sessions: signed cookie, HttpOnly, SameSite=Lax; secret key generated once into `instance/secret_key`.
3. CSRF: every state-changing request (POST, PUT, DELETE) needs the session token, as a form field `csrf_token`
   (pages) or header `X-CSRF-Token` (API); otherwise 400.
4. Login throttling: 5 failed logins for a username or from an IP within 15 minutes -> 429 until the window passes;
   logged in the audit table.
5. Per-user filtering: every query on sites, runs and explanations includes `user_id`; another user's record -> 404
   (not 403, so ids do not leak).
6. Audit log: register, login ok/failed/throttled, logout, site create/update/delete, run create/cancel/finish,
   explain. Users see their own entries on /audit.
7. Input limits keep runs bounded: 1-30 roofs, 1-6 tank sites, population 4-200, generations 1-1000, 1-10 seeds,
   one active run per user, at most 2 runs at a time on the server.
8. Headers: X-Frame-Options DENY, X-Content-Type-Options nosniff, Referrer-Policy same-origin, a Content-Security-Policy
   that allows only this origin (inline scripts and styles allowed for the designer page).

## 5. Defaults (from `configs/case_study.yaml` and the named P4 run)
- New users get the case-study site (assumed 8 roofs x 3 tank sites, MSMA demand 14.3 m3/day, illustrative prices).
- New runs: target = the knee of the P4 run (results/case_study/SOURCE_RUN.txt), GA = its tuned settings, 10 seeds,
  rainfall = JPS 2024 (real). Synthetic rainfall must be chosen explicitly and is labelled "test only".

## 6. Pages
| Path | What |
|---|---|
| /register, /login, /logout | accounts |
| / | dashboard: my sites and my runs |
| /sites/new, /sites/<id> | site form (roof table, demand, prices, budget) |
| /runs/new?site=<id> | run form (target with presets: case-study knee, 50% or 75% of the site's demand; GA settings, seeds, rainfall source) |
| /runs/<id> | result page: progress, cost/supply/reliability/overflow, spread over seeds, layout, explanations (with live progress while they are written) |
| /runs/<id>/export.csv, /runs/<id>/export.json | downloads: per-seed results with settings and honesty label (CSV); everything incl. explanations (JSON) |
| /designer?site=<id> | the designer page in server mode: "Run" sends the inputs to the API and opens the result page |
| /audit | my audit log |

## 7. JSON API (all need a login; POST/PUT/DELETE need X-CSRF-Token)
| Method + path | Does |
|---|---|
| GET /api/me | user name and CSRF token |
| GET, POST /api/sites | list, create |
| GET, PUT, DELETE /api/sites/<id> | read, update, delete (a site with runs cannot be deleted) |
| GET, POST /api/runs | list, start (returns 202 + id) |
| GET /api/runs/<id> | status, progress, results, latest explanation job |
| GET /api/runs/<id>/visual | day-by-day water balance of the best design (recomputed by the engine) for the site picture |
| POST /api/runs/<id>/cancel | cancel a queued or running run |
| POST /api/runs/<id>/explain | start a background explanation job (body: models, personas); 202 + job; one active job per run |
| GET /api/runs/<id>/explanations | saved explanations |

## 8. GenAI on the server (D-O3-4: on demand)
Explanations are generated only when the user presses "Explain" on a finished run, in a background job (one text per model and persona, each saved as soon as it is ready, with progress on the page), with the strategy chosen in G2
and the models in `configs/genai.yaml` (M1 default). The fact sheet is built from the run's stored design and
snapshot; every text passes the validator or falls back to the template, and failed calls are logged, never dropped.
Results are illustrative and descriptive; the validator checks numbers by value, not their meaning.

## 9. Running it
```
C:\Users\Naim\anaconda3\envs\rainism\python.exe -m rwh_server      (http://127.0.0.1:5000)
```
For a single machine only; a production deployment would need HTTPS, a WSGI server and a real job queue.

## 10. Changes
- 2026-12-11: explanations run as background jobs with progress; run export (CSV, JSON); target presets on the run form.
- 2026-12-11: run page shows the best design as an interactive schematic (roofs, pipes, tanks) that replays the daily water balance (`static/siteviz.js`, data from `engine_bridge.design_visual`); not to scale because the site has only a distance table.
