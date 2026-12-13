from pathlib import Path
from scout.dashboard import dashboard_data, safe_url
from scout.models import Brief

ROOT=Path(__file__).resolve().parents[1]

def test_fixture_metrics_reconcile():
    for folder in ['clear_fixture','ambiguous_fixture']:
        b=Brief.model_validate_json((ROOT/'samples'/folder/'brief.json').read_text())
        d=dashboard_data(b)
        assert len(b.evidence)==b.run_notes['postings_analysed']
        assert len(d['salaries'])==b.recommendations.salary.count
        assert all(count<=len(b.evidence) for _,count in d['skills'])
        assert d['disclosed']<=len(b.evidence)

def test_link_filter():
    assert safe_url('https://example.com/job')=='https://example.com/job'
    for link in ['javascript:alert(1)','http://example.com','https://user:pass@example.com','file:///etc/passwd','https://','https://[bad']:
        assert safe_url(link) is None
