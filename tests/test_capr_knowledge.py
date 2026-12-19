import subprocess
import sys
from pathlib import Path

import pytest

from study_agent_mcp.tools.phenotype_make_computable import (
    _capr_knowledge_catalog,
    _fetch_capr_knowledge,
    _load_bundle,
    _load_capr_knowledge,
)

ROOT = Path(__file__).resolve().parents[1]


def test_catalog_contains_bounded_mapped_sections_without_content():
    data = _load_capr_knowledge()
    catalog = _capr_knowledge_catalog()
    sections = [s for doc in data['documents'] for s in doc['sections']]
    assert {d['id'] for d in data['documents']} == {'reference', 'skill'}
    assert len({s['id'] for s in sections}) == len(sections)
    assert all(len(s['content'].encode('utf-8')) <= 12000 for s in sections)
    assert any('drug_free_lookback' in s['scope_fields'] for s in sections)
    assert all('content' not in s for d in catalog['documents'] for s in d['sections'])
    assert 'capr_reference' not in _load_bundle()
    assert 'offline_knowledge' in _load_bundle()


def test_fetch_is_scoped_and_rejects_bad_requests():
    data = _load_capr_knowledge()
    sections = [s for doc in data['documents'] for s in doc['sections']]
    selected = [s for s in sections if len(s['content'].encode('utf-8')) < 5000][:2]
    ids = [s['id'] for s in selected]
    assert _fetch_capr_knowledge(ids)['sections'] == selected
    for request in ([], ['missing'], [ids[0], ids[0]], ids + [ids[0]]):
        assert _fetch_capr_knowledge(request)['error'] == 'invalid_capr_knowledge_request'


@pytest.mark.parametrize('document,task', [
    ('reference', 'render_capr_reference'),
    ('skill', 'render_capr_skill_reference'),
])
def test_doit_renders_exact_markdown_on_stdout(document, task, tmp_path):
    expected = next(d for d in _load_capr_knowledge()['documents'] if d['id'] == document)
    result = subprocess.run(
        [sys.executable, '-m', 'doit', 'run', '--reporter=error-only',
         '--db-file', str(tmp_path / 'doit.db'), task],
        cwd=ROOT, text=True, capture_output=True, check=True,
    )
    assert result.stdout == ''.join(s['content'] for s in expected['sections'])
