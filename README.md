# Deadline Snowglobe — Fly.io Hack-mas 2026

A personal agent that lives on a Fly.io **Sprite** and answers one question
in ten seconds: **"What is my next tap, and what proof is still missing?"**

Its owner works shifts and runs everything from a phone. Deadlines don't
fail because the work is hard — they fail because nobody surfaces the single
next action, with proof, before the clock runs out. Deadline Snowglobe
watches the owner's deadlines on the Sprite's persistent disk, checks real
GitHub activity through a **Sprites connector**, scores urgency, audits
three-proof completeness (public repo + live demo + real test/video), and
puts the one next action at the top. It even tracks its own Hack-mas
submission deadline as its first task.

## Why a Sprite + connector (judging alignment)

| Hack-mas requirement | How this agent meets it |
|---|---|
| Personal agent | Built for one shift-working, phone-only owner; brief is one next action, not a dashboard dump |
| Runs on a Sprite | Stdlib-only Python service on port 8080; SQLite on the Sprite disk survives sleep/restart — the agent remembers while the owner works |
| ≥1 Sprites connector | **GitHub connector**: the agent calls the gateway base URL (`GITHUB_CONNECTOR_BASE_URL`); the gateway attaches the stored credential. The code never sends an `Authorization` header and never holds a token — the key stays outside the snow globe |
| Built during Hack-mas | Written 30 Dec 2026, inside the 26 Dec–1 Jan window; AI tools used, as the rules explicitly allow |
| Demo-able in 10s | Open the public Sprite URL: headline next-action, urgency bands, proof gaps, live GitHub activity. Toggle **Ugly Sweater Mode** for the gloriously tacky theme |

## Architecture

```mermaid
flowchart LR
  Owner[Owner phone] -->|public Sprite URL| Agent[Deadline Snowglobe<br/>Python stdlib, port 8080]
  Agent --> DB[(SQLite on Sprite disk<br/>deadlines + proof links)]
  Agent -->|no token, gateway URL only| GW[Sprites connector gateway]
  GW -->|credential attached outside Sprite| GH[GitHub API]
  Agent --> Brief[Brief: urgency score,<br/>proof gaps, one next action]
```

- `app.py` — whole agent: HTTP UI + JSON API, urgency/proof engine,
  connector client with 8s timeout, 5-minute cache, graceful fallback
  (a failed GitHub lookup never breaks the deadline brief).
- `tests/test_app.py` — 9 unit tests (urgency, proof gaps, input
  validation incl. rejecting `javascript:` proof URLs, WIB→UTC deadlines,
  GitHub summarising, brief headline).
- `test-output.log` — real run: 9/9 tests pass + live smoke against the
  real GitHub account (26 repos returned) in clearly-labelled
  `dev-public` mode.
- `.env.example` — configuration. **No secrets**: the GitHub credential
  lives in the connector, never on the Sprite.

Security notes: public-URL input is validated (title length, ISO deadline,
http/https proof URLs only), UI renders user text via `textContent`
escaping, `X-Content-Type-Options: nosniff`, request bodies capped at 8 KB.

## Run locally (dev-public mode)

```bash
python3 app.py            # http://127.0.0.1:8080
python3 -m unittest discover -s tests -v
```

Without `GITHUB_CONNECTOR_BASE_URL`, GitHub lookups use the public
unauthenticated API and every response labels itself `dev-public` — no
pretending a connector is attached when it isn't.

## Run on a Sprite (the real thing)

1. Sign up at fly.io and create a Sprite (Free plan: $1 welcome credit
   with no card; the $5/month Free usage starts once a card is added —
   set a spend limit first).
2. In the Fly dashboard → your org → **Connectors** → add the **GitHub**
   connector (OAuth), then on its detail page grant this Sprite access
   (deny-by-default policy) with read-only paths, e.g. `GET /users/*/repos`.
3. Copy this repo onto the Sprite, then set the gateway base from
   `sprite-env connectors find github` (`connector.gateway_base_url`):
   ```bash
   export GITHUB_CONNECTOR_BASE_URL=http://sprite.internal/v1/gateway/github/<connection_id>   # Sprites 2
   # Sprites 1: https://api.sprites.dev/v1/gateway/github/<connection_id>
   export GITHUB_USER=Jeffboyz PORT=8080
   ```
4. Register it as the Sprite's HTTP service and make the URL public:
   ```bash
   sprite-env services create http --cmd python3 --args app.py --http-port 8080
   sprite url update --auth public -s <sprite-name>
   ```
   (Exact service/URL commands per Fly's Sprites docs; verify with
   `sprite-env connectors list` and the service status before submitting.)
5. Open the public URL: the brief must say `connector mode:
   sprites-connector`. Screenshot/record that for the demo post.

## API

- `GET /` — snow-globe UI (with Ugly Sweater Mode)
- `GET /api/brief?github=<user>` — JSON brief: headline next action,
  counts, scored tasks with proof gaps, GitHub activity summary
- `POST /api/tasks` — `{title, deadline, proof_repo, proof_demo, proof_test}`
- `GET /health`

## Honest status

Code, tests and live-data smoke are done and in this repo. The Sprite
deployment, GitHub-connector OAuth, public repo push, social post and form
submission are the owner's account actions — see `SUBMIT.md` for the exact
one-tap checklist. Nothing here claims a deployment that hasn't happened.
