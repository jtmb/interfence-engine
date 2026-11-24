// Retire only the obsolete Strata UD-Q4_K_XL alias. Never load an engine.
// Reuse the reviewed JSONC scanner and preserve every byte outside removed spans.
import fs from 'node:fs';
import path from 'node:path';
import os from 'node:os';
import crypto from 'node:crypto';
import { execFileSync } from 'node:child_process';

const args = process.argv.slice(2), apply = args.includes('--apply');
const source = path.resolve(import.meta.dirname, '../../../strata/.agents/skills/opencode-playwright-setup/scripts/opencode-playwright-setup');
const parser = fs.readFileSync(source, 'utf8'), begin = parser.indexOf('function scan(src) {');
const end = parser.indexOf("let EOL = '\\n';", begin);
if (begin < 0 || end <= begin) throw new Error('Reviewed JSONC scanner is unavailable');
const { scan, memberOf } = new Function(parser.slice(begin, end) + ';return {scan,memberOf};')();
const alias = 'qwen36-q4', native = 'qwen3.6-35b-a3b-ud-q4_k_xl';
const output = '/mnt/d/Codex/strata/benchmarks/2026-11-01/2026-11-01_151912_qwen36-hauhaucs-q4m-mtp-screen/strata-qwen36-retirement.json';
const hash = value => crypto.createHash('sha256').update(value).digest('hex');
const api = route => JSON.parse(execFileSync('/root/.opencode/bin/opencode', ['api', 'GET', route], { encoding: 'utf8' })).data;
function idle() {
  if (Object.keys(api('/api/session/active') ?? {}).length) throw new Error('Native work is active; preserved');
}
function at(src, keys) {
  let node = scan(src);
  for (const key of keys) { node = memberOf(node, key)?.value; if (!node) return; }
  return node;
}
function decoded(src, n) {
  if (!n) return undefined;
  if (n.type === 'object') return Object.fromEntries(n.members.map(m => [m.key, decoded(src, m.value)]));
  if (n.type === 'array') return n.items.map(x => decoded(src, x));
  return JSON.parse(src.slice(n.start, n.end));
}
function splice(state, start, end, replacement = '') {
  state.edits.push({ at: start, removed: state.after.slice(start, end), replacement });
  state.after = state.after.slice(0, start) + replacement + state.after.slice(end);
}
function remove(state, keys, key, expected) {
  const obj = at(state.after, keys), idx = obj?.members?.findIndex(m => m.key === key) ?? -1;
  if (idx < 0) return;
  const m = obj.members[idx];
  if (!expected(decoded(state.after, m.value))) throw new Error('Retired entry differs; preserved: ' + keys.join('.') + '.' + key);
  const comma = m.comma ?? (idx > 0 ? obj.members[idx - 1].comma : undefined);
  if (comma !== undefined && comma >= m.value.end) splice(state, comma, comma + 1);
  splice(state, m.keyStart, m.value.end);
  if (comma !== undefined && comma < m.keyStart) splice(state, comma, comma + 1);
}
function prepare(file, update) {
  const before = fs.readFileSync(file, 'utf8'), state = { file, before, after: before, edits: [] };
  scan(before); update(state); scan(state.after);
  let restored = state.after;
  for (const edit of [...state.edits].reverse()) {
    if (restored.slice(edit.at, edit.at + edit.replacement.length) !== edit.replacement) throw new Error('Rollback mismatch');
    restored = restored.slice(0, edit.at) + edit.removed + restored.slice(edit.at + edit.replacement.length);
  }
  if (restored !== before) throw new Error('Unrelated bytes changed');
  return state;
}
idle();
const sessionID = args.find(x => x.startsWith('ses_'));
if (!sessionID) throw new Error('An existing selected session is required');
const session = api('/api/session/' + sessionID), selected = session.model;
if (selected?.providerID !== 'llamacpp' || !selected.id) throw new Error('Expected existing llama.cpp selection; preserved');
const config = path.join(process.env.XDG_CONFIG_HOME || path.join(os.homedir(), '.config'), 'opencode/opencode.json');
const catalog = '/mnt/d/Codex/strata/models.json';
const states = [prepare(catalog, state => {
  if (decoded(state.after, at(state.after, ['default_model'])) === native) throw new Error('Retired model is the controller default');
  remove(state, ['models'], native, x => x.profile === 'D:\\Codex\\strata\\profiles\\qwen36-q4.json');
}), prepare(config, state => {
  remove(state, ['providers', 'strata', 'models'], alias, x => x.modelID === native);
  const rootModel = at(state.after, ['model']), prior = decoded(state.after, rootModel);
  const chosen = selected.providerID + '/' + selected.id;
  if (!at(state.after, ['providers', selected.providerID, 'models', selected.id])) throw new Error('Selected model is not registered');
  if (prior === 'strata/coder' || prior === 'strata/' + alias) splice(state, rootModel.start, rootModel.end, JSON.stringify(chosen));
  else if (prior !== chosen) throw new Error('User default changed; preserved');
  const plugins = at(state.after, ['plugins']);
  for (let i = 0; i < plugins.items.length; i++) {
    const entry = decoded(state.after, at(state.after, ['plugins']).items[i]);
    if (entry?.options?.providerID !== 'strata') continue;
    // Existing installation has no legacy mapping. Refuse rather than reserialize an unexpected one.
    if (entry.options.models?.[alias] !== undefined) throw new Error('Explicit retired mapping needs a reviewed splice');
  }
})];
const changed = states.filter(x => x.before !== x.after);
if (apply && changed.length) {
  if (fs.existsSync(output)) throw new Error('Existing retirement receipt is protected');
  idle();
  const receipt = { state: 'prepared', retired: native, selected, no_models_loaded: true,
    changed: changed.map(x => ({ file: x.file, before_sha256: hash(x.before), after_sha256: hash(x.after), edits: x.edits })) };
  fs.writeFileSync(output, JSON.stringify(receipt, null, 2) + '\n', { flag: 'wx', mode: 0o600 });
  for (const item of changed) {
    if (fs.readFileSync(item.file, 'utf8') !== item.before) throw new Error('Concurrent configuration change; preserved');
    // Existing permissions and every unrelated byte survive; no secret-bearing backup is produced.
    fs.writeFileSync(item.file, item.after);
    const fd = fs.openSync(item.file, 'r'); try { fs.fsyncSync(fd); } finally { fs.closeSync(fd); }
  }
  receipt.state = 'applied'; fs.writeFileSync(output, JSON.stringify(receipt, null, 2) + '\n');
}
console.log(JSON.stringify({ apply, changed: changed.map(x => x.file), retired: native,
  selected, untouched_bytes_preserved: true, models_loaded: false }));
