import httpx
import re

CRAWL4AI_URL = "http://crawl4ai:11235"


async def crawl(url: str) -> dict:
    async with httpx.AsyncClient(timeout=60.0) as client:
        resp = await client.post(
            f"{CRAWL4AI_URL}/crawl",
            json={"urls": [url], "priority": 10},
        )
        resp.raise_for_status()
        data = resp.json()

        if not data.get("success") or not data.get("results"):
            raise ValueError("crawl4ai returned no results")

        result = data["results"][0]
        if not result.get("success"):
            raise ValueError(result.get("error_message", "Crawl failed"))

        md = result.get("markdown", {})
        raw = md.get("raw_markdown", "") or result.get("cleaned_html", "")

        # Minimal cleaning: strip markdown formatting, keep all text
        clean = strip_formatting(raw)

        return {
            "title": result.get("metadata", {}).get("title", ""),
            "content": clean[:25000] if clean else "",
        }


def strip_formatting(text: str) -> str:
    text = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", text)
    text = re.sub(r"!\[([^\]]*)\]\([^)]*\)", "", text)
    text = re.sub(r"\*\*([^*]+)\*\*", r"\1", text)
    text = re.sub(r"\*([^*]+)\*", r"\1", text)
    text = re.sub(r"__([^_]+)__", r"\1", text)
    text = re.sub(r"_([^_]+)_", r"\1", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text
