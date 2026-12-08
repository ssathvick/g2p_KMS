"""Version-bound team procedures for the G2P sandbox."""
import hashlib
import json
from pathlib import Path

STANDARD = json.loads(Path(__file__).with_name('km-operating-standard.json').read_text(encoding='utf-8'))

def content_digest(data):
    canonical = json.dumps(data, ensure_ascii=False, sort_keys=True, separators=(',', ':'))
    return hashlib.sha256(canonical.encode()).hexdigest()


def sections_for(article, version, data):
    guide = STANDARD['guides'].get(str(article))
    if not guide or str(version) not in guide['versions']:
        return []
    if content_digest(data) != guide['versions'][str(version)]:
        return []
    keys = guide.get('version_sections', {}).get(str(version), guide['sections'])
    return [dict(key=key, **STANDARD['sections'][key]) for key in keys]


def reference(sections):
    return 'G2P sandbox operating standard ' + STANDARD['edition'] + ' · ' + ', '.join(s['title'] for s in sections)
