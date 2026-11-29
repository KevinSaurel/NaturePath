"""Offline, read-only analysis of real workbench captures (issue #7)."""
import argparse
import copy
import csv
import hashlib
import json
import math
from pathlib import Path

from .calibration import FIELDS, LABELS, build_profile, summarise
from .hardware import WIRING, tilt_degrees


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def analyse(source, operator_context=None):
    """Validate raw evidence and reproduce the saved profile without hardware I/O."""
    source = Path(source)
    paths = sorted(source.glob('capture-*.json'))
    if not paths:
        raise ValueError('No captures found')
    records, manifest, ids = [], [], set()
    for path in paths:
        record = json.loads(path.read_text())
        sensor, label = record['sensor'], record['label']
        if (record['mode'] != 'hardware' or record['wiring'] != WIRING
                or sensor not in LABELS or label not in LABELS[sensor]
                or path.name != f"capture-{record['id']}.json" or record['id'] in ids):
            raise ValueError(f'Invalid hardware capture: {path.name}')
        samples = record['samples']
        times = [sample['timestamp'] for sample in samples]
        if (len(samples) < 10 or not all(math.isfinite(t) for t in times)
                or any(a >= b for a, b in zip(times, times[1:]))):
            raise ValueError(f'Invalid sample sequence: {path.name}')
        if sensor == 'accelerometer' and label == 'angle':
            angle = record['known_angle']
            if isinstance(angle, bool) or not isinstance(angle, (int, float)) or not 0 < angle <= 90:
                raise ValueError(f'Invalid known angle: {path.name}')
        summary = summarise(samples, FIELDS[sensor])
        for field, stats in summary.items():
            for key, value in stats.items():
                if not math.isclose(value, record['summary'][field][key], rel_tol=1e-12, abs_tol=1e-12):
                    raise ValueError(f'Summary mismatch: {path.name}: {field}.{key}')
        record = copy.deepcopy(record)
        record['summary'] = summary
        records.append(record)
        ids.add(record['id'])
        manifest.append({'file': path.name, 'sha256': digest(path)})
    records.sort(key=lambda r: (r['created_at'], r['id']))
    profile_path = source / 'profile.json'
    profile = json.loads(profile_path.read_text())
    rebuilt = build_profile(records, 'hardware')
    # created_at records the historical save action, not the time of this analysis.
    if any(profile[key] != rebuilt[key] for key in ('mode', 'wiring', 'purpose', 'sensors', 'pending')):
        raise ValueError('Saved profile does not match the latest raw references')
    manifest.append({'file': 'profile.json', 'sha256': digest(profile_path)})
    reference = profile['sensors']['accelerometer']['reference_g']
    batches = []
    for record in records:
        batch = {key: record[key] for key in ('id', 'sensor', 'label', 'notes', 'known_angle', 'created_at', 'summary')}
        times = [s['timestamp'] for s in record['samples']]
        batch.update(sample_count=len(times), first_timestamp=times[0], last_timestamp=times[-1],
                     duration_seconds=times[-1] - times[0])
        if record['sensor'] == 'accelerometer':
            derived = [{'tilt_deg': tilt_degrees([s[k] for k in ('x_g', 'y_g', 'z_g')], reference)}
                       for s in record['samples']]
            batch['recomputed_with_saved_zero'] = summarise(derived, ('tilt_deg',))['tilt_deg']
            batch['max_abs_difference_from_default_zero_deg'] = max(
                abs(s['tilt_deg'] - tilt_degrees([s[k] for k in ('x_g', 'y_g', 'z_g')]))
                for s in record['samples'])
            if record['known_angle'] is not None:
                batch['stored_mean_error_deg'] = record['summary']['tilt_deg']['mean'] - record['known_angle']
                batch['recomputed_mean_error_deg'] = batch['recomputed_with_saved_zero']['mean'] - record['known_angle']
        batches.append(batch)
    groups = {}
    for record in records:
        key = (record['sensor'], record['label'], record['known_angle'])
        groups.setdefault(key, []).append(record['id'])
    conditions = [{'sensor': sensor, 'label': label, 'known_angle': angle,
                   'batch_count': len(capture_ids), 'capture_ids': capture_ids}
                  for (sensor, label, angle), capture_ids in groups.items()]
    single_batches = [group for group in conditions if group['batch_count'] == 1]
    default_zero_ids = [batch['id'] for batch in batches
                        if batch['sensor'] == 'accelerometer'
                        and batch['max_abs_difference_from_default_zero_deg'] <= 1e-12]
    limitations = [
        'Batch counts and within-batch spread do not establish independent repeatability; '
        'independence is not encoded in the capture schema.',
        'This offline analysis does not validate trail risk thresholds or field accuracy.']
    if single_batches:
        limitations.append(f'{len(single_batches)} observed conditions have only one saved batch; '
                           'see condition_batches for their capture IDs.')
    if default_zero_ids:
        limitations.append(f'{len(default_zero_ids)} accelerometer batches match default zero '
                           '(0,0,1); see default_zero_capture_ids. Final-zero angles are '
                           'separate offline derivations.')
    analysis = {'schema_version': 2, 'mode': 'hardware', 'source_files': manifest,
                'capture_count': len(records), 'sample_count': sum(len(r['samples']) for r in records),
                'batches': batches, 'profile_reproduced': True,
                'condition_batches': conditions, 'default_zero_capture_ids': default_zero_ids,
                'validation_status': 'experimental; scientific validation and independent '
                                     'reproducibility are not established by this analysis',
                'limitations': limitations}
    if operator_context is not None:
        context_path = Path(operator_context)
        context = json.loads(context_path.read_text())
        if sorted(context['source_files'], key=lambda item: item['file']) != sorted(
                manifest, key=lambda item: item['file']):
            raise ValueError('Operator context does not match this exact source snapshot')
        analysis['operator_context'] = {'file': context_path.name, 'sha256': digest(context_path),
                                        'content': context}
    return records, profile, analysis


def export(source, output, operator_context=None):
    """Write deterministic review artifacts outside the original capture directory."""
    source, output = Path(source).resolve(), Path(output).resolve()
    if output == source or source in output.parents or output in source.parents:
        raise ValueError('Output must be separate from the original capture tree')
    records, profile, analysis = analyse(source, operator_context)
    output.mkdir(parents=True, exist_ok=True)
    for filename, value in [('captures.json', {'mode': 'hardware', 'records': records}),
                            ('profile.json', profile), ('analysis.json', analysis)]:
        (output / filename).write_text(json.dumps(value, indent=2, allow_nan=False) + '\n')
    columns = ['capture_id', 'mode', 'sensor', 'label', 'known_angle', 'timestamp',
               'raw', 'millivolts', 'x_g', 'y_g', 'z_g', 'tilt_deg', 'temperature_c', 'humidity_pct']
    with (output / 'readings.csv').open('w', newline='') as stream:
        writer = csv.DictWriter(stream, fieldnames=columns, lineterminator='\n')
        writer.writeheader()
        for record in records:
            for sample in record['samples']:
                writer.writerow({'capture_id': record['id'],
                                 **{k: record[k] for k in ('mode', 'sensor', 'label', 'known_angle')}, **sample})
    return analysis


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source', type=Path, default=Path('data/calibration/hardware'))
    parser.add_argument('--output', type=Path, default=Path('docs/evidence/np-07'))
    parser.add_argument('--operator-context', type=Path,
                        help='Optional operator statements bound to an exact source snapshot')
    args = parser.parse_args()
    report = export(args.source, args.output, args.operator_context)
    print(f"Exported {report['capture_count']} hardware captures / {report['sample_count']} samples")


if __name__ == '__main__':
    main()
