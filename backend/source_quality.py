
import re
from urllib.parse import urlparse, urlunparse


VERY_HIGH_TRUST = {
    "react.dev",
}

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

LOW_TRUST = {
    "reddit.com",
    "x.com",
    "twitter.com",
    "facebook.com",
    "threads.net",
    "linkedin.com",
}

STOP_WORDS = {
    "what", "when", "where", "which", "who", "why", "how",
    "the", "and", "for", "with", "from", "about", "into",
    "latest", "developments", "research", "explain", "show",
    "give", "tell", "overview", "information", "guide",
    "new", "news", "best"
}


def get_domain(url: str) -> str:
    try:
        domain = urlparse(url).hostname

        if not domain:
            return ""

        return domain.lower().removeprefix("www.")

    except (ValueError, AttributeError):
        return ""



def normalize_url(url: str) -> str:
    """Normalize URLs and consolidate localized React subdomains."""

    try:
        parsed = urlparse(url)

        if parsed.scheme not in ("http", "https") or not parsed.hostname:
            return ""

        hostname = parsed.hostname.lower().removeprefix("www.")

        # Consolidate React language/version subdomains.
        if hostname.endswith(".react.dev"):
            hostname = "react.dev"

        path = parsed.path.rstrip("/") or "/"

        # Ignore query strings and fragments for deduplication.
        return urlunparse((
            "https",
            hostname,
            path,
            "",
            "",
            ""
        ))

    except (ValueError, AttributeError):
        return ""




def classify_source(url: str, query: str = "") -> dict:

    domain = get_domain(url)

    if not domain:
        return {
            "trust_level": "low",
            "trust_rank": 0,
            "reason": "Invalid or missing URL"
        }

    is_react_research = any(
        term in query.lower()
        for term in ["react", "react.js", "reactjs"]
    )

    # Official React domain and its subdomains.
    # Examples: react.dev, 18.react.dev, tr.react.dev
    is_official_react_domain = (
        domain == "react.dev"
        or domain.endswith(".react.dev")
    )

    if is_react_research and is_official_react_domain:
        return {
            "trust_level": "very_high",
            "trust_rank": 3,
            "reason": "Official React website or documentation subdomain"
        }

    # Only the actual React repository is classified as official.
    path = urlparse(url).path.rstrip("/")

    if (
        is_react_research
        and domain == "github.com"
        and (
            path == "/facebook/react"
            or path.startswith("/facebook/react/")
        )
    ):
        return {
            "trust_level": "very_high",
            "trust_rank": 3,
            "reason": "Official React GitHub repository"
        }

    if domain in LOW_TRUST or any(
        domain.endswith("." + social_domain)
        for social_domain in LOW_TRUST
    ):
        return {
            "trust_level": "low",
            "trust_rank": 0,
            "reason": "Social media or user-generated content"
        }

    if domain in HIGH_TRUST or any(
        domain.endswith("." + trusted_domain)
        for trusted_domain in HIGH_TRUST
    ):
        return {
            "trust_level": "high",
            "trust_rank": 2,
            "reason": "Recognized technical publication or documentation"
        }

    return {
        "trust_level": "supporting",
        "trust_rank": 1,
        "reason": "Unverified source; requires additional corroboration"
    }



def assess_content_relevance(
    query: str,
    title: str,
    content: str
) -> dict:
    """
    Lightweight keyword-overlap check.

    This is a relevance signal, NOT proof that claims are true.
    """

    query_terms = {
        word.lower()
        for word in re.findall(r"[a-zA-Z0-9]+", query)
        if len(word) > 2 and word.lower() not in STOP_WORDS
    }

    if not query_terms:
        return {
            "relevance_score": 0,
            "relevance_status": "needs_manual_review"
        }

    page_text = f"{title} {content[:12000]}".lower()

    matched_terms = [
        term for term in query_terms
        if term in page_text
    ]

    score = len(matched_terms) / len(query_terms)

    return {
        "relevance_score": round(score, 2),
        "matched_terms": matched_terms,
        "relevance_status": (
            "likely_relevant"
            if score >= 0.25
            else "needs_manual_review"
        )
    }


def rank_sources(results: list, query: str) -> list:

    classified = []
    seen_urls = set()

    for result in results:

        url = result.get("url", "")
        normalized = normalize_url(url)

        if not normalized or normalized in seen_urls:
            continue

        seen_urls.add(normalized)

        classification = classify_source(url, query)

        classified.append({
            **result,
            **classification,
            "normalized_url": normalized
        })

    # Credibility first; search relevance second.
    classified.sort(
        key=lambda item: (
            item["trust_rank"],
            item.get("score", 0)
        ),
        reverse=True
    )

    return classified


def select_diverse_sources(results: list, max_sources: int = 5) -> list:
    """Select high-quality sources while avoiding domain concentration."""

    selected = []
    domain_counts = {}

    for result in results:
        domain = get_domain(result.get("url", ""))

        if not domain:
            continue

        # Limit repeated sources from the same domain.
        if domain.endswith(".react.dev"):
            domain = "react.dev"

        if domain_counts.get(domain, 0) >= 3:
            continue

        selected.append(result)
        domain_counts[domain] = domain_counts.get(domain, 0) + 1

        if len(selected) >= max_sources:
            break

    return selected
