from app.search.hybrid import rrf, to_or_tsquery


def test_or_tsquery_prefix_and_dedupe():
    assert to_or_tsquery("강남 매출, 강남!") == "'강남':* | '매출':*"
    assert to_or_tsquery("  ?? ") is None


def test_rrf_prefers_items_ranked_in_both():
    fused = rrf([[1, 2, 3], [3, 1, 9]])
    assert [i for i, _ in fused][:2] == [1, 3]
    assert rrf([]) == []


def test_dedupe_prefers_team_copy_and_keeps_order():
    from app.search.hybrid import dedupe
    rows = [
        {"file_id": "p1", "sha256": "s", "locator": "슬라이드 1", "private_to": "user_a"},
        {"file_id": "x", "sha256": "other", "locator": "슬라이드 1", "private_to": None},
        {"file_id": "t1", "sha256": "s", "locator": "슬라이드 1", "private_to": None},
        {"file_id": "p1", "sha256": "s", "locator": "슬라이드 2", "private_to": "user_a"},
    ]
    assert [r["file_id"] for r in dedupe(rows)] == ["t1", "x", "p1"]
