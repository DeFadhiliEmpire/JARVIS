
from ddgs import DDGS


def search_web(query: str, max_results: int = 5):

    try:

        with DDGS(timeout=15) as search:

            results = search.text(
                query,
                max_results=max_results,
                region="us-en",
                safesearch="moderate",
                backend="auto"
            )

        formatted_results = []

        for item in results:

            formatted_results.append({
                "title": item.get("title", ""),
                "url": item.get("href", ""),
                "description": item.get("body", "")
            })

        return formatted_results

    except Exception as error:

        raise RuntimeError(
            f"Internet search failed: {error}"
        )
