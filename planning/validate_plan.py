"""Planning-only structural validation. Run: python planning/validate_plan.py"""
from pathlib import Path
import csv
import json
import re
from collections import Counter

ROOT=Path(__file__).resolve().parent.parent
P=ROOT/'planning'
result=[]
def check(label,condition):
    if not condition:
        raise AssertionError(label)
    result.append(label)

records=json.loads((P/'features.json').read_text())['records']
original=json.loads((P/'original-feature-ids.json').read_text())
expected=[f'HC-SDK-{i:03d}' for i in range(1,96)]
ids=[r['id'] for r in records]
check('95 consecutive unique feature IDs',ids==expected)
check('All names and IDs match the preserved source snapshot',[(r['id'],r['name']) for r in records]==[(r['id'],r['name']) for r in original])
domain_counts=Counter(r['domain'] for r in records)
check('Seven original domain counts are 15/10/25/10/10/12/13',list(domain_counts.values())==[15,10,25,10,10,12,13])
wave_counts=Counter(r['wave'] for r in records)
check('Five proposed waves reconcile to 33/19/19/21/3',wave_counts=={'W1':33,'W2':19,'W3':19,'W4':21,'W5':3})
scope_counts=Counter(r['scope_disposition'] for r in records)
check('Proposed MVP 52; later or conditional 43 including two policy holds',scope_counts=={'PROPOSED_MVP':52,'PROPOSED_LATER':19,'CONDITIONAL_PROVIDER':19,'CONDITIONAL_MOBILE':3,'POLICY_HOLD':2})
check('Strava and Oura held; no provider or mobile source approved',[r['id'] for r in records if r['scope_disposition']=='POLICY_HOLD']==['HC-SDK-002','HC-SDK-007'] and all(r['scope_disposition'] in ('CONDITIONAL_PROVIDER','CONDITIONAL_MOBILE','POLICY_HOLD') for r in records[:11]))
check('All features explicitly NOT_STARTED and NOT_ACCEPTED',all(r['implementation']=='NOT_STARTED' and r['formal_acceptance']=='NOT_ACCEPTED' for r in records))
d={r['id']:r for r in records}
check('Every dependency references a known ID, no self-dependency or later-wave prerequisite',all(dep in d and dep!=r['id'] and d[dep]['wave']<=r['wave'] for r in records for dep in r['dependencies']))
# Valid topo order is proof of acyclicity.
topo=(P/'topological-order.txt').read_text().splitlines()
pos={i:k for k,i in enumerate(topo)}
check('Dependency graph is acyclic; complete valid topological ordering',sorted(topo)==expected and all(pos[dep]<pos[r['id']] for r in records for dep in r['dependencies']))
check('Exactly 95 feature specs, no duplicates',len(list((ROOT/'docs/features/specs').glob('HC-SDK-*.md')))==95 and all((ROOT/r['spec_path']).is_file() for r in records))
for r in records:
    spec=(ROOT/r['spec_path']).read_text()
    assert spec.startswith(f"# {r['id']} — {r['name']}\n")
    for k in ('scope','acceptance','tests','requirement_id','test_id','evidence_id','scope_disposition','gate','component'):
        assert r[k] in spec,(r['id'],k)
    for dep in r['dependencies']:
        assert f'[{dep}]({dep}.md)' in spec,(r['id'],dep)
    for section in ('## Scope and requirement','## Dependencies','## Acceptance criteria','## Test design','## Security and scope guardrail','## Evidence and approval'):
        assert section in spec,(r['id'],section)
check('Every individual specification contains requirement, dependencies, scope, acceptance, test group, security and evidence',True)
check('Unique requirement, test and evidence references for every feature',all(len({r[k] for r in records})==95 for k in ['requirement_id','test_id','evidence_id']))
dec=(ROOT/'docs/governance/owner-decisions.md').read_text()
risk=(ROOT/'docs/governance/risk-register.md').read_text()
check('All feature decisions and risk refs resolve',all(r['owner_decisions'] and r['risks'] and all(f'| {x} |' in dec for x in r['owner_decisions']) and all(f'| {x} |' in risk for x in r['risks']) for r in records))
with (P/'traceability.csv').open(newline='') as f: trace=list(csv.DictReader(f))
check('95 machine-readable traceability rows match all feature IDs and values',len(trace)==95 and all(all(row[k]==('; '.join(v) if isinstance(v,list) else v) for k,v in r.items()) for row,r in zip(trace,records)))
# Resolve all markdown relative links (external URLs not fetched).
missing=[]
for file in ROOT.rglob('*.md'):
    for target in re.findall(r'\]\(([^)]+)\)',file.read_text()):
        if target.startswith(('http://','https://','#','mailto:')): continue
        local=target.split('#',1)[0]
        if local and not (file.parent/local).exists():missing.append((str(file.relative_to(ROOT)),local))
check('All local Markdown link targets exist',not missing)
register=(ROOT/'docs/governance/document-register.md').read_text()
paths=re.findall(r'\]\(([^)]+)\)',register)
registered={str((ROOT/'docs/governance'/path).resolve().relative_to(ROOT.resolve())) for path in paths}
actual={x.relative_to(ROOT).as_posix() for x in ROOT.rglob('*') if x.is_file()}
check('Document register covers every delivered file exactly once',registered==actual and len(paths)==len(actual))
check('Every planning and execution gate represented',[f'| P{i} |' in (ROOT/'docs/execution/gate-register.md').read_text() for i in range(11)]==[True]*11 and all(f'| SDK-G{i} |' in (ROOT/'docs/execution/gate-register.md').read_text() for i in range(11)))
check('No implementation source tree, release workflow or SDK package artifacts delivered',not any((ROOT/q).exists() for q in ['src','mobile','.github','pyproject.toml','dist','build']))
# Report is generated only after the checks, initial placeholder is created by assembler.
report='# SDK-VAL-002 — Structural validation report\n\nPlanning package v0.1. This tests structural completeness, not implementation, legal feasibility, or independent approval.\n\n| Check | Result |\n|---|---|\n'
report+='\n'.join(f'| {s} | PASS |' for s in result)
report+=f'\n\n**{len(result)}/{len(result)} planning checks passed.** {len(actual)} registered files. No actual SDK feature tests executed; no product or provider approval, legal review, security certification or implementation acceptance. Owner and independent review outstanding.\n'
(P/'validation-report.md').write_text(report)
print(f'{len(result)}/{len(result)} structural planning checks passed; {len(actual)} registered files.')
