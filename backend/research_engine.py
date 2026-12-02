
import httpx
import socket
import ipaddress

from urllib.parse import urlsplit, urljoin
from bs4 import BeautifulSoup


MAX_PAGE_SIZE = 1_000_000
MAX_REDIRECTS = 3

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 "
        "(Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 "
        "(KHTML, like Gecko) "
        "Chrome/130.0.0.0 Safari/537.36"
    )
}


def validate_public_url(url):

    try:

        parsed = urlsplit(url)

        if parsed.scheme not in ("http", "https"):
            return False

        if not parsed.hostname:
            return False

        if parsed.username or parsed.password:
            return False

        hostname = parsed.hostname.lower()

        if (
            hostname == "localhost"
            or hostname.endswith(".localhost")
            or hostname.endswith(".local")
        ):
            return False

        # Reject private or non-public IP addresses.
        try:
            address = ipaddress.ip_address(hostname)

            if not address.is_global:
                return False

        except ValueError:

            # Resolve domain and check its IP addresses.
            addresses = socket.getaddrinfo(
                hostname,
                parsed.port or (
                    443 if parsed.scheme == "https" else 80
                ),
                type=socket.SOCK_STREAM
            )

            for address_info in addresses:

                ip = ipaddress.ip_address(
                    address_info[4][0]
                )

                if not ip.is_global:
                    return False

        return True

    except Exception:
        return False


def extract_text(html):

    soup = BeautifulSoup(
        html,
        "html.parser"
    )

    # Remove irrelevant HTML elements.
    for element in soup([
        "script",
        "style",
        "nav",
        "footer",
        "header",
        "aside",
        "form",
        "noscript"
    ]):

        element.decompose()

    title = ""

    if soup.title:
        title = soup.title.get_text(
            strip=True
        )

    main_content = (
        soup.find("main")
        or soup.find("article")
        or soup.body
        or soup
    )

    text = main_content.get_text(
        separator=" ",
        strip=True
    )

    return {
        "title": title,
        "content": text[:8000]
    }


def fetch_webpage(url):

    current_url = url

    timeout = httpx.Timeout(12.0)

    try:

        with httpx.Client(
            timeout=timeout,
            headers=HEADERS,
            follow_redirects=False
        ) as client:

            for _ in range(MAX_REDIRECTS + 1):

                if not validate_public_url(current_url):
                    return None

                with client.stream(
                    "GET",
                    current_url
                ) as response:

                    # Handle redirects manually.
                    if response.status_code in (
                        301, 302, 303, 307, 308
                    ):

                        location = response.headers.get(
                            "location"
                        )

                        if not location:
                            return None

                        current_url = urljoin(
                            str(response.url),
                            location
                        )

                        continue

                    response.raise_for_status()

                    content_type = response.headers.get(
                        "content-type", ""
                    ).lower()

                    if "text/html" not in content_type:
                        return None

                    content_length = response.headers.get(
                        "content-length"
                    )

                    if (
                        content_length
                        and int(content_length) > MAX_PAGE_SIZE
                    ):
                        return None

                    chunks = []
                    total_size = 0

                    for chunk in response.iter_bytes():

                        total_size += len(chunk)

                        if total_size > MAX_PAGE_SIZE:
                            return None

                        chunks.append(chunk)

                    html = b"".join(chunks).decode(
                        response.encoding or "utf-8",
                        errors="replace"
                    )

                    extracted = extract_text(html)

                    return {
                        "url": str(response.url),
                        "title": extracted["title"],
                        "content": extracted["content"]
                    }

            return None

    except Exception as error:

        print(f"Page retrieval failed: {error}")

        return None
