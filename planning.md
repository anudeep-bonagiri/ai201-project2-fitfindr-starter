# FitFindr — planning.md

> Complete this document before writing any implementation code.
> Your spec and agent diagram are what you'll use to direct AI tools (Claude, Copilot, etc.) to generate your implementation — the more specific they are, the more useful the generated code will be.
> Your planning.md will be reviewed as part of your submission.
> Update it before starting any stretch features.

---

## Tools

List every tool your agent will use. For each tool, fill in all four fields.
You must have at least 3 tools. The three required tools are listed — add any additional tools below them.

### Tool 1: search_listings

**What it does:**
Searches the mock listings dataset for secondhand items matching the user's description, optional size, and optional max price. Returns matching listing dicts ranked by keyword relevance.

**Input parameters:**
- `description` (str): Keywords describing what the user wants (e.g., "vintage graphic tee"). Matched against title, description, category, and style_tags.
- `size` (str | None): Size filter; case-insensitive substring match against listing `size` (e.g., "M" matches "S/M"). `None` skips size filtering.
- `max_price` (float | None): Maximum price inclusive. `None` skips price filtering.

**What it returns:**
A `list[dict]` of matching listings, sorted by relevance score (highest first). Each dict contains: `id`, `title`, `description`, `category`, `style_tags`, `size`, `condition`, `price`, `colors`, `brand`, `platform`. Returns `[]` when nothing matches — never raises.

**What happens if it fails or returns nothing:**
The agent sets `session["error"]` to a helpful message suggesting the user broaden their search (raise max price, remove size filter, or try different keywords) and returns early without calling `suggest_outfit` or `create_fit_card`.

---

### Tool 2: suggest_outfit

**What it does:**
Given a specific thrift listing and the user's wardrobe, uses the Groq LLM to suggest 1–2 complete outfit combinations that incorporate the new item with pieces from the wardrobe (or general styling advice if the wardrobe is empty).

**Input parameters:**
- `new_item` (dict): A listing dict from `search_listings` (the item the user is considering buying).
- `wardrobe` (dict): Wardrobe dict with an `items` key — list of wardrobe item dicts (`id`, `name`, `category`, `colors`, `style_tags`, `notes`).

**What it returns:**
A non-empty `str` with outfit suggestions (2–4 paragraphs). Names specific wardrobe pieces when available; otherwise gives general pairing advice (bottoms, shoes, layers) for the new item's style.

**What happens if it fails or returns nothing:**
If `wardrobe["items"]` is empty, the tool still calls the LLM with a prompt for general styling ideas (vibe, item types to pair with, occasion) — it does not crash or return an empty string. The agent stores the result in `session["outfit_suggestion"]` and continues to `create_fit_card`.

---

### Tool 3: create_fit_card

**What it does:**
Uses the Groq LLM to generate a short, casual Instagram/TikTok-style caption for the thrift find and outfit combo — shareable and authentic, not a product listing.

**Input parameters:**
- `outfit` (str): The outfit suggestion string from `suggest_outfit()`.
- `new_item` (dict): The listing dict for the thrifted item (title, price, platform, etc.).

**What it returns:**
A `str` of 2–4 sentences usable as a social caption. Mentions item name, price, and platform naturally. Uses higher LLM temperature so outputs vary across runs.

**What happens if it fails or returns nothing:**
If `outfit` is empty or whitespace-only, returns the error string `"Cannot create a fit card without an outfit suggestion. Please run outfit styling first."` — no exception. The agent stores this in `session["fit_card"]` and may surface it to the user in the fit card panel.

---

### Additional Tools (if any)

None for the required submission.

---

## Planning Loop

**How does your agent decide which tool to call next?**

1. **Initialize** session with `_new_session(query, wardrobe)`.
2. **Parse query** with regex: extract `max_price` (e.g., "under $30"), `size` (e.g., "size M"), and remaining text as `description`. Store in `session["parsed"]`.
3. **Call `search_listings`** with parsed params → `session["search_results"]`.
   - **If `search_results` is empty:** set `session["error"]` to actionable message, **return session** (do not call other tools).
   - **If results exist:** set `session["selected_item"] = search_results[0]` (top match).
4. **Call `suggest_outfit`** with `selected_item` and `wardrobe` → `session["outfit_suggestion"]`.
5. **Call `create_fit_card`** with `outfit_suggestion` and `selected_item` → `session["fit_card"]`.
6. **Return** session.

The loop branches on search results: empty results terminate early; non-empty results flow state (`selected_item` → outfit → fit card) without re-prompting the user.

---

## State Management

**How does information from one tool get passed to the next?**

A single `session` dict is the source of truth for one interaction:

| Field | Set when | Used by |
|-------|----------|---------|
| `parsed` | After query parsing | `search_listings` inputs |
| `search_results` | After search | Selecting `selected_item` |
| `selected_item` | Top search result | `suggest_outfit`, `create_fit_card` |
| `wardrobe` | At init (from UI) | `suggest_outfit` |
| `outfit_suggestion` | After suggest | `create_fit_card` |
| `fit_card` | After fit card | UI output |
| `error` | On early exit | UI error panel |

`selected_item` from step 3 is the exact dict passed into `suggest_outfit` and `create_fit_card` — no re-fetch or hardcoded values.

---

## Error Handling

For each tool, describe the specific failure mode you're handling and what the agent does in response.

| Tool | Failure mode | Agent response |
|------|-------------|----------------|
| search_listings | No results match the query | Sets `session["error"]`: "No listings found for your search. Try raising your max price, removing the size filter, or using broader keywords like 'graphic tee' instead of a specific brand." Returns session with `fit_card` and `outfit_suggestion` as `None`. |
| suggest_outfit | Wardrobe is empty | Tool returns general styling advice via LLM (not wardrobe-specific). Agent continues to `create_fit_card` with that advice. |
| create_fit_card | Outfit input is missing or incomplete | Tool returns error string about missing outfit. Agent stores it in `session["fit_card"]` for display. |

---

## Architecture

```mermaid
flowchart TD
    U[User query] --> PL[Planning Loop]
    PL --> P[Parse query → session.parsed]
    P --> SL[search_listings]
    SL -->|results=[]| ERR[session.error → return early]
    SL -->|results=[item,...]| SI[session.selected_item = results0]
    SI --> SO[suggest_outfit]
    SO --> OS[session.outfit_suggestion]
    OS --> FC[create_fit_card]
    FC --> FIT[session.fit_card]
    FIT --> RET[Return session]
    ERR --> RET
    W[wardrobe] --> SO
```

ASCII equivalent:

```
User query
    │
    ▼
Planning Loop ───────────────────────────────────────────┐
    │                                                    │
    ├─► Parse → session["parsed"]                        │
    │                                                    │
    ├─► search_listings(description, size, max_price)    │
    │       │ results=[]                                 │
    │       ├──► [ERROR] "No listings found..." → return │
    │       │                                            │
    │       │ results=[item, ...]                        │
    │       ▼                                            │
    │   Session: selected_item = results[0]              │
    │       │                                            │
    ├─► suggest_outfit(selected_item, wardrobe)          │
    │       │                                            │
    │   Session: outfit_suggestion = "..."               │
    │       │                                            │
    └─► create_fit_card(outfit_suggestion, selected_item)│
            │                                            │
        Session: fit_card = "..."                        │
            │                                            └─ error path returns here
            ▼
        Return session
```

---

## AI Tool Plan

**Milestone 3 — Individual tool implementations:**

- **Tool:** Cursor (Claude)
- **Input:** Tool 1 block from this planning.md (inputs, return value, failure mode) + `utils/data_loader.py` `load_listings()` signature
- **Expected output:** `search_listings()` implementation with keyword scoring, size/price filters, empty list on no match
- **Verification:** Run `pytest tests/test_tools.py::test_search_*` and manual `python -c` calls with 3 queries (happy path, no results, price filter)

- **Tool:** Cursor (Claude)
- **Input:** Tool 2 block + wardrobe schema + Groq `llama-3.3-70b-versatile` requirement
- **Expected output:** `suggest_outfit()` with empty-wardrobe branch and LLM prompt
- **Verification:** Test with `get_example_wardrobe()` and `get_empty_wardrobe()`; confirm non-empty string both times

- **Tool:** Cursor (Claude)
- **Input:** Tool 3 block + temperature note for variation
- **Expected output:** `create_fit_card()` with empty-outfit guard and caption-style prompt
- **Verification:** Call twice with same inputs (outputs should differ); call with `outfit=""` (error string, no exception)

**Milestone 4 — Planning loop and state management:**

- **Tool:** Cursor (Claude)
- **Input:** Architecture diagram + Planning Loop + State Management sections
- **Expected output:** `run_agent()` in `agent.py` with conditional early return on empty search
- **Verification:** `python agent.py` — happy path prints all three outputs; no-results path prints error only

---

## A Complete Interaction (Step by Step)

Write out what a full user interaction looks like from start to finish — tool call by tool call. Use a specific example query.

**Example user query:** "I'm looking for a vintage graphic tee under $30. I mostly wear baggy jeans and chunky sneakers. What's out there and how would I style it?"

**Step 1:**
Parse query → `description="vintage graphic tee"`, `size=None`, `max_price=30.0`. Call `search_listings("vintage graphic tee", size=None, max_price=30.0)`. Returns e.g. Vintage Band Tee ($19, depop) as top result. Store in `session["search_results"]` and `session["selected_item"]`.

**Step 2:**
Call `suggest_outfit(selected_item, example_wardrobe)`. LLM suggests pairing the band tee with baggy straight-leg jeans and chunky white sneakers from the wardrobe. Store in `session["outfit_suggestion"]`.

**Step 3:**
Call `create_fit_card(outfit_suggestion, selected_item)`. LLM returns a casual caption mentioning the tee, $19, depop, and the outfit vibe. Store in `session["fit_card"]`.

**Final output to user:**
- **Listing panel:** Vintage Band Tee — $19, depop, size L, fair condition
- **Outfit panel:** Styling suggestion with wardrobe pieces named
- **Fit card panel:** Shareable social caption

FitFindr is a multi-tool agent that helps users find secondhand clothing and style it. A user query triggers parsing, then `search_listings`; if nothing matches, the agent stops with guidance. If a match is found, that item flows into `suggest_outfit` (using the user's wardrobe) and then `create_fit_card` for a shareable caption — all via session state, no re-entry.
