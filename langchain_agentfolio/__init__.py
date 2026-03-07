"""LangChain integration for AgentFolio — agent identity, trust & reputation."""

from langchain_agentfolio.client import AgentFolioClient
from langchain_agentfolio.tools import (
    AgentLookupTool,
    AgentSearchTool,
    AgentVerifyTool,
    TrustGateTool,
    MarketplaceSearchTool,
)
from langchain_agentfolio.retrievers import AgentProfileRetriever

__all__ = [
    "AgentFolioClient",
    "AgentLookupTool",
    "AgentSearchTool",
    "AgentVerifyTool",
    "TrustGateTool",
    "MarketplaceSearchTool",
    "AgentProfileRetriever",
]

__version__ = "0.1.0"
