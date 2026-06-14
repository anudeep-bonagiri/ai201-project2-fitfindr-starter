from unittest.mock import patch

from agent import run_agent
from utils.data_loader import get_example_wardrobe


def test_happy_path_calls_all_three_tools_in_sequence():
    """All 3 tools run; session holds outputs from each step."""
    with (
        patch("agent.suggest_outfit", return_value="Pair with baggy jeans.") as mock_suggest,
        patch("agent.create_fit_card", return_value="thrifted this tee 🖤") as mock_card,
    ):
        session = run_agent(
            "vintage graphic tee under $30",
            get_example_wardrobe(),
        )

    assert session["error"] is None
    assert session["search_results"]
    assert session["selected_item"] is session["search_results"][0]
    assert session["outfit_suggestion"] == "Pair with baggy jeans."
    assert session["fit_card"] == "thrifted this tee 🖤"

    mock_suggest.assert_called_once_with(
        session["selected_item"],
        session["wardrobe"],
    )
    mock_card.assert_called_once_with(
        "Pair with baggy jeans.",
        session["selected_item"],
    )


def test_state_passes_selected_item_without_reentry():
    """search_listings result is the same object passed to later tools."""
    captured = {}

    def capture_suggest(new_item, wardrobe):
        captured["suggest_item_id"] = new_item["id"]
        return "outfit text"

    def capture_card(outfit, new_item):
        captured["card_item_id"] = new_item["id"]
        captured["card_outfit"] = outfit
        return "fit card text"

    with (
        patch("agent.suggest_outfit", side_effect=capture_suggest),
        patch("agent.create_fit_card", side_effect=capture_card),
    ):
        session = run_agent("vintage graphic tee under $30", get_example_wardrobe())

    selected_id = session["selected_item"]["id"]
    assert captured["suggest_item_id"] == selected_id
    assert captured["card_item_id"] == selected_id
    assert captured["card_outfit"] == session["outfit_suggestion"]


def test_no_results_skips_outfit_and_fit_card():
    """Planning loop branches: empty search stops before suggest_outfit."""
    with (
        patch("agent.suggest_outfit") as mock_suggest,
        patch("agent.create_fit_card") as mock_card,
    ):
        session = run_agent(
            "designer ballgown size XXS under $5",
            get_example_wardrobe(),
        )

    assert session["search_results"] == []
    assert session["error"] is not None
    assert "Try raising your max price" in session["error"]
    assert session["outfit_suggestion"] is None
    assert session["fit_card"] is None
    mock_suggest.assert_not_called()
    mock_card.assert_not_called()
