"""Read-only synthetic workspace evidence; endpoints do not isolate host savings."""
import argparse
import datetime
import hashlib
import json
from pathlib import Path


def summarize_rounds(rows, settle_ms):
    if type(settle_ms) is not int or not 1000 <= settle_ms <= 10000:
        raise ValueError('Explicit bounded quiet interval required')
    if len(rows) != 3:
        raise ValueError('Three complete synthetic rounds required')
    fields = ('retained_before_bytes', 'retained_after_bytes', 'released_buffers',
        'private_before_bytes', 'private_after_bytes', 'private_after_settle_bytes',
        'host_commit_before_bytes', 'host_commit_after_bytes', 'host_commit_after_settle_bytes',
        'host_limit_before_bytes', 'host_limit_after_settle_bytes', 'full_output_hash')
    summaries = []
    for index, row in enumerate(rows):
        if row.get('round') != index or row.get('settle_ms') != settle_ms:
            raise ValueError('Missing, reordered or differently timed round')
        if any(type(row.get(name)) is not int or row[name] < 0 for name in fields):
            raise ValueError('Missing or invalid native/host metadata, not zero')
        if (row.get('persistent_inputs_unchanged') is not True or
                row.get('independent_reference_samples') != 64 or
                row['full_output_hash'] != rows[0]['full_output_hash']):
            raise ValueError('Complete data/output/reference evidence required')
        if (row['released_buffers'] <= 0 or row['retained_before_bytes'] <= row['retained_after_bytes'] or
                min(row['host_limit_before_bytes'], row['host_limit_after_settle_bytes']) <= 0):
            raise ValueError('Native release or host-limit evidence unavailable')
        if (row['host_commit_before_bytes'] > row['host_limit_before_bytes'] or
                row['host_commit_after_settle_bytes'] > row['host_limit_after_settle_bytes']):
            raise ValueError('Host commit exceeds its paired limit')
        summaries.append(dict(round=index, settle_ms=settle_ms,
            native_released_bytes=row['retained_before_bytes']-row['retained_after_bytes'],
            private_immediate_reduction_bytes=row['private_before_bytes']-row['private_after_bytes'],
            private_settled_reduction_bytes=row['private_before_bytes']-row['private_after_settle_bytes'],
            system_commit_immediate_reduction_bytes=row['host_commit_before_bytes']-row['host_commit_after_bytes'],
            system_commit_settled_reduction_bytes=row['host_commit_before_bytes']-row['host_commit_after_settle_bytes'],
            host_limit_unchanged=row['host_limit_before_bytes']==row['host_limit_after_settle_bytes']))
    return summaries


def analyze(path):
    raw=path.read_bytes();receipt=json.loads(raw)
    if (receipt.get('state') != 'passed_synthetic_not_model_accepted' or
            receipt.get('exit') != 0 or receipt.get('job_retired') is not True or
            receipt.get('model_loaded') is not False or receipt.get('installed_model_settings_changed') is not False):
        raise ValueError('Completed retired synthetic measurement required; not model acceptance')
    result=receipt.get('result',{})
    if result.get('passed') is not True or result.get('rounds') != 3:
        raise ValueError('Native fixture summary did not pass')
    rows=summarize_rounds(receipt['rounds'],receipt['settle_ms'])
    return dict(source=str(path), source_sha256=hashlib.sha256(raw).hexdigest(), rounds=rows,
        baseline_only=receipt.get('flush_deferred') is False and receipt.get('reset_descriptors') is False,
        independent_reference_samples=192, inputs_and_full_outputs_unchanged=True, Job_retired=True,
        host_savings_isolated=False, model_acceptance=False,
        limitations=[
            'Signed endpoint differences are observations, not isolated treatment savings; preserved workloads move system commit.',
            'Native/private and GPU commitment can overlap; never sum them as independent host charges.',
            'The settled endpoint invokes normal synchronized control. It neither locates exact cleanup time nor excludes effects of that call.',
            'No sum of repeated round reductions: allocations are released and rebuilt, not independent concurrent capacity.',
            'Small synthetic data preservation does not prove live-model scale, quality, latency or sustained ejection prevention.'])


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('receipt',type=Path)
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args();result=analyze(args.receipt)
    result['analyzed_at']=datetime.datetime.now(datetime.timezone.utc).isoformat()
    with args.output.open('x') as stream:json.dump(result,stream,indent=2);stream.write('\n')
    print(json.dumps(result,indent=2))


if __name__=='__main__':main()
