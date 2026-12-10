---
{"version":1,"scope":"repo","owner":"opencode-memory","id":"h-drive-snapshot-historical-only","title":"Restoring historical H-drive profile bytes does not qualify them","tags":["deploy","snapshot","provenance"],"kind":"decision","updated":"2026-12-06","verified":"2026-12-06","sources":["docs/operations/2026-12-06-h-drive-deployment-inventory.md","deploy/manifest.json"],"claims":[{"id":"restore-is-not-qualification","type":"decision","status":"active","scope":"deployment-snapshot","evidence":["docs/operations/2026-12-06-h-drive-deployment-inventory.md","deploy/manifest.json"]}]}
---

Preserve the 22 inventoried frozen H-drive profile files with their original
manifest paths and fingerprints. The snapshot restores those bytes, and 20
profiles retain private benchmark IDs; neither fact qualifies them to run.
The separate retired runtime module is historical and not in the restore manifest.

Do not launch those IDs or repoint frozen profiles. A replacement needs a new
verified bundle and coordinated profile path, bundle fingerprint, catalog
fingerprint, and snapshot changes.
