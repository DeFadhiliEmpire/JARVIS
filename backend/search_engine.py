
import os
import httpx

from dotenv import load_dotenv

load_dotenv()

TAVILY_URL = "https://api.tavily.com/search"


def search_web(query: str, max_results: int = 5):

    api_key = os.getenv("TAVILY_API_KEY")

    if not api_key:
        raise RuntimeError(
            "TAVILY_API_KEY is missing from .env"
        )

    try:

        response = httpx.post(
            TAVILY_URL,
            headers={
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json"
            },
            json={
                "query": query,
                "search_depth": "basic",
                "topic": "general",
                "max_results": min(max_results, 5),
                "include_answer": False,
                "include_raw_content": False
            },
            timeout=30
        )

        if response.status_code == 401:
            raise RuntimeError(
                "Invalid Tavily API key."
            )

        if response.status_code == 429:
            raise RuntimeError(
                "Tavily rate limit or free credits exceeded."
            )

        response.raise_for_status()

        data = response.json()

        formatted_results = []

        for item in data.get("results", []):

            formatted_results.append({
                "title": item.get("title", ""),
                "url": item.get("url", ""),
                "description": item.get("content", ""),
                "score": item.get("score", 0)
            })

        return formatted_results

    except httpx.HTTPError as error:

        raise RuntimeError(
            f"Tavily search failed: {error}"
        )

