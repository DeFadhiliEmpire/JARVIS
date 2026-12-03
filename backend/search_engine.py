
import os
import httpx

from dotenv import load_dotenv

load_dotenv()

TAVILY_URL = "https://api.tavily.com/search"


def search_web(
    query: str,
    max_results: int = 5,
    include_domains: list[str] | None = None
):
    api_key = os.getenv("TAVILY_API_KEY")

    if not api_key:
        raise RuntimeError("TAVILY_API_KEY is missing from .env")

    payload = {
        "query": query,
        "search_depth": "basic",
        "topic": "general",
        "max_results": min(max_results, 10),
        "include_answer": False,
        "include_raw_content": False
    }

    if include_domains:
        payload["include_domains"] = include_domains

    try:
        response = httpx.post(
            TAVILY_URL,
            headers={
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json"
            },
            json=payload,
            timeout=30
        )

        if response.status_code == 401:
            raise RuntimeError("Invalid Tavily API key.")

        if response.status_code in (429, 432, 433):
            raise RuntimeError(
                "Tavily rate limit or account usage limit reached."
            )

        response.raise_for_status()

        data = response.json()

        return [
            {
                "title": item.get("title", ""),
                "url": item.get("url", ""),
                "description": item.get("content", ""),
                "score": item.get("score", 0),
                "published_date": item.get("published_date")
            }
            for item in data.get("results", [])
        ]

    except httpx.HTTPError as error:
        raise RuntimeError(f"Tavily search failed: {error}") from error
