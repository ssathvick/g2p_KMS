"""Version-specific sandbox metadata. Article text and review digests stay immutable."""
import hashlib
import json
import re
from pathlib import Path

ROLE_LABELS = {
    'all': 'All users', 'citizen': 'Citizen', 'officer': 'Registration officer',
    'verifier': 'Verification officer', 'supervisor': 'Programme supervisor',
    'field': 'Field Agent', 'level1': 'First Reviewer', 'level2': 'Second Reviewer',
    'admin': 'Registry Administrator', 'pbms-admin': 'Programme Admin', 'finance': 'Finance',
    'audit': 'Audit', 'ceo': 'CEO', 'payment': 'Payment',
}
RULES = {
    'eligibility': r'\beligib\w*\b',
    'consent': r'\b(consent|refusal|refuse)\b',
    'review-decision': r'\b(approv\w*|reject\w*|revalidat\w*|review decision|return for correction)\b',
    'payment': r'\b(payments?|disburs\w*)\b',
    'reversal': r'\brevers\w*\b',
}
STOCK = {
    'requirements': 'The information requested by the screen and an authorised account.',
    'next_step': 'Confirm the resulting status or saved information before continuing to the next task described on this screen.',
}
BINDINGS = json.loads(Path(__file__).with_name('km-context-evidence.json').read_text(encoding='utf-8'))
DDL = """CREATE TABLE IF NOT EXISTS km_version_metadata(
 article INTEGER NOT NULL, version INTEGER NOT NULL, metadata TEXT NOT NULL,
 PRIMARY KEY(article,version))"""


TECHNICAL_SOURCES = json.loads(Path(__file__).with_name('km-technical-sources.json').read_text(encoding='utf-8'))
EVIDENCE_FIELDS = ('module','stage','title','purpose','steps','requirements','next_step','issues','audience','scope','context_key','source_note','policy_sensitive')

def technical_source(data):
    if not data.get('context_key') or data.get('policy_sensitive'):
        return None
    snapshot={key:data.get(key) for key in EVIDENCE_FIELDS}
    fingerprint=hashlib.sha256(json.dumps(snapshot,ensure_ascii=False,sort_keys=True).encode()).hexdigest()
    return TECHNICAL_SOURCES.get(fingerprint)


def metadata(data):
    key = data.get('context_key')
    text = ' '.join(data.get(k,'') for k in ('title','stage','purpose','steps','requirements','next_step','issues'))
    risks = [k for k,pattern in RULES.items() if re.search(pattern,text,re.I)] if data.get('scope') != 'upstream_reference' else []
    technical=technical_source(data)
    if technical:risks=[]
    reference = data.get('authority_reference','').strip()
    provisional = bool(data.get('provisional') or key or risks or data.get('policy_sensitive'))
    return {
        'visibility': data.get('visibility','public'),
        'authority_status': 'Reference recorded · validation pending' if reference else 'Technical guidance · sandbox source checked' if technical else 'Authority not supplied',
        'provisional': provisional,
        'release_status': 'provisional' if provisional else 'published',
        'policy_sensitive': bool(data.get('policy_sensitive') or risks),
        'source_status': ('Source recorded · validation pending' if reference else
                          'NEEDS SOURCE · Programme authority reference required' if risks or data.get('policy_sensitive') else
                          'Sandbox implementation reference' if key else
                          'Reference supplied' if data.get('sources') else 'Source not recorded'),
        'implementation_source': data.get('source_note') or '',
        'technical_evidence': technical,
        'authority_reference': reference,
        'review_dependencies': sorted(set(data.get('review_dependencies',[])) |
                                     ({key} if key else set()) | {'policy.'+risk for risk in risks}),
    }


def remember(c, article, version, raw):
    if raw:
        c.execute('''INSERT INTO km_version_metadata VALUES (?,?,?) ON CONFLICT(article,version)
                     DO UPDATE SET metadata=excluded.metadata WHERE metadata!=excluded.metadata''',
                  (article,version,json.dumps(metadata(json.loads(raw)),ensure_ascii=False)))


def mapping(data, slug=None):
    key=data.get('context_key')
    scenarios=BINDINGS['scenarios'].get(key,[])
    library_stages=BINDINGS['library'].get(slug,[])
    context_type='resolver-tested' if scenarios else 'context recorded; scenario unverified' if key else 'library guidance'
    if library_stages and not key:context_type='declared library stage mapping'
    workflow_refs=[]
    if key and not scenarios:
        if key.endswith('-service-overview'):
            context_type='service overview fallback'
        elif key in ('context-imports-journey','context-pbms-flow-journey'):
            context_type='related workflow'
            workflow_refs=[key.rsplit('-',1)[0] if key.startswith('context-imports') else 'context-pbms']
        elif key.startswith('context-pbms-') and key.endswith('-workflow'):
            context_type='related workflow'
            workflow_refs=['context-pbms-payment-report-partial' if key.endswith('partial-payment-workflow') else 'context-pbms-payment-report-reversal']
    return {'context_key':key, 'audience_key':data['audience'], 'stage_label':data['stage'],
            'role_keys':sorted({v['role_key'] for v in scenarios if v['role_key']}),
            'screen_keys':sorted({v['screen_key'] for v in scenarios}), 'associated_stages':library_stages,
            'state_keys':sorted({k for v in scenarios for k in v['state_keys']}),
            'related_context_prefixes':workflow_refs,'scenarios':scenarios,'mapping_status':context_type}
