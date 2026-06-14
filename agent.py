"""
agent.py

The FitFindr planning loop. Orchestrates the three tools in response to a
natural language user query, passing state between them via a session dict.

Complete tools.py and test each tool in isolation before implementing this file.

Usage (once implemented):
    from agent import run_agent
    from utils.data_loader import get_example_wardrobe

    result = run_agent(
        query="vintage graphic tee under $30, size M",
        wardrobe=get_example_wardrobe(),
    )
    print(result["fit_card"])
    print(result["error"])   # None on success
"""

import re

from tools import search_listings, suggest_outfit, create_fit_card


# ── session state ─────────────────────────────────────────────────────────────

def _new_session(query: str, wardrobe: dict) -> dict:
    """
    Initialize and return a fresh session dict for one user interaction.

    The session dict is the single source of truth for everything that happens
    during a run — it stores the original query, parsed parameters, tool results,
    and any error that caused early termination.

    You may add fields to this dict as needed for your implementation.
    """
    return {
        "query": query,
        "parsed": {},
        "search_results": [],
        "selected_item": None,
        "wardrobe": wardrobe,
        "outfit_suggestion": None,
        "fit_card": None,
        "error": None,
    }


def _parse_query(query: str) -> dict:
    """Extract description, size, and max_price from a natural language query."""
    working = query.strip()
    max_price = None
    size = None

    price_patterns = [
        r"(?:under|below|max(?:imum)?|less than)\s*\$?\s*(\d+(?:\.\d+)?)",
        r"\$\s*(\d+(?:\.\d+)?)\s*(?:or less|max)?",
    ]
    for pattern in price_patterns:
        match = re.search(pattern, working, flags=re.IGNORECASE)
        if match:
            max_price = float(match.group(1))
            working = re.sub(pattern, " ", working, count=1, flags=re.IGNORECASE)
            break

    size_patterns = [
        r"\bsize\s+([A-Za-z0-9./\s-]+?)(?=\s+(?:under|below|max|for|and|with|what|how)|$)",
        r"\bin\s+size\s+([A-Za-z0-9./\s-]+?)(?=\s+(?:under|below|max|for|and|with|what|how)|$)",
        r"\bsize\s+([A-Za-z0-9./-]+)\b",
    ]
    for pattern in size_patterns:
        match = re.search(pattern, working, flags=re.IGNORECASE)
        if match:
            size = match.group(1).strip()
            working = re.sub(pattern, " ", working, count=1, flags=re.IGNORECASE)
            break

    # Remove common filler phrases
    filler = [
        r"\bwhat(?:'s| is) out there\b",
        r"\bhow (?:would|should|could) i style (?:it|this)\??",
        r"\bi(?:'m| am) looking for\b",
        r"\bfind me\b",
        r"\bshow me\b",
    ]
    for pattern in filler:
        working = re.sub(pattern, " ", working, flags=re.IGNORECASE)

    description = re.sub(r"\s+", " ", working).strip(" .,?")
    if not description:
        description = query.strip()

    return {
        "description": description,
        "size": size,
        "max_price": max_price,
    }


# ── planning loop ─────────────────────────────────────────────────────────────

def run_agent(query: str, wardrobe: dict) -> dict:
    """
    Main agent entry point. Runs the FitFindr planning loop for a single
    user interaction and returns the completed session dict.

    Args:
        query:    Natural language user request
                  (e.g., "vintage graphic tee under $30, size M")
        wardrobe: User's wardrobe dict — use get_example_wardrobe() or
                  get_empty_wardrobe() from utils/data_loader.py

    Returns:
        The session dict after the interaction completes. Check session["error"]
        first — if it is not None, the interaction ended early and the other
        output fields (outfit_suggestion, fit_card) will be None.
    """
    session = _new_session(query, wardrobe)

    parsed = _parse_query(query)
    session["parsed"] = parsed

    search_results = search_listings(
        description=parsed["description"],
        size=parsed.get("size"),
        max_price=parsed.get("max_price"),
    )
    session["search_results"] = search_results

    if not search_results:
        session["error"] = (
            "No listings found for your search. Try raising your max price, "
            "removing the size filter, or using broader keywords like "
            "'graphic tee' instead of a specific brand."
        )
        return session

    session["selected_item"] = search_results[0]

    session["outfit_suggestion"] = suggest_outfit(
        session["selected_item"],
        session["wardrobe"],
    )

    session["fit_card"] = create_fit_card(
        session["outfit_suggestion"],
        session["selected_item"],
    )

    return session


# ── CLI test ──────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    from utils.data_loader import get_example_wardrobe

    def _print_state_flow(label: str, session: dict) -> None:
        print(f"=== {label} ===\n")
        if session["error"]:
            print(f"ERROR (early exit): {session['error']}")
            print(f"  search_results: {len(session['search_results'])} items")
            print(f"  suggest_outfit called: no")
            print(f"  create_fit_card called: no")
            return

        item = session["selected_item"]
        print("Step 1 — search_listings")
        print(f"  → selected_item: {item['title']} (id={item['id']})")
        print("Step 2 — suggest_outfit(selected_item, wardrobe)")
        print(f"  → same item id passed in: {item['id']}")
        print(f"  → outfit_suggestion: {session['outfit_suggestion'][:80]}...")
        print("Step 3 — create_fit_card(outfit_suggestion, selected_item)")
        print(f"  → same item id passed in: {item['id']}")
        print(f"  → fit_card: {session['fit_card'][:80]}...")

    session = run_agent(
        query="looking for a vintage graphic tee under $30",
        wardrobe=get_example_wardrobe(),
    )
    _print_state_flow("Happy path — all 3 tools", session)

    print("\n")
    session2 = run_agent(
        query="designer ballgown size XXS under $5",
        wardrobe=get_example_wardrobe(),
    )
    _print_state_flow("Failure path — search returns nothing", session2)
