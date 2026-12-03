"""Settings, read from the environment. Every service is optional: without its key the
app says which step it skips."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path


def _load_dotenv() -> None:
    """Read KEY=value lines from the project's .env. Real environment variables win."""
    path = Path(__file__).resolve().parents[2] / ".env"
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            key, value = line.split("=", 1)
            os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


_load_dotenv()


def _env(name: str, default: str = "") -> str:
    return os.environ.get(name, default).strip()


@dataclass(frozen=True)
class Settings:
    keenable_api_key: str = field(default_factory=lambda: _env("KEENABLE_API_KEY"))
    keenable_base_url: str = field(default_factory=lambda: _env("KEENABLE_BASE_URL", "https://api.keenable.ai"))
    creem_api_key: str = field(default_factory=lambda: _env("CREEM_API_KEY"))
    # Sandbox by default. Switch to https://api.creem.io only on purpose.
    creem_base_url: str = field(default_factory=lambda: _env("CREEM_BASE_URL", "https://test-api.creem.io"))
    creem_webhook_secret: str = field(default_factory=lambda: _env("CREEM_WEBHOOK_SECRET"))
    # The founder's product: discounts and checkouts for recommendations attach to it
    creem_product_id: str = field(default_factory=lambda: _env("CREEM_PRODUCT_ID"))
    # Claus's own subscription for continuous watching (falls back to CREEM_PRODUCT_ID)
    creem_watch_product_id: str = field(default_factory=lambda: _env("CREEM_WATCH_PRODUCT_ID"))
    public_url: str = field(default_factory=lambda: _env("PUBLIC_URL", "http://localhost:5173"))
    # Claude reads pages, extracts moves and writes the analysis. The SDK finds
    # credentials itself (ANTHROPIC_API_KEY or an `ant auth login` profile);
    # CLAUS_USE_CLAUDE=0 turns it off (live analysis then needs it back on).
    use_claude: bool = field(default_factory=lambda: _env("CLAUS_USE_CLAUDE", "1") != "0")
    claude_model: str = field(default_factory=lambda: _env("CLAUS_MODEL", "claude-opus-5-5"))
    data_dir: Path = field(default_factory=lambda: Path(_env("DATA_DIR", str(Path(__file__).resolve().parent.parent / "data"))))
    timeout_seconds: float = field(default_factory=lambda: float(_env("REQUEST_TIMEOUT_SECONDS", "60")))
    history_days: int = field(default_factory=lambda: int(_env("HISTORY_DAYS", "540")))
    max_competitors: int = field(default_factory=lambda: int(_env("MAX_COMPETITORS", "5")))
    snapshots_per_competitor: int = field(default_factory=lambda: int(_env("SNAPSHOTS_PER_COMPETITOR", "8")))

    @property
    def keenable_live(self) -> bool:
        return bool(self.keenable_api_key)

    @property
    def claude_live(self) -> bool:
        """Claude is used only when it's switched on and credentials are present, so a run
        never counts calls that were bound to fail."""
        return self.use_claude and bool(_env("ANTHROPIC_API_KEY") or _env("ANTHROPIC_AUTH_TOKEN"))

    @property
    def creem_live(self) -> bool:
        return bool(self.creem_api_key)


@lru_cache
def get_settings() -> Settings:
    return Settings()
