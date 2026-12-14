from pathlib import Path

from scout.analysis import markdown
from scout.models import Brief


def test_markdown_export():
    sample = Path(__file__).resolve().parents[1] / "samples/ambiguous_live/brief.json"
    brief = Brief.model_validate_json(sample.read_bytes())
    brief.summary[0] = "C# and C++ (.NET) at 32.7%."
    brief.evidence[0]["url"] = "https://example.org/job?id=a_b&x=2"
    brief.evidence[1]["url"] = "javascript:alert(1)"
    text = markdown(brief)
    assert brief.summary[0] in text
    assert "[View posting](<https://example.org/job?id=a_b&x=2>)" in text
    assert "javascript:" not in text
    assert "- Search titles:" in text and "- Answer:" in text
    assert "{'titles':" not in text and "{'questions':" not in text
