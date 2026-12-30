"""Website content extraction service with SSRF-safe validation & Crawl4AI support."""

from dataclasses import dataclass, field
from typing import List, Optional
from urllib.parse import urljoin

import httpx
from bs4 import BeautifulSoup

from app.config import settings
from app.core.chunking import clean_extracted_text
from app.core.logging import get_logger
from app.core.url_validator import validate_public_url

logger = get_logger(__name__)

_NOISE_TAGS = ["script", "style", "noscript", "nav", "footer", "aside", "svg", "iframe", "form"]


class CrawlError(RuntimeError):
    """Raised when a webpage cannot be validated, fetched, or extracted."""


@dataclass(frozen=True)
class ExtractedPage:
    url: str
    canonical_url: str
    title: str
    description: str
    headings: List[str] = field(default_factory=list)
    content: str = ""
    content_type: str = "webpage"
    extractor: str = "crawl4ai"


def parse_html_to_page(html: str, url: str, extractor: str = "httpx_bs4") -> ExtractedPage:
    """Extract clean title, description, canonical URL, headings, and structured text from HTML."""
    soup = BeautifulSoup(html, "html.parser")

    # Remove navigation, ads, scripts, and repeated chrome
    for tag in soup(_NOISE_TAGS):
        tag.decompose()
    for ad_el in soup.select("[class*='cookie'], [class*='banner'], [class*='advert'], [id*='sidebar']"):
        ad_el.decompose()

    title = (soup.title.string.strip() if soup.title and soup.title.string else "") or url
    desc_tag = soup.find("meta", attrs={"name": "description"}) or soup.find(
        "meta", attrs={"property": "og:description"}
    )
    description = (desc_tag.get("content", "").strip() if desc_tag else "")

    canonical_tag = soup.find("link", attrs={"rel": "canonical"})
    canonical_url = canonical_tag.get("href", "").strip() if canonical_tag else url
    if canonical_url:
        canonical_url = urljoin(url, canonical_url)

    main_root = soup.find("main") or soup.find("article") or soup.body or soup
    headings: List[str] = []
    blocks: List[str] = []

    for el in main_root.find_all(["h1", "h2", "h3", "p", "li"]):
        text = el.get_text(" ", strip=True)
        if not text:
            continue
        if el.name in {"h1", "h2", "h3"}:
            level = int(el.name[1])
            headings.append(text)
            blocks.append(f"{'#' * level} {text}")
        elif el.name == "li":
            blocks.append(f"- {text}")
        else:
            blocks.append(text)

    content = clean_extracted_text("\n\n".join(blocks))
    return ExtractedPage(
        url=url,
        canonical_url=canonical_url or url,
        title=title,
        description=description,
        headings=headings,
        content=content,
        extractor=extractor,
    )


class CrawlerService:
    """Extracts clean structured content from public webpages (single-page; multi-page ready)."""

    def __init__(
        self,
        timeout_seconds: Optional[float] = None,
        max_redirects: Optional[int] = None,
    ) -> None:
        self.timeout_seconds = timeout_seconds or settings.crawl_timeout_seconds
        self.max_redirects = max_redirects or settings.max_crawl_redirects

    async def _fetch_safe_html(self, start_url: str) -> tuple[str, str]:
        """Fetch HTML while revalidating every redirect target against SSRF rules."""
        current_url = validate_public_url(start_url)
        headers = {"User-Agent": "AI-Web-Search-Bot/1.0 (+research-retrieval)"}

        async with httpx.AsyncClient(timeout=self.timeout_seconds, follow_redirects=False) as client:
            for _ in range(self.max_redirects + 1):
                response = await client.get(current_url, headers=headers)
                if response.is_redirect:
                    location = response.headers.get("location")
                    if not location:
                        raise CrawlError("Redirect response missing Location header.")
                    next_url = urljoin(current_url, location)
                    current_url = validate_public_url(next_url)
                    continue
                if response.status_code >= 400:
                    raise CrawlError(f"Website returned HTTP {response.status_code}.")
                content_type = response.headers.get("content-type", "")
                if content_type and "html" not in content_type and "text/" not in content_type:
                    raise CrawlError("Unsupported content type; expected HTML or plain text.")
                return current_url, response.text

        raise CrawlError("Exceeded maximum allowed redirects while fetching URL.")

    async def _try_crawl4ai(self, url: str) -> Optional[ExtractedPage]:
        """Attempt extraction using Crawl4AI (for JS-rendered pages) when installed."""
        try:
            from crawl4ai import AsyncWebCrawler  # type: ignore
        except ImportError:
            return None

        try:
            async with AsyncWebCrawler() as crawler:
                result = await crawler.arun(url=url)
                if not getattr(result, "success", False):
                    return None
                html = getattr(result, "html", "") or ""
                if html:
                    return parse_html_to_page(html, url, extractor="crawl4ai")
                markdown = getattr(result, "markdown", "") or ""
                return ExtractedPage(
                    url=url,
                    canonical_url=url,
                    title=url,
                    description="",
                    headings=[],
                    content=clean_extracted_text(markdown),
                    extractor="crawl4ai",
                )
        except Exception as exc:
            logger.warning("Crawl4AI fallback triggered for %s: %s", url, type(exc).__name__)
            return None

    async def crawl_url(self, url: str) -> ExtractedPage:
        """Validate and extract clean structured content from a single public webpage."""
        try:
            safe_url = validate_public_url(url)
        except ValueError as exc:
            raise CrawlError(str(exc)) from exc

        # Prefer Crawl4AI when installed for JS-rendered pages
        page = await self._try_crawl4ai(safe_url)
        if page and page.content:
            return page

        try:
            final_url, html = await self._fetch_safe_html(safe_url)
        except ValueError as exc:
            raise CrawlError(str(exc)) from exc
        except httpx.TimeoutException as exc:
            raise CrawlError("Website request timed out.") from exc
        except httpx.HTTPError as exc:
            raise CrawlError("Website is inaccessible or failed to respond.") from exc

        extracted = parse_html_to_page(html, final_url, extractor="httpx_bs4")
        if not extracted.content:
            raise CrawlError("No readable text content could be extracted from the webpage.")
        return extracted
