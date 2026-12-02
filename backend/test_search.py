
import httpx

from bs4 import BeautifulSoup

url = "https://html.duckduckgo.com/html/"

params = {
    "q": "React official blog"
}

headers = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/130.0.0.0 Safari/537.36"
    )
}

try:

    response = httpx.get(
        url,
        params=params,
        headers=headers,
        timeout=20,
        follow_redirects=True
    )

    print("\nSTATUS:", response.status_code)
    print("FINAL URL:", response.url)
    print("CONTENT TYPE:", response.headers.get("content-type"))

    soup = BeautifulSoup(
        response.text,
        "html.parser"
    )

    print("\nPAGE TITLE:")
    print(soup.title.get_text(strip=True) if soup.title else "No title")

    print("\nRESULT SELECTORS:")

    print(
        ".result:",
        len(soup.select(".result"))
    )

    print(
        ".result__a:",
        len(soup.select(".result__a"))
    )

    print(
        ".result__snippet:",
        len(soup.select(".result__snippet"))
    )

    print("\nHTML PREVIEW:")
    print(response.text[:2000])

except Exception as error:

    print("ERROR:", repr(error))
