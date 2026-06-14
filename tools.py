"""
tools.py

The three required FitFindr tools. Each tool is a standalone function that
can be called and tested independently before being wired into the agent loop.

Complete and test each tool before moving to agent.py.

Tools:
    search_listings(description, size, max_price)  → list[dict]
    suggest_outfit(new_item, wardrobe)              → str
    create_fit_card(outfit, new_item)               → str
"""

import os
import re

from dotenv import load_dotenv
from groq import Groq

from utils.data_loader import load_listings

load_dotenv()

LLM_MODEL = "llama-3.3-70b-versatile"


# ── Groq client ───────────────────────────────────────────────────────────────

def _get_groq_client():
    """Initialize and return a Groq client using GROQ_API_KEY from .env."""
    api_key = os.environ.get("GROQ_API_KEY")
    if not api_key:
        raise ValueError(
            "GROQ_API_KEY not set. Add it to a .env file in the project root."
        )
    return Groq(api_key=api_key)


def _call_llm(prompt: str, temperature: float = 0.7) -> str:
    """Send a single user prompt to Groq and return the assistant text."""
    client = _get_groq_client()
    response = client.chat.completions.create(
        model=LLM_MODEL,
        messages=[{"role": "user", "content": prompt}],
        temperature=temperature,
        max_tokens=512,
    )
    return response.choices[0].message.content.strip()


def _normalize_text(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", text.lower()).strip()


def _listing_search_text(listing: dict) -> str:
    tags = " ".join(listing.get("style_tags", []))
    brand = listing.get("brand") or ""
    return " ".join(
        [
            listing.get("title", ""),
            listing.get("description", ""),
            listing.get("category", ""),
            tags,
            brand,
        ]
    )


def _score_listing(listing: dict, keywords: list[str]) -> int:
    haystack = _normalize_text(_listing_search_text(listing))
    score = 0
    for keyword in keywords:
        if keyword in haystack:
            score += 1
    return score


def _size_matches(listing_size: str, requested_size: str) -> bool:
    return requested_size.lower() in listing_size.lower()


# ── Tool 1: search_listings ───────────────────────────────────────────────────

def search_listings(
    description: str,
    size: str | None = None,
    max_price: float | None = None,
) -> list[dict]:
    """
    Search the mock listings dataset for items matching the description,
    optional size, and optional price ceiling.

    Args:
        description: Keywords describing what the user is looking for
                     (e.g., "vintage graphic tee").
        size:        Size string to filter by, or None to skip size filtering.
                     Matching is case-insensitive (e.g., "M" matches "S/M").
        max_price:   Maximum price (inclusive), or None to skip price filtering.

    Returns:
        A list of matching listing dicts, sorted by relevance (best match first).
        Returns an empty list if nothing matches — does NOT raise an exception.

    Each listing dict has the following fields:
        id, title, description, category, style_tags (list), size,
        condition, price (float), colors (list), brand, platform
    """
    listings = load_listings()
    keywords = [word for word in _normalize_text(description).split() if word]

    if not keywords:
        return []

    filtered: list[tuple[int, dict]] = []
    for listing in listings:
        if max_price is not None and listing["price"] > max_price:
            continue
        if size and not _size_matches(listing["size"], size):
            continue

        score = _score_listing(listing, keywords)
        if score > 0:
            filtered.append((score, listing))

    filtered.sort(key=lambda pair: (-pair[0], pair[1]["price"]))
    return [listing for _, listing in filtered]


# ── Tool 2: suggest_outfit ────────────────────────────────────────────────────

def suggest_outfit(new_item: dict, wardrobe: dict) -> str:
    """
    Given a thrifted item and the user's wardrobe, suggest 1–2 complete outfits.

    Args:
        new_item: A listing dict (the item the user is considering buying).
        wardrobe: A wardrobe dict with an 'items' key containing a list of
                  wardrobe item dicts. May be empty — handle this gracefully.

    Returns:
        A non-empty string with outfit suggestions.
        If the wardrobe is empty, offer general styling advice for the item
        rather than raising an exception or returning an empty string.
    """
    items = wardrobe.get("items", [])
    item_summary = (
        f"Title: {new_item.get('title')}\n"
        f"Description: {new_item.get('description')}\n"
        f"Style tags: {', '.join(new_item.get('style_tags', []))}\n"
        f"Colors: {', '.join(new_item.get('colors', []))}\n"
        f"Category: {new_item.get('category')}"
    )

    if not items:
        prompt = f"""You are a personal stylist helping someone thrift shop.

They are considering this item:
{item_summary}

Their wardrobe is empty — they are a new user with no saved pieces yet.

Suggest 1-2 complete outfit directions for this item. Name general item types
(baggy jeans, chunky sneakers, etc.) rather than specific owned pieces.
Keep it practical, specific, and encouraging. 2-4 short paragraphs."""
    else:
        wardrobe_lines = []
        for piece in items:
            notes = piece.get("notes") or ""
            note_text = f" ({notes})" if notes else ""
            wardrobe_lines.append(
                f"- {piece['name']} [{piece['category']}] "
                f"colors: {', '.join(piece.get('colors', []))}"
                f"{note_text}"
            )
        wardrobe_text = "\n".join(wardrobe_lines)

        prompt = f"""You are a personal stylist helping someone thrift shop.

They are considering this item:
{item_summary}

Their current wardrobe:
{wardrobe_text}

Suggest 1-2 complete outfits using the new item plus specific pieces from
their wardrobe (name the wardrobe items). Include styling tips like tucking,
layering, or shoe choice. 2-4 short paragraphs."""

    return _call_llm(prompt, temperature=0.7)


# ── Tool 3: create_fit_card ───────────────────────────────────────────────────

def create_fit_card(outfit: str, new_item: dict) -> str:
    """
    Generate a short, shareable outfit caption for the thrifted find.

    Args:
        outfit:   The outfit suggestion string from suggest_outfit().
        new_item: The listing dict for the thrifted item.

    Returns:
        A 2–4 sentence string usable as an Instagram/TikTok caption.
        If outfit is empty or missing, return a descriptive error message
        string — do NOT raise an exception.
    """
    if not outfit or not outfit.strip():
        return (
            "Cannot create a fit card without an outfit suggestion. "
            "Please run outfit styling first."
        )

    title = new_item.get("title", "this find")
    price = new_item.get("price", "?")
    platform = new_item.get("platform", "depop")

    prompt = f"""Write a casual Instagram/TikTok outfit caption (2-4 sentences).

Thrifted item: {title}
Price: ${price}
Platform: {platform}

Outfit styling:
{outfit}

Rules:
- Sound like a real person posting an OOTD, not a product description
- Mention the item, price, and platform naturally (once each)
- Capture the vibe in specific terms
- Use a relaxed, authentic tone (light emoji ok)
- Do not use bullet points"""

    return _call_llm(prompt, temperature=0.95)
