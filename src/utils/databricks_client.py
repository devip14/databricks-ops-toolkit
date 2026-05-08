"""
Thin wrapper around the Databricks REST API.
Reads credentials from environment variables so nothing is hardcoded.
"""
import os
import time
from typing import Any

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry


class DatabricksClient:
    def __init__(self, host: str | None = None, token: str | None = None):
        self.host = (host or os.environ["DATABRICKS_HOST"]).rstrip("/")
        self.token = token or os.environ["DATABRICKS_TOKEN"]
        self._session = self._build_session()

    def _build_session(self) -> requests.Session:
        session = requests.Session()
        session.headers.update({
            "Authorization": f"Bearer {self.token}",
            "Content-Type": "application/json",
        })
        retry = Retry(
            total=3,
            backoff_factor=1,
            status_forcelist=[429, 500, 502, 503, 504],
        )
        session.mount("https://", HTTPAdapter(max_retries=retry))
        return session

    def get(self, path: str, params: dict | None = None) -> Any:
        resp = self._session.get(f"{self.host}/api/{path}", params=params, timeout=30)
        resp.raise_for_status()
        return resp.json()

    def post(self, path: str, payload: dict) -> Any:
        resp = self._session.post(f"{self.host}/api/{path}", json=payload, timeout=30)
        resp.raise_for_status()
        return resp.json()

    def paginate(self, path: str, result_key: str, params: dict | None = None) -> list[Any]:
        params = params or {}
        results = []
        while True:
            data = self.get(path, params=params)
            results.extend(data.get(result_key, []))
            next_page = data.get("next_page_token")
            if not next_page:
                break
            params["page_token"] = next_page
        return results
