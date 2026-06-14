# FitFindr

FitFindr is a multi-tool AI agent that helps users find secondhand clothing and figure out how to wear it. Given a natural language query, the agent searches mock listings, suggests outfits based on the user's wardrobe, and generates a shareable fit card caption.

## Setup

```bash
python -m venv .venv
source .venv/bin/activate          # Mac/Linux
pip install -r requirements.txt
```

Create a `.env` file in the project root:

```
GROQ_API_KEY=your_key_here
```

Run the app:

```bash
python app.py
```

Run tests:

```bash
pytest tests/
```

## Tool Inventory

Function signatures in `tools.py` match this table exactly.

### `search_listings(description, size, max_price)`

| | |
|---|---|
| **Purpose** | Search mock listings by keywords, optional size, and max price |
| **Inputs** | `description` (str) — search keywords; `size` (str \| None) — case-insensitive size filter; `max_price` (float \| None) — inclusive price ceiling |
| **Output** | `list[dict]` — each dict is one listing with fields: `id` (str), `title` (str), `description` (str), `category` (str), `style_tags` (list[str]), `size` (str), `condition` (str), `price` (float), `colors` (list[str]), `brand` (str \| None), `platform` (str). Sorted by relevance, highest first. Returns `[]` when nothing matches. |

### `suggest_outfit(new_item, wardrobe)`

| | |
|---|---|
| **Purpose** | Suggest outfit combinations using the new item and user's wardrobe |
| **Inputs** | `new_item` (dict) — a listing dict (same shape as `search_listings` results); `wardrobe` (dict) — `{"items": [wardrobe_item, ...]}` where each item has `id`, `name`, `category`, `colors`, `style_tags`, `notes` |
| **Output** | `str` — 2–4 paragraphs of outfit suggestions naming wardrobe pieces when available, or general styling advice when `wardrobe["items"]` is empty |

### `create_fit_card(outfit, new_item)`

| | |
|---|---|
| **Purpose** | Generate a casual, shareable social caption for the outfit |
| **Inputs** | `outfit` (str) — text from `suggest_outfit`; `new_item` (dict) — listing dict with at least `title`, `price`, `platform` |
| **Output** | `str` — 2–4 sentence Instagram/TikTok-style caption mentioning item, price, and platform; or an error message string if `outfit` is empty |

## Planning Loop

The agent uses conditional logic in `run_agent()` (`agent.py`). It checks **`session["search_results"]`** after every search — that single check determines whether the rest of the pipeline runs.

| Condition checked | Decision |
|-------------------|----------|
| `len(search_results) == 0` | Set `session["error"]`, return immediately — **do not** call `suggest_outfit` or `create_fit_card` |
| `len(search_results) > 0` | Set `session["selected_item"] = search_results[0]`, then call `suggest_outfit`, then `create_fit_card` |

Steps in order:

1. Parse the user query into `description`, `size`, and `max_price` → `session["parsed"]`.
2. Call `search_listings(parsed...)` → `session["search_results"]`.
3. **Branch:** if empty, set error message and return (see below).
4. Set `session["selected_item"]` to the top match.
5. Call `suggest_outfit(selected_item, wardrobe)` → `session["outfit_suggestion"]`.
6. Call `create_fit_card(outfit_suggestion, selected_item)` → `session["fit_card"]`.
7. Return session.

**When `search_listings` returns no results:** the agent sets `session["error"]` to: *"No listings found for your search. Try raising your max price, removing the size filter, or using broader keywords like 'graphic tee' instead of a specific brand."* It leaves `outfit_suggestion` and `fit_card` as `None`. Verified by `tests/test_agent.py::test_no_results_skips_outfit_and_fit_card` and `python agent.py` (failure path).

## State Management

All state lives in a single `session` dict per interaction:

- `parsed` — extracted search parameters from the query
- `search_results` — full list from `search_listings`
- `selected_item` — top result, passed directly to `suggest_outfit` and `create_fit_card`
- `wardrobe` — user's closet (example or empty)
- `outfit_suggestion` — output of `suggest_outfit`
- `fit_card` — output of `create_fit_card`
- `error` — set only on early termination (no search results)

No values are re-entered by the user between tools. Example from a happy-path run:

```
session["selected_item"]["id"]  →  passed into suggest_outfit as new_item
session["outfit_suggestion"]  →  passed into create_fit_card as outfit
session["selected_item"]        →  same dict passed into create_fit_card as new_item
```

Verified by `tests/test_agent.py::test_state_passes_selected_item_without_reentry`. Run `python agent.py` to print the step-by-step state flow in the terminal (useful for demo narration).

## Error Handling

| Tool | Failure mode | Agent response |
|------|-------------|----------------|
| `search_listings` | No results | Sets `session["error"]` with suggestions to broaden search; returns without calling other tools |
| `suggest_outfit` | Empty wardrobe | Returns general styling advice via LLM (tested with `get_empty_wardrobe()`) |
| `create_fit_card` | Empty outfit string | Returns `"Cannot create a fit card without an outfit suggestion..."` — no exception |

**Example (search):** Query `"designer ballgown size XXS under $5"` returns `[]`. Agent message: *"No listings found for your search. Try raising your max price, removing the size filter, or using broader keywords..."*

**Example (empty wardrobe):** With wardrobe choice "Empty wardrobe (new user)" in the UI, `suggest_outfit` still returns general pairing advice (e.g., "pair with wide-leg trousers and chunky sneakers") rather than crashing.

**Example (fit card):** `create_fit_card("", item)` returns the descriptive error string instead of crashing.

## Interaction Walkthrough

**User query:** "I'm looking for a vintage graphic tee under $30. I mostly wear baggy jeans and chunky sneakers. What's out there and how would I style it?"

**Step 1 — Tool called:**
- Tool: `search_listings`
- Input: `description="vintage graphic tee"`, `size=None`, `max_price=30.0`
- Why: User wants a specific item type with a price cap
- Output: List including "Vintage Band Tee — Faded Grey" ($19, depop)

**Step 2 — Tool called:**
- Tool: `suggest_outfit`
- Input: `new_item` = top search result, `wardrobe` = example wardrobe
- Why: User asked how to style it; wardrobe has baggy jeans and chunky sneakers
- Output: Outfit suggestion pairing the tee with wardrobe pieces

**Step 3 — Tool called:**
- Tool: `create_fit_card`
- Input: outfit string from step 2, same `new_item`
- Why: Produce shareable caption for the full look
- Output: Casual Instagram-style caption

**Final output to user:** Three panels — listing details, outfit idea, fit card caption.

## Spec Reflection

**One way planning.md helped during implementation:**

Writing the planning loop as explicit conditional branches (empty search → early return) made it straightforward to implement `run_agent()` without accidentally calling all three tools unconditionally. The architecture diagram also clarified exactly which session fields each step reads and writes.

**One divergence from your spec, and why:**

The spec mentioned optionally using the LLM for query parsing; I used regex instead for faster, deterministic extraction of price and size. This keeps tests reproducible and avoids an extra API call on every query, while still handling common patterns like "under $30" and "size M".

## AI Usage

**Instance 1 — Tool implementations:** I gave Cursor the Tool 1–3 blocks from `planning.md` (inputs, returns, failure modes) and asked it to implement `search_listings`, `suggest_outfit`, and `create_fit_card` in `tools.py`. I verified keyword scoring and price filtering with pytest, and confirmed `create_fit_card` returns an error string (not an exception) when outfit is empty.

**Instance 2 — Planning loop:** I shared the Architecture diagram and Planning Loop + State Management sections from `planning.md` and asked for `run_agent()` in `agent.py`. I revised the generated code to ensure empty `search_results` triggers early return and that `selected_item` is the exact dict passed into subsequent tools — confirmed by running `python agent.py` for both happy and no-results paths.
