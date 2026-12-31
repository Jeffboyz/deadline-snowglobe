# Hack-mas submit checklist — Jef's taps (Boyz stops here: account/payment/CAPTCHA)

Deadline: **Saturday 2 Jan 2027, 14:59 WIB** (1 Jan 23:59 PST).
Prizes: Grand $2,500 / Second $1,500 / Ugliest Sweater $1,000 / Box partner
$1,500 (+ AirPods Pro 3, M5Stack StopWatch, Deepgram program, top-100 stickers).
Winners announced by email 4–7 Jan 2027. Payout method is NOT published on
the official page — confirm with Fly by email if you win; money must land in
Jef's own account/wallet only.

## Verified rules (fly.io/hackmas, checked 30 Dec 2026 22:53 WIB)
- Indonesia is eligible (excluded list is sanctioned jurisdictions only).
- AI tools explicitly allowed. Multiple projects allowed.
- Must: Fly.io account + agent runs on a Sprite + ≥1 Sprites connector.
- Must share a post on X/Bluesky/LinkedIn/Reddit tagging @flydotio.
- Submit via Google Form: code link (public GitHub), demo link (public
  Sprite URL), description, connector used, social post link.
- Free plan: $1 welcome credit no card; $5/mo Free usage needs a card.
  Set a spend limit before adding any card. Do NOT pay without deciding.

## Steps, in order
1. **Fly.io account** — https://fly.io/hackmas/ → Sign up (Jef's own email).
   Add a card ONLY if the $1 credit won't run a Sprite long enough, and
   only after setting a spend limit.
2. **Create a Sprite**, copy this folder onto it (git clone after step 4,
   or upload). Set env from `.env.example`.
3. **GitHub connector** — Fly dashboard → org → Connectors → Add GitHub
   (OAuth with Jef's GitHub) → grant this Sprite read-only access.
   Then `sprite-env connectors find github` → copy `gateway_base_url`
   into `GITHUB_CONNECTOR_BASE_URL`. Start the service (README step 4),
   make URL public, confirm the page says `sprites-connector`.
4. **Public GitHub repo** — create `deadline-snowglobe` under Jeffboyz,
   push this folder (`.gitignore` already excludes `.env`/`*.db`).
5. **Post on X** (@mustlovelani), tag @flydotio, attach screenshot/video
   of the live Sprite URL. Draft:
   > I built Deadline Snowglobe for @flydotio Hack-mas: a personal agent
   > living on a Sprite that watches my deadlines, checks my GitHub
   > through a Sprites connector (the key never enters the Sprite), and
   > tells me my one next tap + missing proof. Ugly Sweater Mode included.
   > Demo: <sprite-url> Code: <repo-url>
6. **Submit the form** — https://docs.google.com/forms/d/e/1FAIpQLSfyfa0GMCBakU0rt54H54aFKYaVroS7R0yL96fNtbItREuRxg/viewform
   - Your name: Jefri Maulana Saleh
   - Email address: <Jef's email>
   - Fly.io account email (if different): <as registered>
   - Agent name: Deadline Snowglobe
   - What does it do: "A personal agent on a Sprite for a shift-working,
     phone-only owner: it stores deadlines on the Sprite disk, checks real
     GitHub activity through the GitHub Sprites connector (key stays off
     the Sprite), scores urgency, audits repo/demo/test proof, and
     surfaces the one next action. Includes an Ugly Sweater Mode."
   - Connector(s): GitHub
   - Code link: <public repo URL from step 4>
   - Demo link: <public Sprite URL from step 3>
   - Social post link: <X post URL from step 5>
   - Anything else: "Built during Hack-mas with AI tools as allowed.
     Stdlib-only Python, 9 unit tests, graceful connector fallback.
     Owner is in Indonesia; phone-only, agent does the remembering."
7. Screenshot the form confirmation and send it to Boyz for the record.

## Do not
- Do not submit before the demo URL is public and shows
  `connector mode: sprites-connector` (dev-public mode = no connector =
  does not meet the rules).
- Do not put any token/API key on the Sprite or in the repo.
- Do not accept payout to any wallet/account that isn't Jef's own.
