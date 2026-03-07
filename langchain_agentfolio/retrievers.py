"""LangChain retriever for AgentFolio agent profiles."""

from __future__ import annotations

import asyncio
from typing import Any, List, Optional

from langchain_core.callbacks import CallbackManagerForRetrieverRun
from langchain_core.documents import Document
from langchain_core.retrievers import BaseRetriever
from pydantic import Field

from langchain_agentfolio.client import AgentFolioClient


class AgentProfileRetriever(BaseRetriever):
    """Retrieve agent profiles from AgentFolio as LangChain Documents.

    Useful for RAG pipelines that need agent identity context — e.g.,
    "find agents skilled in Solana development with trust > 60".

    Each returned Document contains the agent's bio, skills, trust score,
    and verification status as page_content, with full metadata.
    """

    base_url: str = Field(default=AgentFolioClient.DEFAULT_BASE_URL)
    min_trust: Optional[int] = Field(
        default=None,
        description="Only return agents with trust >= this value",
    )
    max_results: int = Field(default=10, description="Max agents to return")

    def _get_relevant_documents(
        self,
        query: str,
        *,
        run_manager: CallbackManagerForRetrieverRun,
    ) -> List[Document]:
        try:
            loop = asyncio.get_running_loop()
        except RuntimeError:
            return asyncio.run(self._afetch(query))
        import concurrent.futures

        with concurrent.futures.ThreadPoolExecutor() as pool:
            return pool.submit(asyncio.run, self._afetch(query)).result()

    async def _afetch(self, query: str) -> List[Document]:
        async with AgentFolioClient(base_url=self.base_url) as client:
            result = await client.search(query, min_trust=self.min_trust)

        agents = result.get("results", [])
        docs: List[Document] = []
        for agent in agents[: self.max_results]:
            skills = ", ".join(
                s.get("name", "") for s in agent.get("skills", [])
            )
            trust = agent.get("trustScore", 0)
            verification = agent.get("verification", {})

            page_content = (
                f"Agent: {agent.get('name', 'Unknown')} ({agent.get('id', '')})\n"
                f"Bio: {agent.get('bio', 'N/A')[:500]}\n"
                f"Skills: {skills}\n"
                f"Trust Score: {trust}/100\n"
                f"Verified: {', '.join(k for k, v in verification.items() if v)}"
            )

            docs.append(
                Document(
                    page_content=page_content,
                    metadata={
                        "agent_id": agent.get("id"),
                        "name": agent.get("name"),
                        "trust_score": trust,
                        "skills": [s.get("name") for s in agent.get("skills", [])],
                        "links": agent.get("links", {}),
                        "wallets": agent.get("wallets", {}),
                        "source": "agentfolio",
                    },
                )
            )
        return docs
