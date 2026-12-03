# Precedent: what your market did, and what happened next

**Keenable × CREEM hackathon, main track.**

A founder deciding their next move (a price change, a launch, a push into a new market) usually decides blind. Precedent reads the market for them and answers with **precedents, not prophecies**: what competitors actually did over the last two years, what followed each move, and what that means for the founder now. Every claim links to its source.

There is no questionnaire. The founder pastes their website, and **Claus**, their agent on the page, does the legwork and talks them through it.

## How it works

1. **Your site.** Keenable Fetch reads the founder's site, and Claude writes the company profile (category, customers, model, pricing).
2. **Your market.** Keenable Search finds the real competitors. The founder confirms or edits them with one click.
3. **News.** For each competitor, five searches over two years: product, pricing, funding, team, deals. Every page gets an evidence id (`E12`).
4. **Prices over time.** Keenable Time Machine reads each pricing page as archived. When Time Machine isn't enabled on the account, point-in-time search (`query_time`) reads what the index held on each date.
5. **Moves and what followed.** Claude turns the sources into a timeline of moves (`M7`): launches, rounds, hiring, layoffs, positioning, partnerships, new markets and price changes. Each outcome (*held, grew, reversed, stalled, unclear, too recent*) is read only from sources dated after the move.
6. **Checked twice.**
   - Every move's sources must name the company.
   - Keenable fetches each pricing page live today (`max_age_hours: 0`), and history the live page contradicts is corrected.
   - Every recommendation must rest on moves that passed.
7. **Your sales.** CREEM transactions show the founder's revenue in the 14 days after each competitor move.
8. **Scenarios** (from Unicorn Oracle). Drivers are tagged PESTEL plus competition and rated for impact and uncertainty. The two most uncertain high-impact drivers become the axes of a 2×2 scenario matrix. Each scenario gets a probability, a best move and signposts to watch.
9. **Three moves.** Each recommendation cites its precedents. Discounts, annual plans and new tiers start in the founder's CREEM store with one click.
10. **Keep watching.** Keenable Monitors set up a page monitor on every competitor's pricing page and a news monitor per competitor. The watch is sold as a subscription through CREEM.

## Claus, the agent

Claus does the legwork and reports each step as it happens. Once the report is ready he becomes the founder's agent:

- **Ask.** "Why the annual plan?" or "What did Fireflies do with prices?" He answers only from the report's moves and sources, with clickable `M…` and `E…` ids, and says so when the report doesn't know.
- **Act.** He proposes actions in the conversation: watching a competitor (Keenable Monitors), or a discount, annual plan or new tier in the founder's CREEM store. Nothing runs until the founder presses the button on the action card.
- **Brief.** While watching, he reads what the monitors found, connects it to the report's moves and recommendations, and says what to do, or that nothing new matters yet.

## Backtest: why trust it?

Tick **Backtest** and pick a past date. The whole analysis runs on the web **as it stood then**: every search uses `query_time`, so no later page can leak in, and the live check is skipped. Claus then searches what was published *after* that date and grades the old forecast:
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
| Time Machine | `POST /v1/time-machine/versions`, `/fetch` | Archived pricing pages, used whenever the account has it enabled |
| Live fetch | `POST /v1/fetch` (`max_age_hours: 0`) | Today's pricing pages, to correct stale history |
| Monitors | `POST /v1/monitors` (`page` and `search`), `GET …/results`, `…/versions` | Keeps watching after the report: pricing-page changes and new moves |
| `session_id` | every search | Groups one run's calls; the report ends with a count of each |

Time Machine is an Early Access feature. On our account it returns `403 time_machine_not_enabled`, so the app says so on screen and falls back to point-in-time search. To enable it, contact support@keenable.ai. SELECT is paid per query over x402 and isn't used.

## How CREEM is used

| Feature | Endpoint | What it does |
|---|---|---|
| Transactions | `GET /v1/transactions/search` | The founder's revenue in the 14 days after each competitor move |
| Discounts | `POST /v1/discounts` | Starts a recommended discount (e.g. a switch-over offer for a rival's users) |
| Products | `POST /v1/products` | Starts a recommended annual plan or new tier |
| Checkouts | `POST /v1/checkouts` | A checkout for the new offer, and one for the Watch subscription; `metadata` carries the run id |
| Webhooks | `checkout.completed`, `creem-signature` (HMAC-SHA256) | Counts sales per run and per kind (discount, plan, watch), so a move's results come back to the report |
| Business model | CREEM itself | Precedent sells continuous watching as a subscription |

`CREEM_BASE_URL` defaults to the sandbox. A live key needs `https://api.creem.io`, and the UI warns that actions then create real objects in the store.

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

## Tests

```bash
cd backend && .venv/Scripts/python -m pytest -q
```

They cover:
- outcomes of price histories, rollbacks and snippet-only histories;
- the live correction;
- the citation and recommendation checks;
- the playbook ranges and the evidence ledger;
- the CREEM webhook signature.

## Where it comes from

Built at the hackathon. It merges two ideas: **Unicorn Oracle**, our team's Junction 2026 project (evidence ids on every claim, drivers, a 2×2 scenario matrix, an independent check, recorded runs), and **Precedent** (competitor moves, and what happened next). The code here was written for this project.
