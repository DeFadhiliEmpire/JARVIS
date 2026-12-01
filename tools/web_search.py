
from ddgs import DDGS

def search_web(query):

    try:
        results = DDGS().text(
            query,
            max_results=5
        )

        return [
            {
                "title": item.get("title"),
                "url": item.get("href"),
                "description": item.get("body")
            }
            for item in results
        ]

    except Exception as error:
        return {
            "error": str(error)
        }
