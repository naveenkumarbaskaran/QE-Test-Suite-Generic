"""
Analytics tools — wraps test-analytics.js and nudge-engine.js as Python async tools.

These bridge the existing JS analytics layer into the Python agent so the
LangGraph graph and UI can consume real test result data.

Also provides:
  - score_tests_for_smoke(): adaptive smoke test scoring
  - get_analytics_summary(): condensed metrics for memory injection
  - wire_analytics_to_nudge(): feed failure data into nudge engine
"""
from __future__ import annotations

import json
import subprocess
import asyncio
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional


class AnalyticsTools:
    """
    Async wrapper for .claude/scripts/test-analytics.js and nudge-engine.js.
    Falls back to empty data if Node.js or the scripts are unavailable.
    """

    def __init__(self, repo_root: Path) -> None:
        self._repo    = repo_root
        self._scripts = repo_root / ".claude" / "scripts"

    # ------------------------------------------------------------------
    # test-analytics.js wrappers
    # ------------------------------------------------------------------

    async def get_summary(self) -> dict[str, Any]:
        """
        Run test-analytics.js --json and return the structured summary.
        Returns {} on error.
        """
        return await self._run_js("test-analytics.js", ["--json"])

    async def get_failures(self, limit: int = 10) -> list[dict]:
        """
        Return the top N failing tests, sorted by failure count.
        Each item: {test_id, fail_count, last_fail, steps}
        """
        data = await self._run_js("test-analytics.js", ["--failures", "--json"])
        if isinstance(data, list):
            return data[:limit]
        if isinstance(data, dict) and "failures" in data:
            return data["failures"][:limit]
        return []

    async def get_test_history(self, test_id: str) -> list[dict]:
        """Return run history for a specific test."""
        data = await self._run_js("test-analytics.js", ["--test", test_id, "--json"])
        if isinstance(data, list):
            return data
        if isinstance(data, dict) and "runs" in data:
            return data["runs"]
        return []

    async def score_tests_for_smoke(
        self,
        test_ids: list[str],
        release_proximity_days: int = 30,
    ) -> list[dict]:
        """
        Score a list of test IDs for smoke test prioritisation.

        Formula: failure_rate × 3 + (1 / days_since_run) × 2 + release_proximity_bonus

        Returns: list of {test_id, score, reason} sorted descending by score.
        """
        summary = await self.get_summary()
        test_data = (summary.get("tests") or {}) if isinstance(summary, dict) else {}

        # Release proximity bonus: higher if release is soon
        proximity_bonus = max(0, (30 - release_proximity_days) / 30) * 2

        scored: list[dict] = []
        for tid in test_ids:
            info = test_data.get(tid, {})
            if not info:
                # Unknown test: give a base score so it still appears
                scored.append({
                    "test_id": tid,
                    "score":   0.5 + proximity_bonus,
                    "reason":  "No history — included by default",
                    "failure_rate": None,
                    "days_since_run": None,
                })
                continue

            runs       = info.get("run_count", 1)
            fails      = info.get("fail_count", 0)
            fail_rate  = fails / runs if runs > 0 else 0

            last_run_str = info.get("last_run")
            if last_run_str:
                try:
                    last_run = datetime.fromisoformat(last_run_str.replace("Z", "+00:00"))
                    days_old = (datetime.now(timezone.utc) - last_run).days
                except Exception:
                    days_old = 30
            else:
                days_old = 30

            recency_score = 1.0 / (days_old + 1) * 2
            score = (fail_rate * 3) + recency_score + proximity_bonus

            reasons = []
            if fail_rate >= 0.5:
                reasons.append(f"{fail_rate:.0%} failure rate")
            if days_old > 7:
                reasons.append(f"not run in {days_old} days")
            if proximity_bonus > 0:
                reasons.append("release approaching")

            scored.append({
                "test_id":      tid,
                "score":        round(score, 3),
                "reason":       ", ".join(reasons) or "standard coverage",
                "failure_rate": round(fail_rate, 2),
                "days_since_run": days_old,
            })

        scored.sort(key=lambda x: x["score"], reverse=True)
        return scored

    # ------------------------------------------------------------------
    # nudge-engine.js wrappers
    # ------------------------------------------------------------------

    async def get_nudges(self) -> list[dict]:
        """
        Run nudge-engine.js --session and return due nudges.
        """
        data = await self._run_js("nudge-engine.js", ["--session", "--json"])
        if isinstance(data, list):
            return data
        if isinstance(data, dict) and "nudges" in data:
            return data["nudges"]
        return []

    async def wire_analytics_to_nudge(self) -> list[dict]:
        """
        Feed failure data from test-analytics.js into nudge-engine.js.
        Writes an analytics snapshot to a temp file and passes --analytics-json.
        Returns the updated nudge list.
        """
        analytics = await self.get_summary()
        if not analytics:
            return await self.get_nudges()

        # Write snapshot to a temp file the JS engine can read
        snapshot_path = self._repo / "workspace" / ".analytics-snapshot.json"
        try:
            snapshot_path.write_text(json.dumps(analytics, ensure_ascii=False))
        except Exception:
            return await self.get_nudges()

        data = await self._run_js(
            "nudge-engine.js", ["--session", "--analytics-json", str(snapshot_path), "--json"]
        )
        if isinstance(data, list):
            return data
        if isinstance(data, dict) and "nudges" in data:
            return data["nudges"]
        return await self.get_nudges()  # fallback

    # ------------------------------------------------------------------
    # knowledge-freshness.js wrapper
    # ------------------------------------------------------------------

    async def check_knowledge_freshness(self, skill_name: Optional[str] = None) -> dict:
        """
        Run knowledge-freshness.js and return staleness report.
        Returns {stale: bool, files: [...]}
        """
        args = ["--check"]
        if skill_name:
            args.extend(["--skill", skill_name])
        data = await self._run_js("knowledge-freshness.js", args)
        if isinstance(data, dict):
            return data
        return {"stale": False, "files": []}

    # ------------------------------------------------------------------
    # Internal
    # ------------------------------------------------------------------

    async def _run_js(self, script: str, args: list[str]) -> Any:
        """Run a .claude/scripts/JS file and parse JSON output."""
        script_path = self._scripts / script
        if not script_path.exists():
            return {}
        try:
            proc = await asyncio.create_subprocess_exec(
                "node", str(script_path), *args,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
                cwd=str(self._repo),
            )
            stdout, _ = await asyncio.wait_for(proc.communicate(), timeout=15)
            text = stdout.decode("utf-8", errors="replace").strip()
            if not text:
                return {}

            # Find the first valid JSON object/array in output
            for start_char in ("{", "["):
                idx = text.find(start_char)
                if idx >= 0:
                    try:
                        return json.loads(text[idx:])
                    except json.JSONDecodeError:
                        pass
            return {}
        except asyncio.TimeoutError:
            return {}
        except Exception:
            return {}
