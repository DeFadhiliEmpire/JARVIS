
from urllib.parse import urlparse


# Domains that are authoritative for React.
# GitHub is official here only for the React repository.
VERY_HIGH_TRUST = {
    "react.dev",
    "github.com",
}

# Reputable technical publications and documentation.
HIGH_TRUST = {
    "developer.mozilla.org",
    "web.dev",
    "infoq.com",
    "smashingmagazine.com",
    "martinfowler.com",
    "engineering.fb.com",
    "vercel.com",
    "typescriptlang.org",
}

# Platforms where content quality varies significantly.
LOW_TRUST = {
    "reddit.com",
    "x.com",
    "twitter.com",
    "facebook.com",
    "threads.net",
    "linkedin.com",
}

TRUST_LEVELS = {
    "very_high": 3,
    "high": 2,
    "supporting": 1,
    "low": 0,
}


def get_domain(url: str) -> str:
    """Extract and normalize the hostname."""

    try:
        domain = urlparse(url).hostname

        if not domain:
            return ""

        return domain.lower().removeprefix("www.")

    except (ValueError, AttributeError):
        return ""


def classify_source(url: str, query: str = "") -> dict:
    """
    Classify a source by its domain and research topic.

    Search relevance is deliberately not used as
    a measure of credibility.
    """

    domain = get_domain(url)

    if not domain:
        return {
            "trust_level": "low",
            "trust_rank": 0,
            "reason": "Invalid or missing domain"
        }

    query_lower = query.lower()

    is_react_research = any(
        term in query_lower
        for term in [
            "react",
            "react.js",
            "reactjs"
        ]
    )

    # React official documentation.
    if is_react_research and domain == "react.dev":
        return {
            "trust_level": "very_high",
            "trust_rank": 3,
            "reason": "Official React documentation"
        }

    # Only the actual React repository receives
    # official GitHub classification.
    if (
        is_react_research
        and domain == "github.com"
        and urlparse(url).path.startswith("/facebook/react")
    ):
        return {
            "trust_level": "very_high",
            "trust_rank": 3,
            "reason": "Official React GitHub repository"
        }

    if domain in LOW_TRUST:
        return {
            "trust_level": "low",
            "trust_rank": 0,
            "reason": "Social media or user-generated content"
        }

    if domain in HIGH_TRUST:
        return {
            "trust_level": "high",
            "trust_rank": 2,
            "reason": "Recognized technical publication or documentation"
        }

    # Unknown sources are supporting evidence,
    # not automatically trustworthy or false.
    return {
        "trust_level": "supporting",
        "trust_rank": 1,
        "reason": "Source requires additional verification"
    }


def rank_sources(results: list, query: str) -> list:
    """
    Rank sources by credibility first,
    then search relevance.
    """

    classified = []

    for result in results:

        url = result.get("url", "")

        classification = classify_source(url, query)

        classified.append({
            **result,
            **classification
        })

    # Credibility comes before search relevance.
    classified.sort(
        key=lambda item: (
            item["trust_rank"],
            item.get("score", 0)
        ),
        reverse=True
    )

    return classified
