# Little Claus: who was nice with their prices this year

**Keenable × CREEM hackathon, main track.**

A competitor just changed their prices. Should you follow, hold, or pounce? Founders of small software shops decide this blind. Little Claus answers with **precedents, not prophecies**:

1. **Chimneys.** Keenable Search finds your competitors' pricing pages.
2. **Past Christmases.** Keenable Time Machine reads each pricing page as it stood month by month over the last 18 months.
3. **The list.** Every price rise, cut, new tier and removed free tier becomes a precedent. A move is **nice** if it held for 60 days and **naughty** if it was rolled back. We can't see a competitor's revenue, but we can see whether they kept the change.
4. **Checking it twice.** Keenable fetches every pricing page **live** today, and a verdict that the live page contradicts is corrected on screen.
5. **Your stocking.** Your own sales from CREEM, with each competitor's move pinned on the chart, and how your revenue moved in the two weeks after it.
6. **The gift.** A pricing committee (CFO, Growth and Skeptic elves) picks one move, citing precedent ids. One click wraps it in CREEM: a discount code or a new plan, plus a sandbox checkout link. CREEM's `checkout.completed` webhook tells Claus each time the gift is opened.

Claus walks between the six chimneys as the server streams each step, so the walk *is* the progress bar.

## Judge it in 30 seconds

```bash
cd backend && python -m venv .venv && .venv/Scripts/pip install -r requirements-dev.txt   # Windows
.venv/Scripts/python -m uvicorn app.main:app --port 8000
cd frontend && npm install && npm run dev   # http://localhost:5173
```

Pick **demo market** and press **Send Claus out**. The demo uses four fictional companies and invented sales, says so on screen, and makes no API calls. In the demo:

- Recapo raised Pro from 12 to 15 and kept it, so it's **nice**.
- Minutemint cut Pro to 14 and rolled it back four months later, so it's **naughty**.
- Echonote raised Pro to 13, and its archived pages say the rise held, but the **live page is back at 10**: checking twice flips the verdict.
- The gift is a switch-over discount aimed at Recapo's users. Press **Wrap it in CREEM**.

With keys, choose **live web** and describe your own store.

## How Keenable is used

| Feature | Endpoint | What it gives Claus |
|---|---|---|
| Search | `POST /v1/search` | Competitors' pricing pages, from a plain description of your product |
| Time Machine versions | `POST /v1/time-machine/versions` | Every archived version of a pricing page, collapsed to one per month |
| Time Machine fetch | `POST /v1/time-machine/fetch` (`as_of`) | The page as it stood on that date, so the price history can be read |
| Point-in-time search | `POST /v1/search` (`site` + `query_time`) | Fallback when Time Machine isn't enabled: the competitor's site as the index saw it on each date |
| Live fetch | `POST /v1/fetch` (`retrieval.max_age_hours: 0`) | Today's page, for checking every verdict twice |
| `session_id` | search and Time Machine calls | Groups one run's calls; the report ends with a count of each |

Time Machine is a premium feature. If it isn't enabled on your Keenable organization (`403 time_machine_not_enabled`), Claus says so on screen and reads the history through point-in-time search instead. To enable it, contact support@keenable.ai.

## How CREEM is used

| Feature | Endpoint | What it gives Claus |
|---|---|---|
| Transactions | `GET /v1/transactions/search` | Your daily revenue, to measure what each competitor move did to you |
| Discounts | `POST /v1/discounts` | The gift, when it's a discount code |
| Products | `POST /v1/products` | The gift, when it's a new plan (annual or a new tier) |
| Checkouts | `POST /v1/checkouts` | A sandbox checkout carrying the run id in `metadata` |
| Webhooks | `checkout.completed`, `creem-signature` (HMAC-SHA256) | Counts how often the gift was opened and what it earned |
| Business model | CREEM itself | Little Claus sells as a subscription for continuous watching, with credits for deep reports |

CREEM runs against the **sandbox** (`https://test-api.creem.io`) unless you change `CREEM_BASE_URL` on purpose.

## Claude

When credentials are available (an `ANTHROPIC_API_KEY`, or an `ant auth login` profile), Claude Opus 5.5 reads archived pricing pages into tiers with structured outputs, and runs the committee. Server-side refusal fallbacks are on for the committee call. Without Claude, a regex reader and a transparent rule-based committee take over, so a run never stops for want of a model. `CLAUS_USE_CLAUDE=0` forces the rules.

## Honest limits

- A **precedent is not a forecast**. "Held 3 of 4" comes with an 80% Wilson range, which is wide for small samples, and the UI shows it.
- "Survived" is a proxy for success. A company can keep a bad price out of stubbornness.
- Reading prices from archived pages is the fragile step. The regex fallback handles common layouts only, and Claude does much better.
- Point-in-time search sees snippets, not whole pages, so its history is coarser than Time Machine's.
- Revenue change around a competitor's move is correlation, shown as a pin on a chart, not a causal claim.

## Configuration

Copy `.env.example` to `.env` (or export the variables). Every service is optional.

## Tests

```bash
cd backend && .venv/Scripts/python -m pytest -q
```

The tests cover the naughty-or-nice rules (survival, rollbacks, the live audit, the Wilson range), the full demo run over the API, gift wrapping and the CREEM webhook signature.

## Where it comes from

Built at the hackathon. The shape (FastAPI streaming events, a Vue front end, evidence ids on every claim, an independent second check, recorded demo runs) follows ideas from our team's earlier project, Unicorn Oracle (Junction 2026). The code here was written for this project.
