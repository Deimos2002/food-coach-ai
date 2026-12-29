"""Prompt contract (v9: v8 with fibre, saturated fat and French limits; a dietitian's note built on computed stats, "intake" allowed)."""

from app.coach import service


def test_prompt_version_is_v9_and_file_loads():
    assert service.PROMPT_VERSION == "v9"
    assert service.PROMPT_PATH.name == "v9.md"
    assert service.load_prompt()


def test_prompt_wording_rules_and_neutral_examples():
    text = service.load_prompt()
    assert '"your recorded sugars"' in text and '"recommend"' in text
    for brand in ("Red Bull", "Coca", "Nutella", "Pepsi"):
        assert brand not in text, brand


def test_prompt_no_longer_bans_intake():
    # Review finding: "intake" is ordinary nutrition vocabulary.
    assert "intake" not in service.load_prompt().lower()


def test_prompt_uses_computed_stats_and_targets():
    text = service.load_prompt()
    for key in ("stats", "when", "highest_day", "target_days", "share_pct",
                "saving_per_week", "targets"):
        assert f"`{key}`" in text or f"`stats.{key}`" in text, key
