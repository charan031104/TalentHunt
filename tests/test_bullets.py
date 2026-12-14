from scout.bullets import bullets, points


def test_dashboard_preserves_names_and_amounts():
    assert points("Top named employers: Example, Inc. (3), Other (2).")[1] == [
        "Example, Inc. (3)", "Other (2)"]
    amount = "Annual USD median 156,000.00; middle 50% 124,550.00–189,000.00."
    assert points(amount)[1] == ["Annual USD median 156,000.00", "middle 50% 124,550.00–189,000.00."]


def test_separate_work_modes_and_skills():
    assert bullets(points("remote: 1/12 (8.3%); hybrid: 0/12 (0.0%)")[1]) == (
        "• remote: 1/12 (8.3%)\n• hybrid: 0/12 (0.0%)")
    assert points("Most requested supported skills: data analytics (3), SQL (1).") == (
        "Most requested supported skills", ["data analytics (3)", "SQL (1)"])
