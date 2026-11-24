"""Review one exactly retired Volsnap25-only CyberTiel admission; never load/restart."""
import argparse
import hashlib
import json
from pathlib import Path

import psutil
import qwen36_allocation_guard as guard


def validate_review(marker, report):
    if (marker.get('model') != 'cybertiel-35b-a3b-ud-q4_k_xl-mtp-llamacpp' or
            marker.get('state') != 'stopped_requires_review' or
            marker.get('reason') != 'new WHEA/display/System error' or
            report.get('reason') != marker['reason'] or report.get('status') != 'stopped' or
            any(report.get(key) is not True for key in ('retired', 'action_worker_retired', 'telemetry_worker_retired')) or
            report.get('retirement_error') or report.get('telemetry_errors') or
            (report.get('allocations') or {}).get('native_errors') or
            not marker.get('process') or marker['process'] != report.get('ownership')):
        raise guard.GuardError('Admission is not a positively retired, matching CyberTiel stop; preserved')
    plan = report.get('plan') or {}
    samples = report.get('samples') or []
    events = [event for sample in samples for event in sample.get('new_errors', [])]
    if ('benchmark_guard' in plan or not plan.get('effective_interactive_policy') or not samples or
            any(sample.get('events_ok') is not True for sample in samples) or not events or
            not all(guard.nonfatal_interactive_event(event) for event in events)):
        raise guard.GuardError('Unknown/hardware/missing event evidence; admission preserved')
    policy = guard.Policy(samples[0], samples[0]['at'], interactive_policy=plan['effective_interactive_policy'])
    for sample in samples:
        if policy.check(sample, sample['at']):
            raise guard.GuardError('Another guard still rejects the preserved samples; admission preserved')
    return {'reviewed_event_records': sorted({event['record'] for event in events}),
            'preserved_samples_replayed': len(samples), 'all_other_guard_checks_pass': True}


def review(marker_path, report_path, expected_hash, archive=False):
    if marker_path.is_symlink() or report_path.is_symlink():
        raise guard.GuardError('Linked review paths are not permitted; preserved')
    marker_path, report_path = marker_path.resolve(), report_path.resolve()
    if (marker_path != (guard.ROOT/'cybertiel-managed-admission.json').resolve() or
            not report_path.is_relative_to(guard.ROOT.resolve()) or report_path.name != 'result.json' or
            marker_path.is_symlink() or report_path.is_symlink()):
        raise guard.GuardError('Review paths are outside the exact owned CyberTiel admission')
    marker_raw, report_raw = marker_path.read_bytes(), report_path.read_bytes()
    if hashlib.sha256(report_raw).hexdigest() != expected_hash:
        raise guard.GuardError('Original report hash changed; preserved')
    marker, report = json.loads(marker_raw), json.loads(report_raw)
    if Path(marker.get('report', '')).resolve() != report_path:
        raise guard.GuardError('Marker points to a different report; preserved')
    result = validate_review(marker, report)
    try:
        process = psutil.Process(marker['process']['pid'])
        if process.create_time() == marker['process']['created']:
            raise guard.GuardError('Original process is still alive; preserved')
    except psutil.NoSuchProcess:
        pass
    if any((p.info['name'] or '').lower() == 'llama-server.exe' for p in psutil.process_iter(['name'])):
        raise guard.GuardError('A model process exists; review deferred')
    if any(c.status == 'LISTEN' and c.laddr.port == 19082 for c in psutil.net_connections(kind='tcp')):
        raise guard.GuardError('Backend listener exists; review deferred')
    destination = report_path.parent/'admission-reviewed-volsnap25.json'
    result.update(marker=str(marker_path), original_report_sha256=expected_hash,
                  marker_sha256=hashlib.sha256(marker_raw).hexdigest(), archived=False,
                  destination=str(destination), automatic_retry=False)
    if archive:
        if destination.exists() or marker_path.read_bytes() != marker_raw or report_path.read_bytes() != report_raw:
            raise guard.GuardError('Review target changed or archive exists; preserved')
        marker_path.rename(destination)
        if destination.read_bytes() != marker_raw or report_path.read_bytes() != report_raw:
            raise guard.GuardError('Review preservation verification failed')
        result['archived'] = True
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--report', type=Path, required=True)
    parser.add_argument('--expected-report-sha256', required=True)
    parser.add_argument('--archive-reviewed', action='store_true', help='Explicit operator review; never replays a load')
    args = parser.parse_args()
    print(json.dumps(review(guard.ROOT/'cybertiel-managed-admission.json', args.report,
                            args.expected_report_sha256, args.archive_reviewed), indent=2))


if __name__ == '__main__':
    main()
