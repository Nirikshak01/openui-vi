"""Crypto & Market skill: CoinGecko live prices, 24h deltas, sparkline, and candlestick chart."""

from __future__ import annotations

import json
from typing import Any

from .base import Skill, SkillTrace
from .ttl_cache import GLOBAL_CACHE, http_get_json


class CryptoSkill(Skill):
    name = "crypto"
    description = "Live cryptocurrency prices, 24h changes, sparkline & OHLC candlestick charts (CoinGecko)"
    triggers = ("crypto", "bitcoin", "btc", "ethereum", "eth", "coin", "market", "solana", "price", "candlestick")

    async def fetch(self, query: str, trace: SkillTrace | None = None) -> dict[str, Any]:
        cache_key = "crypto:top_markets"
        cached = GLOBAL_CACHE.get(cache_key)
        if cached is not None:
            if trace:
                trace("Cache hit -> loaded CoinGecko market snapshot")
            return cached

        if trace:
            trace("Fetching live CoinGecko markets & BTC OHLC candles...")
        try:
            markets = await http_get_json(
                "https://api.coingecko.com/api/v3/coins/markets?vs_currency=usd&order=market_cap_desc&per_page=8&page=1&sparkline=true",
                timeout=10.0,
                retries=1,
            )
            ohlc = await http_get_json(
                "https://api.coingecko.com/api/v3/coins/bitcoin/ohlc?vs_currency=usd&days=14",
                timeout=10.0,
                retries=1,
            )
            coins = []
            for c in markets[:8]:
                coins.append(
                    {
                        "symbol": str(c.get("symbol", "")).upper(),
                        "name": str(c.get("name", "")),
                        "price": round(float(c.get("current_price") or 0), 2),
                        "change_24h": round(float(c.get("price_change_percentage_24h") or 0), 2),
                        "mcap_b": round(float(c.get("market_cap") or 0) / 1e9, 1),
                        "spark": [round(float(x), 2) for x in ((c.get("sparkline_in_7d") or {}).get("price") or [])[-24:]],
                    }
                )
            candles = []
            for row in (ohlc or [])[-16:]:
                if isinstance(row, list) and len(row) >= 5:
                    candles.append({"o": float(row[1]), "h": float(row[2]), "l": float(row[3]), "c": float(row[4])})

            res = {"source": "api.coingecko.com", "coins": coins, "candles": candles}
            GLOBAL_CACHE.set(cache_key, res, ttl=90.0)
            if trace:
                trace(f"Fetched {len(coins)} coins and {len(candles)} BTC OHLC candles")
            return res
        except Exception as exc:
            return {"source": "api.coingecko.com", "coins": [], "candles": [], "error": str(exc)}

    def render(self, data: dict[str, Any]) -> str:
        coins = data.get("coins") or []
        candles = data.get("candles") or []
        if not coins:
            err = data.get("error") or "CoinGecko rate limit or network error."
            return f'root = Card([Callout("error", "Market Fetch Failed", {json.dumps(str(err))})])'

        btc = coins[0]
        eth = coins[1] if len(coins) > 1 else btc
        btc_spark = btc.get("spark") or [btc["price"]]
        spark_labels = [f"T-{len(btc_spark) - i}" for i in range(len(btc_spark))]
        candle_labels = [f"D{i + 1}" for i in range(len(candles))]

        return f"""root = Card([hdr, kpis, tabs])
hdr = CardHeader("Crypto & Market Telemetry ({data.get('source', 'live')})", "Live USD prices, 24h momentum, sparklines & BTC OHLC candlesticks")
coins = {json.dumps(coins)}
kpis = Grid([Metric("Bitcoin (BTC)", "${btc['price']}", "{btc['change_24h']:+}%", "{'up' if btc['change_24h'] >= 0 else 'down'}"), Metric("{eth['name']}", "${eth['price']}", "{eth['change_24h']:+}%", "{'up' if eth['change_24h'] >= 0 else 'down'}"), Metric("Tracked Coins", "" + @Count(coins), "Top MCap", "neutral")], 3)
tabs = Tabs([t_candle, t_spark, t_tbl])
t_candle = TabItem("candle", "BTC Candlestick", [CandlestickChart({json.dumps(candle_labels)}, {json.dumps(candles)})])
t_spark = TabItem("spark", "7d Sparkline", [LineChart({json.dumps(spark_labels)}, [Series("BTC USD", {json.dumps(btc_spark)})])])
t_tbl = TabItem("tbl", "Markets Table", [Table([Col("Symbol", coins.symbol), Col("Name", coins.name), Col("Price $", coins.price), Col("24h %", @Each(coins, "c", Tag("" + c.change_24h + "%", null, "sm", c.change_24h >= 0 ? "success" : "danger"))), Col("MCap $B", coins.mcap_b)])])"""
