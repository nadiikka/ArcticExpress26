# Precedent: what your market did, and what happened next

**Keenable × CREEM hackathon, main track.**

A founder deciding their next move (a price change, a launch, a push into a new market) usually decides blind. Precedent reads the market for them and answers with **precedents, not prophecies**: what competitors actually did over the last two years, what followed each move, and what that means for the founder now. Every claim links to its source.

There is no questionnaire. The founder pastes their website and Precedent does the legwork. Claus walks the rooftops above the report as its progress bar, saying what he's reading at each step.

## How it works

1. **Your site.** Keenable Fetch reads the founder's site, and Claude writes the company profile (category, customers, model, pricing).
2. **Your market.** Keenable Search finds the real competitors. The founder removes or adds them; a competitor typed by name is looked up with Keenable Search (never guessed as `name.com`), and a typed address is checked with Keenable Fetch.
3. **News.** For each competitor, five searches over two years: product, pricing, funding, team, deals. Every page gets an evidence id (`E12`).
4. **Prices over time.** Keenable Time Machine reads each pricing page as it was archived, month by month (with and without `www.`, since the archive keeps the exact address). Where it has no archive of a page, point-in-time search (`query_time`) reads what the index held on each date.
5. **Moves and what followed.** Claude turns the sources into a timeline of moves (`M7`): launches, rounds, hiring, layoffs, positioning, partnerships, new markets and price changes. Each outcome (*held, grew, reversed, stalled, unclear, too recent*) is read only from sources dated after the move.
6. **Checked twice.**
   - Every move's sources must name the company.
   - Keenable fetches each pricing page live today (`max_age_hours: 0`), and history the live page contradicts is corrected.
   - Every recommendation must rest on moves that passed.
7. **Your store.** CREEM gives the founder's real plans (more exact than their site) and their sales: revenue in the 14 days after each competitor move. The analysis compares their plans with competitors' prices.
8. **Scenarios** (from Unicorn Oracle). Drivers are tagged PESTEL plus competition and rated for impact and uncertainty. The two most uncertain high-impact drivers become the axes of a 2×2 scenario matrix. Each scenario gets a probability, a best move and signposts to watch.
9. **Three moves.** Each recommendation cites its precedents. Discounts, annual plans and new tiers start in the founder's CREEM store with one click, with a checkout to sell them.
10. **Your moves, tracked.** Each started move gets an id (`Y1`) and is tracked in CREEM: was its checkout paid, how often the discount was redeemed, orders and revenue since. Like competitors' moves: what was done, and what followed.
11. **Keep watching (paid).** Watch is Precedent's paid plan: €19/month through CREEM. After the checkout, Precedent asks CREEM whether it was paid (no public webhook needed), then starts Keenable Monitors: a page monitor on every competitor's pricing page and a news monitor per competitor. The subscriber manages or cancels in CREEM's customer portal.

## Business model

Reports are free: they're how a founder finds Precedent. **Watch** is what they pay for: €19/month, sold and billed through CREEM as merchant of record. It keeps the report alive with daily Keenable monitors and a briefing whenever a competitor moves, tied to the report's moves and recommendations.

## Backtest: why trust it?

Tick **Backtest** and pick a past date. The whole analysis runs on the web **as it stood then**: every search uses `query_time`, so no later page can leak in, and the live check is skipped. Precedent then searches what was published *after* that date and grades the old forecast:
- which scenario actually happened;
- whether each recommendation would have paid off.

## Judge it in 30 seconds

```bash
cd backend && python -m venv .venv && .venv/Scripts/pip install -r requirements-dev.txt   # Windows
.venv/Scripts/python -m uvicorn app.main:app --port 8000
cd frontend && npm install && npm run dev   # http://localhost:5173
```

With no keys, click a **recorded live run**. It replays a real run with its original pacing (sped up), and **Backtest** shows a forecast graded against what happened. With keys, paste any startup's website.

## How Keenable is used

| Feature | Endpoint | What it gives the founder |
|---|---|---|
| Fetch | `POST /v1/fetch` | Reads the founder's own site, so there's no form to fill in |
| Search | `POST /v1/search` (`exclude_domains`, `published_after`) | Competitors, then two years of each one's moves across five topics |
| Point-in-time search | `POST /v1/search` (`query_time`, `site`) | Pricing pages as they stood month by month; the whole backtest |
| Time Machine | `POST /v1/time-machine/versions`, `/fetch` | Competitors' pricing pages as archived, month by month |
| Live fetch | `POST /v1/fetch` (`max_age_hours: 0`) | Today's pricing pages, to correct stale history |
| Monitors | `POST /v1/monitors` (`page` and `search`), `GET …/results`, `…/versions` | Keeps watching after the report: pricing-page changes and new moves |
| `session_id` | every search | Groups one run's calls; the report ends with a count of each |

Time Machine is an Early Access feature (enabled on our account). Where it has no archive of a page, the app says so on screen and uses point-in-time search. SELECT is paid per query over x402 and isn't used.

## How CREEM is used

CREEM is both the founder's store and Precedent's own till.

| Feature | Endpoint | What it does |
|---|---|---|
| Products (read) | `GET /v1/products/search` | The founder's real plans, used in the analysis next to competitors' prices |
| Transactions | `GET /v1/transactions/search` | The founder's revenue in the 14 days after each competitor move; orders and revenue of each move they start |
| Discounts | `POST /v1/discounts`, `GET /v1/discounts` | Starts a recommended discount; tracks its `redeem_count` |
| Products (create) | `POST /v1/products` | Starts a recommended annual plan or new tier; creates Precedent's own Watch plan once |
| Checkouts | `POST /v1/checkouts`, `GET /v1/checkouts` | A checkout for each new offer and for Watch; reading it back confirms payment and unlocks Watch |
| Customer portal | `POST /v1/customers/billing` | The Watch subscriber manages or cancels their subscription |
| Webhooks | `checkout.completed`, `creem-signature` (HMAC-SHA256) | When deployed with a public URL, counts sales per report and kind |
| Sandbox | `POST /v1/sandboxes` | A test store with no signup, for building and demoing with test cards |

`CREEM_BASE_URL` defaults to test mode (`https://test-api.creem.io`). A live key needs `https://api.creem.io`, and the UI warns that actions then create real objects in the store.

## Claude

Claude Opus 5.5 with structured outputs (Pydantic models via `messages.parse`) does the reading and reasoning:
- the profile;
- picking competitors;
- reading price tables;
- extracting moves and their outcomes;
- the drivers, scenarios and recommendations (high effort, with server-side refusal fallbacks);
- grading the backtest.

The checks are deterministic code, not another model call.

## Honest limits

- **A precedent is not a forecast.** "Worked in 3 of 5" comes with an 80% Wilson range, which is wide for small samples, and the UI shows it.
- **Outcome is a proxy.** "Held" means the company kept the move, not that it made money.
- **Point-in-time history is coarse.** Search snippets show part of a page, so with snippets only price changes on plans seen on both dates count; a plan missing from a snippet isn't counted as removed.
- **Revenue around a move is correlation**, shown next to the move, not a causal claim.

## Configuration

Copy `.env.example` to `.env`. You need `KEENABLE_API_KEY` and `ANTHROPIC_API_KEY` for live runs. CREEM is optional.

## Deploy

One container serves the API and the built site:

```bash
docker build -t precedent .
docker run -p 8000:8000 --env-file .env -e PUBLIC_URL=https://your-domain precedent
```

Without Docker: `cd frontend && npm run build`, then run uvicorn as above; it serves `frontend/dist` at `/`.

- `PUBLIC_URL` must be the site's public address: CREEM sends buyers back there after a checkout.
- Paying for Watch is confirmed by asking CREEM, so no webhook is needed. To count sales per report as well, point a CREEM webhook at `PUBLIC_URL/api/creem/webhook` and set `CREEM_WEBHOOK_SECRET`.
- Reports, watches and drafts are JSON files under `DATA_DIR`: mount a volume there to keep them.

## Tests

```bash
cd backend && .venv/Scripts/python -m pytest -q
```

They cover:
- outcomes of price histories, rollbacks and snippet-only histories;
- Watch stays locked until CREEM confirms the payment;
- the live correction;
- the citation and recommendation checks;
- the playbook ranges and the evidence ledger;
- the CREEM webhook signature.

## Where it comes from

Built at the hackathon. It merges two ideas: **Unicorn Oracle**, our team's Junction 2026 project (evidence ids on every claim, drivers, a 2×2 scenario matrix, an independent check, recorded runs), and **Precedent** (competitor moves, and what happened next). The code here was written for this project.
