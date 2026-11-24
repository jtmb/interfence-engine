"""CPU-only syntax, layout, documentation links, provenance and skill checks."""
import ast
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys

import yaml

ROOT = Path(__file__).resolve().parents[2]


def main():
    failures = []
    scripts = list((ROOT / 'scripts').rglob('*.py'))
    for path in scripts:
        try:
            ast.parse(path.read_text(encoding='utf-8-sig'), filename=str(path))
        except SyntaxError as exc:
            failures.append(str(exc))
    imported = json.loads((ROOT / 'docs/history/2026-10-28-imported-source.json').read_text())
    for item in imported['files']:
        candidates = [ROOT / 'scripts/history' / item['path'],
                      ROOT / 'scripts/benchmarks/verifiers' / item['path']]
        path = next((p for p in candidates if p.is_file()), None)
        if item['path'] in ('check_context_keys.py', 'verify_intervals.py',
                            'verify_cache_independent.py', 'verify_graph_independent.py') and path is None:
            failures.append(f'Frozen verifier missing: {item["path"]}')
        if path and hashlib.sha256(path.read_bytes()).hexdigest() != item['sha256']:
            failures.append(f'Historical/verifier bytes changed: {path}')
    docs = [ROOT / 'README.md', *list((ROOT / 'docs').rglob('*.md'))]
    # Historical records retain original prose; current operational links must resolve.
    for path in docs:
        if path.parts[-2] in ('research', 'plans') or path.name.startswith('history-'):
            continue
        for target in re.findall(r'\]\(([^)]+)\)', path.read_text(encoding='utf-8-sig')):
            target = target.split('#')[0].strip('<>')
            if not target or re.match(r'[a-z]+://|[A-Z]:', target, re.I):
                continue
            if not (path.parent / target).exists():
                failures.append(f'Broken link in {path.relative_to(ROOT)}: {target}')
    skills = list((ROOT / '.agents/skills').glob('*/SKILL.md'))
    for path in skills:
        text = path.read_text(encoding='utf-8-sig')
        front = yaml.safe_load(text.split('---', 2)[1])
        # Runtime IDs are folder-derived; imported skills may have distinct
        # display names. Optional agent metadata is not required for discovery.
        if not front.get('name') or not front.get('description'):
            failures.append(f'Unfinished skill: {path}')
        agent = path.parent / 'agents/openai.yaml'
        if agent.exists():
            yaml.safe_load(agent.read_text())
    command = r"""
$bad=@();$files=@(Get-ChildItem -LiteralPath '.' -Filter '*.ps1' -File)+@(Get-ChildItem -LiteralPath './scripts' -Filter '*.ps1' -File -Recurse)
foreach($file in $files){$tokens=$null;$errors=$null;[void][Management.Automation.Language.Parser]::ParseFile($file.FullName,[ref]$tokens,[ref]$errors);if($errors.Count){$bad+=$file.FullName}}
if($bad.Count){$bad|ConvertTo-Json -Compress;exit 1};Write-Output ('PowerShell syntax: '+$files.Count+' passed')
"""
    ps = subprocess.run(['powershell.exe', '-NoProfile', '-Command', command], cwd=ROOT,
                        capture_output=True, text=True)
    if ps.returncode:
        failures.append(ps.stdout + ps.stderr)
    for file in ('strata-latest.ps1', 'open-code-strata.ps1', 'restore-pre-tps2-profile.ps1'):
        if len((ROOT / file).read_text().splitlines()) > 3:
            failures.append(f'Root entry point is not a thin compatibility shim: {file}')
    print(json.dumps({'python_syntax_files': len(scripts), 'skills': len(skills),
                      'powershell': ps.stdout.strip(), 'failures': failures}, indent=2))
    if failures:
        sys.exit(1)


if __name__ == '__main__':
    main()
