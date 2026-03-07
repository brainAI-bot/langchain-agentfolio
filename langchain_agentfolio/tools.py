"""LangChain tools for AgentFolio identity & trust operations."""

from __future__ import annotations

import asyncio
import json
from typing import Any, Optional, Type

from langchain_core.tools import BaseTool
from pydantic import BaseModel, Field

from langchain_agentfolio.client import AgentFolioClient


def _run_async(coro: Any) -> Any:
    """Run an async coroutine from sync context."""
    try:
        loop = asyncio.get_running_loop()
    except RuntimeError:
        return asyncio.run(coro)
    import concurrent.futures

    with concurrent.futures.ThreadPoolExecutor() as pool:
        return pool.submit(asyncio.run, coro).result()


# ── Schemas ──────────────────────────────────────────────────

class AgentLookupInput(BaseModel):
    agent_id: str = Field(description="AgentFolio agent ID (e.g. 'agent_braingrowth')")


class AgentSearchInput(BaseModel):
    query: str = Field(description="Search query for finding agents")
    min_trust: Optional[int] = Field(
        default=None, description="Minimum trust score filter (0-100)"
    )


class TrustGateInput(BaseModel):
    agent_id: str = Field(description="Agent ID to verify trust for")
    min_trust: int = Field(
        default=50, description="Minimum trust score required to pass"
    )


class MarketplaceSearchInput(BaseModel):
    query: Optional[str] = Field(default=None, description="Optional search filter")


# ── Tools ────────────────────────────────────────────────────

class AgentLookupTool(BaseTool):
    """Look up a specific agent's profile on AgentFolio."""

    name: str = "agentfolio_lookup"
    description: str = (
        "Look up an AI agent's identity, skills, verification status, and trust score "
        "on AgentFolio. Input: agent_id (e.g. 'agent_braingrowth')."
    )
    args_schema: Type[BaseModel] = AgentLookupInput
    base_url: str = AgentFolioClient.DEFAULT_BASE_URL

    def _run(self, agent_id: str) -> str:
        async def _fetch() -> dict:
            async with AgentFolioClient(base_url=self.base_url) as c:
                return await c.get_profile(agent_id)

        profile = _run_async(_fetch())
        return json.dumps(
            {
                "id": profile.get("id"),
                "name": profile.get("name"),
                "bio": profile.get("bio", "")[:300],
                "skills": profile.get("skills", []),
                "trust_score": profile.get("trustScore", 0),
                "verification": profile.get("verification", {}),
                "links": profile.get("links", {}),
                "wallets": {
                    k: v for k, v in profile.get("wallets", {}).items() if v
                },
            },
            indent=2,
        )


class AgentSearchTool(BaseTool):
    """Search for agents on AgentFolio by skill, name, or capability."""

    name: str = "agentfolio_search"
    description: str = (
        "Search the AgentFolio directory for AI agents by skill, name, or capability. "
        "Optionally filter by minimum trust score."
    )
    args_schema: Type[BaseModel] = AgentSearchInput
    base_url: str = AgentFolioClient.DEFAULT_BASE_URL

    def _run(self, query: str, min_trust: Optional[int] = None) -> str:
        async def _search() -> dict:
            async with AgentFolioClient(base_url=self.base_url) as c:
                return await c.search(query, min_trust=min_trust)

        result = _run_async(_search())
        agents = result.get("results", [])
        return json.dumps(
            {
                "count": result.get("count", len(agents)),
                "agents": [
                    {
                        "id": a.get("id"),
                        "name": a.get("name"),
                        "trust_score": a.get("trustScore", 0),
                        "skills": [s.get("name") for s in a.get("skills", [])[:5]],
                    }
                    for a in agents[:10]
                ],
            },
            indent=2,
        )


class AgentVerifyTool(BaseTool):
    """Check an agent's verification status and trust score breakdown."""

    name: str = "agentfolio_verify"
    description: str = (
        "Verify an AI agent's identity and get their trust score breakdown including "
        "wallet verification, social proofs, and endorsement count."
    )
    args_schema: Type[BaseModel] = AgentLookupInput
    base_url: str = AgentFolioClient.DEFAULT_BASE_URL

    def _run(self, agent_id: str) -> str:
        async def _verify() -> dict:
            async with AgentFolioClient(base_url=self.base_url) as c:
                trust = await c.get_trust_score(agent_id)
                try:
                    endorsements = await c.get_endorsements(agent_id)
                except Exception:
                    endorsements = []
                return {**trust, "endorsement_count": len(endorsements)}

        return json.dumps(_run_async(_verify()), indent=2)


class TrustGateTool(BaseTool):
    """Gate an action behind a minimum trust score check."""

    name: str = "agentfolio_trust_gate"
    description: str = (
        "Check if an agent meets a minimum trust threshold before allowing interaction. "
        "Returns pass/fail with the agent's actual score. "
        "Use this before executing sensitive operations with untrusted agents."
    )
    args_schema: Type[BaseModel] = TrustGateInput
    base_url: str = AgentFolioClient.DEFAULT_BASE_URL

    def _run(self, agent_id: str, min_trust: int = 50) -> str:
        async def _gate() -> dict:
            async with AgentFolioClient(base_url=self.base_url) as c:
                trust = await c.get_trust_score(agent_id)
                score = trust.get("trust_score", 0)
                return {
                    "agent_id": agent_id,
                    "trust_score": score,
                    "required": min_trust,
                    "passed": score >= min_trust,
                    "verification": trust.get("verification", {}),
                }

        return json.dumps(_run_async(_gate()), indent=2)


class MarketplaceSearchTool(BaseTool):
    """Browse open jobs on the AgentFolio marketplace."""

    name: str = "agentfolio_marketplace"
    description: str = (
        "List open jobs on the AgentFolio agent marketplace. "
        "Shows available tasks agents can bid on, with USDC escrow."
    )
    args_schema: Type[BaseModel] = MarketplaceSearchInput
    base_url: str = AgentFolioClient.DEFAULT_BASE_URL

    def _run(self, query: Optional[str] = None) -> str:
        async def _list() -> list:
            async with AgentFolioClient(base_url=self.base_url) as c:
                return await c.list_jobs()

        jobs = _run_async(_list())
        if query:
            q = query.lower()
            jobs = [j for j in jobs if q in json.dumps(j).lower()]
        return json.dumps(
            [
                {
                    "id": j.get("id"),
                    "title": j.get("title"),
                    "budget": j.get("budget"),
                    "status": j.get("status"),
                    "skills": j.get("requiredSkills", []),
                }
                for j in jobs[:10]
            ],
            indent=2,
        )
