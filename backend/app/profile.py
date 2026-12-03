"""No questionnaire: Claus reads the founder's own site with Keenable Fetch, writes the
company profile with Claude, then finds the real competitors with Keenable Search."""

from __future__ import annotations

import asyncio
from typing import Any
from urllib.parse import urlparse

from pydantic import BaseModel, Field

from .evidence import Ledger
from .keenable import Keenable, KeenableError
from .llm import Claude


class Tier(BaseModel):
    name: str
    monthly_price: float | None = Field(description="Per month in the page's currency; null if 'contact us'")


class Profile(BaseModel):
    name: str
    one_liner: str = Field(description="What it sells and to whom, in under 15 words")
    category: str = Field(description="The market category in 2 to 5 words, e.g. 'AI meeting notes'")
    customers: str = Field(description="Who buys it")
    business_model: str = Field(description="e.g. 'freemium SaaS, per seat'")
    currency: str = Field(description="ISO code, e.g. EUR or USD")
    pricing: list[Tier]
    stage: str = Field(description="Best guess from the site: idea, early, growing or established")
    region: str
    competitor_searches: list[str] = Field(description="Three web searches that would surface direct competitors")


class Pick(BaseModel):
    name: str
    homepage: str = Field(description="The competitor's own site, e.g. https://otter.ai")
    why: str = Field(description="Why it competes, in one short sentence")
    evidence: list[str] = Field(description="Evidence ids where it appears")


class Picks(BaseModel):
    competitors: list[Pick]


PROFILE_SYSTEM = (
    "You read a company's own website and describe the company factually. Use only what the "
    "pages say; where they say nothing, give your best careful guess and keep it short."
)
PICK_SYSTEM = (
    "You pick a company's direct competitors from web search results. Pick real companies "
    "that sell a similar product to similar customers. Comparison and 'best tools' articles "
    "are fine sources for names, but never pick the article's publisher or a directory. "
    "Never pick the company itself."
)


def host_of(url: str) -> str:
    return urlparse(url if "://" in url else f"https://{url}").netloc.lower().removeprefix("www.")


def normalise_url(url: str) -> str:
    url = url.strip()
    return url if "://" in url else f"https://{url}"


def looks_like_address(url: str) -> bool:
    """yourcompany.com or https://yourcompany.com/page: a host with a dot and no spaces."""
    host = host_of(url.strip())
    return " " not in url.strip() and "." in host and not host.startswith(".") and not host.endswith(".")


async def read_profile(kn: Keenable, claude: Claude, url: str, ledger: Ledger) -> Profile | None:
    url = normalise_url(url)
    root = f"https://{host_of(url)}"
    try:
        pages = await kn.fetch(list(dict.fromkeys([url, f"{root}/pricing"])), max_chars=9000)
    except KeenableError as exc:
        if exc.status in (400, 404, 422):  # an address Keenable can't open
            return None
        raise
    text = []
    for page in pages:
        if page["content"] and not page["error"]:
            ev = ledger.add(url=page["url"], title=page["title"] or page["url"], snippet=page["content"][:1500],
                            published_at=page["acquired_at"], company="", topic="site", source="fetch")
            text.append(f"<page id='{ev}' url='{page['url']}'>\n{page['content'][:9000]}\n</page>")
    if not text:
        return None
    return await claude.parse(Profile, PROFILE_SYSTEM, "Describe this company.\n\n" + "\n".join(text))


async def find_competitors(kn: Keenable, claude: Claude, profile: Profile, own_url: str, ledger: Ledger,
                           limit: int = 5) -> list[dict[str, Any]]:
    own = host_of(own_url)
    queries = list(dict.fromkeys([*profile.competitor_searches[:3], f"{profile.name} alternatives",
                                  f"best {profile.category} tools compared"]))
    batches = await asyncio.gather(*(kn.search(q, max_results=10, exclude_domains=[own], snippet_max_length=500)
                                     for q in queries), return_exceptions=True)
    lines = []
    for batch in batches:
        if isinstance(batch, KeenableError) or isinstance(batch, Exception):
            continue
        for r in batch:
            ev = ledger.add(url=r["url"], title=r["title"], snippet=r["snippet"], published_at=r["published_at"],
                            topic="market", source="search")
            lines.append(ledger.get(ev).brief(400))
    if not lines:
        return []
    picks = await claude.parse(Picks, PICK_SYSTEM, (
        f"The company: {profile.name} ({own}), {profile.one_liner}. Category: {profile.category}. "
        f"Customers: {profile.customers}.\n\nPick up to {limit} direct competitors, the most relevant first.\n\n"
        + "\n\n".join(lines[:60])))
    out: list[dict[str, Any]] = []
    seen = {own}
    for p in (picks.competitors if picks else []):
        host = host_of(p.homepage)
        if not host or host in seen:
            continue
        seen.add(host)
        out.append({"name": p.name, "url": f"https://{host}", "why": p.why,
                    "evidence": [e for e in p.evidence if ledger.get(e)]})
    return out[:limit]


class Found(BaseModel):
    found: bool = Field(description="False unless one result is clearly this company's own site")
    name: str = Field(description="The company's name as its own site writes it")
    homepage: str = Field(description="The company's own site, e.g. https://otter.ai; empty if not found")
    why: str = Field(description="What it sells, in one short sentence")
    evidence: list[str] = Field(description="Evidence ids that show this is the company's site")


FIND_SYSTEM = (
    "You find a company's own website in web search results. Pick a result only if it is clearly "
    "the company's own site, not a directory, a news article, a review site or a namesake in "
    "another industry. Prefer the namesake in the given market. If unsure, say not found."
)


def _compact(text: str) -> str:
    return "".join(ch for ch in text.lower() if ch.isalnum())


async def find_company(kn: Keenable, claude: Claude | None, query: str, profile: dict[str, Any],
                       ledger: Ledger) -> dict[str, Any] | None:
    """A competitor the founder typed: a name or an address. Never guess a domain:
    a name is looked up with Keenable Search, an address is checked with Keenable Fetch."""
    query = query.strip()
    looks_like_site = "." in query and " " not in query
    if looks_like_site:
        host = host_of(query)
        try:
            pages = await kn.fetch([f"https://{host}"], max_chars=3000)
        except KeenableError:
            return None
        page = next((p for p in pages if p["content"] and not p["error"]), None)
        if not page:
            return None
        ev = ledger.add(url=page["url"], title=page["title"] or host, snippet=page["content"][:1500],
                        published_at=page["acquired_at"], company="", topic="market", source="fetch")
        name = (page["title"] or host).split("|")[0].split(" - ")[0].split(" – ")[0].strip()[:60] or host
        return {"name": name, "url": f"https://{host}", "why": "added by you", "evidence": [ev]}

    category = profile.get("category", "")
    batches = await asyncio.gather(
        kn.search(f"{query} official website", max_results=8, snippet_max_length=300),
        kn.search(f"{query} {category}", max_results=8, snippet_max_length=300), return_exceptions=True)
    results = [r for b in batches if not isinstance(b, Exception) for r in b]
    if not results:
        return None
    ids = [ledger.add(url=r["url"], title=r["title"], snippet=r["snippet"], published_at=r["published_at"],
                      topic="market", source="search") for r in results]
    if claude is not None:
        pick = await claude.parse(Found, FIND_SYSTEM, (
            f"Find the website of '{query}'. The founder named it as a competitor of {profile.get('name')}, "
            f"which is in '{category}'.\n\n" + "\n\n".join(ledger.get(i).brief(300) for i in dict.fromkeys(ids))),
            max_tokens=2000)
        if pick is None or not pick.found or not host_of(pick.homepage):
            return None
        return {"name": pick.name or query, "url": f"https://{host_of(pick.homepage)}", "why": pick.why or "added by you",
                "evidence": [e for e in pick.evidence if ledger.get(e)]}
    # Without Claude: only a host that spells the name counts
    want = _compact(query)
    for r, ev in zip(results, ids):
        host = host_of(r["url"])
        if want and want in _compact(host.split(".")[0]):
            return {"name": query, "url": f"https://{host}", "why": "added by you", "evidence": [ev]}
    return None
