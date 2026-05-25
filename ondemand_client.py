"""
OnDemand client - a thin wrapper around the OnDemand chat API.

Refactored from the OnDemand-exported script into a reusable class so it can be
called repeatedly from bot.py while keeping a single chat session alive
(so the agent remembers context across messages).
"""

import json
import logging
import os
import uuid
from typing import Optional

import requests

logger = logging.getLogger(__name__)


class OnDemandClient:
    """Holds one OnDemand chat session and exposes a simple ask() method."""

    BASE_URL = "https://api.on-demand.io/chat/v1"

    def __init__(
        self,
        api_key: str,
        agent_ids: list[str],
        endpoint_id: str,
        fulfillment_prompt: str = "",
        external_user_id: Optional[str] = None,
        temperature: float = 0.7,
        top_p: float = 1.0,
    ):
        if not api_key:
            raise ValueError("ONDEMAND_API_KEY is required")
        if not agent_ids:
            raise ValueError("ONDEMAND_AGENT_IDS is required")
        if not endpoint_id:
            raise ValueError("ONDEMAND_ENDPOINT_ID is required")

        self.api_key = api_key
        self.agent_ids = agent_ids
        self.endpoint_id = endpoint_id
        self.fulfillment_prompt = fulfillment_prompt
        if external_user_id:
            self.external_user_id = external_user_id
        else:
            self.external_user_id = str(uuid.uuid4())
            logger.warning(
                "No ONDEMAND_EXTERNAL_USER_ID set — using random UUID %s. "
                "Dashboard history will be fragmented across restarts.",
                self.external_user_id,
            )
        self.temperature = temperature
        self.top_p = top_p

        self._session_id: Optional[str] = None

    @property
    def headers(self) -> dict:
        return {
            "apikey": self.api_key,
            "Content-Type": "application/json",
        }

    def create_session(self) -> str:
        """Create a fresh OnDemand chat session and store its ID."""
        url = f"{self.BASE_URL}/sessions"
        body = {
            "agentIds": self.agent_ids,
            "externalUserId": self.external_user_id,
        }

        logger.info("Creating OnDemand chat session")
        response = requests.post(url, json=body, headers=self.headers, timeout=30)

        if response.status_code != 201:
            raise RuntimeError(
                f"Failed to create session: {response.status_code} - {response.text}"
            )

        self._session_id = response.json()["data"]["id"]
        logger.info("Session created: %s", self._session_id)
        return self._session_id

    def reset_session(self) -> str:
        """Throw away the current session and start a new one."""
        self._session_id = None
        return self.create_session()

    def ask(self, query: str) -> str:
        """
        Send a query to the current session and return the agent's answer.

        Creates a session lazily on first call.
        """
        if not self._session_id:
            self.create_session()

        url = f"{self.BASE_URL}/sessions/{self._session_id}/query"
        body = {
            "endpointId": self.endpoint_id,
            "query": query,
            "agentIds": self.agent_ids,
            "responseMode": "sync",
            "modelConfigs": {
                "fulfillmentPrompt": self.fulfillment_prompt,
                "stopSequences": [],
                "temperature": self.temperature,
                "topP": self.top_p,
                "maxTokens": 0,
                "presencePenalty": 0,
                "frequencyPenalty": 0,
            },
        }

        logger.info("Submitting query to session %s", self._session_id)
        # OnDemand calls can be slow when tools (web search, gmail) are invoked.
        response = requests.post(url, json=body, headers=self.headers, timeout=120)

        if response.status_code != 200:
            raise RuntimeError(
                f"Query failed: {response.status_code} - {response.text}"
            )

        payload = response.json()
        answer = payload.get("data", {}).get("answer", "")
        if not answer:
            logger.warning("Empty answer from OnDemand. Full payload: %s",
                           json.dumps(payload)[:500])
            return "I got an empty response from the agent. Try again?"

        return answer