#!/usr/bin/env python3
"""Recompute publication tables from sanitized per-target evidence (CPU only)."""
import argparse
import json
import math
from pathlib import Path
import statistics

ROOT = Path(__file__).resolve().parent.parent
PHASES = ['Baseline', 'Phase 4', 'Phase 5A', 'Phase 5B', 'Phase 6A', 'Phase 6AB']
DATASETS = ['ycbv', 'tyol', 'hb']
EXPECTED = [[5, None, None], [13, 0, 7], [14, 8, 11], [13, 9, 11], [13, 10, 14], [13, 10, 14]]


def require(condition, message):
    if not condition:
        raise ValueError(message)


def read(root, name):
    return json.loads((root / 'docs/evidence' / name).read_text(encoding='utf-8'))


def mass_stats(rows):
    errors = []
    for row in rows:
        pred, ref = float(row['pred_mass_g']), float(row['ycb_mass_g'])
        require(ref > 0 and pred > 0 and math.isfinite(pred), 'Invalid mass')
        ape = 100 * abs(pred - ref) / ref
        require(math.isclose(ape, float(row['ape_pct']), abs_tol=1e-6), 'Stored mass error differs from recomputation')
        errors.append(ape)
    require(bool(errors), 'Empty mass slice')
    return [len(errors), statistics.mean(errors), statistics.median(errors), max(errors), sum(e <= 20 for e in errors)]


def tables(root=ROOT):
    records = read(root, 'scored_targets.json')
    lookup = {(x['phase'], x['dataset']): x for x in records}
    require(len(lookup) == len(records) == 16, 'Missing or duplicate score sets')
    bench = ['| Variant | YCB-V (/20) | TYO-L (/20) | HB (/20) | Combined |', '|---|---:|---:|---:|---:|']
    for phase, expected in zip(PHASES, EXPECTED):
        values = []
        for ds, n in zip(DATASETS, expected):
            if n is None:
                values.append(None); continue
            rows = lookup[(phase, ds)]['targets']
            require(sorted(x['id'] for x in rows) == list(range(1, 21)), 'Locked IDs changed')
            roster = json.loads((root / f'configs/targets_{ds}.json').read_text())
            require({(x['id'], x['scene'], x['expected_container']) for x in rows} ==
                    {(x['id'], x['scene'], x['expected_container']) for x in roster}, 'Locked scenes changed')
            value = sum(x['L3'] == 'PASS' for x in rows)
            require(value == n, f'{phase}/{ds} count differs from verified result')
            for x in rows:
                passed = [x[k] == 'PASS' for k in ['L0', 'L1', 'L2', 'L3']]
                require(all(a >= b for a, b in zip(passed, passed[1:])), 'Invalid stage funnel')
            values.append(value)
        cells = ['—' if x is None else f'{x}/20 ({100*x/20:.1f}%)' for x in values]
        combined = 'Not evaluated' if None in values else f'{sum(values)}/60 ({100*sum(values)/60:.1f}%)'
        bench.append('| ' + ' | '.join([phase, *cells, combined]) + ' |')
    masses = {x['phase']:x['targets'] for x in read(root, 'mass_targets.json')}
    require(set(masses) == set(PHASES[1:]), 'Missing mass tables')
    for rows in masses.values():
        require(sorted(int(x['id']) for x in rows) == list(range(1,21)), 'Mass roster changed')
    mass = ['| Slice | Variant | n | MAPE (%) | Median APE (%) | Max APE (%) | Within ±20% |', '|---|---|---:|---:|---:|---:|---:|']
    stats = {}
    for level in ['L2','L3']:
        for phase in PHASES[1:]:
            rows = [x for x in masses[phase] if x[level]=='PASS']
            stats[('Full '+level,phase)] = mass_stats(rows)
        paired = set(int(x['id']) for x in masses['Phase 5B'] if x[level]=='PASS') & set(int(x['id']) for x in masses['Phase 6AB'] if x[level]=='PASS')
        for phase in ['Phase 5B','Phase 6AB']:
            stats[('Paired '+level,phase)] = mass_stats([x for x in masses[phase] if int(x['id']) in paired])
            if level == 'L2':
                stats[('Paired L2, excluding ID 06',phase)] = mass_stats([x for x in masses[phase] if int(x['id']) in paired-{6}])
    require(stats[('Paired L2','Phase 5B')][0::4] == [16,4], 'Baseline mass count changed')
    require(stats[('Paired L2','Phase 6AB')][0::4] == [16,5], 'Current mass count changed')
    for (label,phase), (n,mean,median,worst,hits) in stats.items():
        mass.append(f'| {label} | {phase} | {n} | {mean:.2f} | {median:.2f} | {worst:.2f} | {hits}/{n} ({100*hits/n:.2f}%) |')
    historical=read(root,'release_union.json')['historical_assets']
    union={(x['dataset'], x['id']) for x in historical}
    require(len(union)==35,'Historical union changed')
    for (phase,ds),record in lookup.items():
        if phase in ['Phase 6A','Phase 6AB']:
            union.update((ds,x['id']) for x in record['targets'] if x['L3']=='PASS')
    require(len(union)==42,'Verified union changed')
    audit=read(root,'verification_audit.json')
    require(sum(x['tracks_audited'] for x in audit['runs'].values())==376,'Audit denominator changed')
    require(not any(x['solid_false_carves'] or x['depth_carve_applied'] for x in audit['runs'].values()),'Carve outcomes changed')
    telemetry=read(root,'grasp_telemetry.json')['trials']
    require(len(telemetry)==5 and all(x['success'] for x in telemetry),'Manipulation outcomes changed')
    require(all(x['left_finger_contact_steps']==x['right_finger_contact_steps']==x['lift_hold_total_steps']==170 and x['lift_hold_table_contact_steps']==0 for x in telemetry),'Contact evidence changed')
    require(telemetry[-1]['inside_container_verified'] is True,'Container insertion missing')
    return '\n'.join(bench), '\n'.join(mass)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root',type=Path,default=ROOT)
    parser.add_argument('--check-readme',action='store_true')
    args=parser.parse_args()
    bench,mass=tables(args.root)
    if args.check_readme:
        readme=(args.root/'README.md').read_text(encoding='utf-8')
        for name,table in [('BENCHMARK',bench),('MASS',mass)]:
            actual=readme.split(f'<!-- {name}_TABLE_START -->',1)[1].split(f'<!-- {name}_TABLE_END -->',1)[0].strip()
            require(actual==table,f'{name} README table drift')
    print(bench+'\n\n'+mass)
    print('\nPASS: 320 target records, mass arithmetic, 42-asset union, 376-track audit and 5 manipulation trials validated.')


if __name__=='__main__':
    main()
