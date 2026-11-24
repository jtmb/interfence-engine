// Append reviewed local-model entries without reserializing existing JSONC.
// Reuse the already-reviewed Playwright setup's position-aware scanner only;
// never invoke its installer or MCP configuration code.
import fs from 'node:fs';
import path from 'node:path';
import os from 'node:os';
import crypto from 'node:crypto';
import { execFileSync } from 'node:child_process';

const payload = JSON.parse(fs.readFileSync(0, 'utf8'));
const parserFile = process.argv[2];
const parserText = fs.readFileSync(parserFile, 'utf8');
const begin = parserText.indexOf('function scan(src) {');
const end = parserText.indexOf("let EOL = '\\n';", begin);
if (begin < 0 || end <= begin) throw new Error('Reviewed JSONC scanner unavailable');
const { scan, memberOf, lineIndent } = new Function(parserText.slice(begin, end) +
  '; return {scan, memberOf, lineIndent};')();
const hash = data => crypto.createHash('sha256').update(data).digest('hex');
const config = path.join(process.env.XDG_CONFIG_HOME || path.join(os.homedir(), '.config'), 'opencode', 'opencode.json');
const catalog = '/mnt/d/Codex/strata/models.json';
const outputRoot = '/mnt/d/Codex/strata/benchmarks/2026-11-01/2026-11-01_151912_qwen36-hauhaucs-q4m-mtp-screen';
if (!['qwen36-uncensored','qwen36-unsloth','qwopus-coder-flash','qwopus-coder-flash-iq4xs','bonsai2-27b'].some(alias => payload.receipt === path.join(outputRoot,alias+'-opencode-registration.json')))
  throw new Error('Unreviewed receipt location');

function assertIdle() {
  const sessions = JSON.parse(execFileSync('/root/.opencode/bin/opencode', ['api','GET','/api/session/active'], {encoding:'utf8'})).data;
  if (!sessions || Object.keys(sessions).length) throw new Error('Native work is active/unknown; preserved');
  const code = `import sqlite3,json
c=sqlite3.connect('file:/root/.local/share/opencode/opencode.db?mode=ro',uri=True)
p='plugin:'+''.join(format(ord(x),'04x') for x in 'opencode.goal')+':session:'
print(json.dumps([k for k,v in c.execute('select key,value from kv where key like ?',(p+'%',)) if json.loads(v).get('status')=='active']))`;
  if (JSON.parse(execFileSync('python3',['-B','-c',code],{encoding:'utf8'})).length)
    throw new Error('Native goal is active; preserved');
}
if (process.argv.includes('--idle-service')) assertIdle();
else for (const pid of fs.readdirSync('/proc').filter(x => /^\d+$/.test(x))) {
  try {
    if (fs.readlinkSync('/proc/' + pid + '/exe').endsWith('/opencode'))
      throw new Error('OpenCode is running; registration must wait for idle activation');
  } catch (e) { if (!['ENOENT', 'EACCES', 'EPERM'].includes(e.code)) throw e; }
}

function at(src, keys) {
  let node = scan(src);
  for (const key of keys) {
    const m = memberOf(node, key);
    if (!m) throw new Error('Required existing config path absent: ' + keys.join('.'));
    node = m.value;
  }
  return node;
}
function decode(src, n) {
  if (n.type === 'object') return Object.fromEntries(n.members.map(m => [m.key, decode(src, m.value)]));
  if (n.type === 'array') return n.items.map(x => decode(src, x));
  return JSON.parse(src.slice(n.start, n.end));
}
function append(src, obj, key, value, edits) {
  if (obj.type !== 'object') throw new Error('Expected object; preserve current file');
  const old = memberOf(obj, key);
  if (old) {
    if (JSON.stringify(decode(src, old.value)) !== JSON.stringify(value))
      throw new Error('Existing model/mapping differs; preserved: ' + key);
    return src;
  }
  const eol = src.includes('\r\n') ? '\r\n' : '\n';
  const indent = lineIndent(src, obj.start), pad = indent + '  ';
  const body = JSON.stringify(key) + ': ' + JSON.stringify(value, null, 2)
    .split('\n').map((line,i) => i ? pad + line : line).join(eol);
  let pos, text;
  if (!obj.members.length) {
    pos = obj.start+1; text = eol + pad + body + eol + indent;
  } else {
    const last = obj.members.at(-1), separated = last.comma !== undefined;
    pos = separated ? last.comma+1 : last.value.end;
    text = (separated ? '' : ',') + eol + pad + body;
  }
  edits.push({at:pos, text});
  return src.slice(0,pos)+text+src.slice(pos);
}
function prepare(file, update) {
  const bytes = fs.readFileSync(file), before = bytes.toString('utf8');
  if (!bytes.equals(Buffer.from(before))) throw new Error('Invalid UTF8; preserve file');
  const edits = [];
  let after = update(before, edits);
  scan(after); // Fail closed on malformed JSONC or duplicate keys before any write.
  let undo = after;
  for (const e of [...edits].reverse()) {
    if (undo.slice(e.at,e.at+e.text.length) !== e.text) throw new Error('Splice evidence mismatch');
    undo = undo.slice(0,e.at)+undo.slice(e.at+e.text.length);
  }
  if (undo !== before) throw new Error('Untouched bytes changed');
  return {file, before, after, edits, mode:fs.statSync(file).mode & 0o777};
}

const staged = [prepare(catalog, (src, edits) => {
  for (const [id, value] of Object.entries(payload.catalogModels))
    src = append(src, at(src,['models']), id, value, edits);
  return src;
}), prepare(config, (src, edits) => {
  for (const [alias, value] of Object.entries(payload.providerModels))
    src = append(src, at(src,['providers','llamacpp','models']), alias, value, edits);
  const plugins = at(src,['plugins']);
  if (plugins.type !== 'array') throw new Error('Plugins are not an array');
  const matches = plugins.items.filter(n => {
    const obj = decode(src,n);
    return obj?.package?.replace(/\/$/,'').endsWith('/plugins/llamacpp') && obj.options?.providerID === 'llamacpp';
  });
  if (matches.length !== 1) throw new Error('One installed llama.cpp provider plugin required');
  let options = memberOf(matches[0],'options')?.value;
  if (!memberOf(options,'models')) return append(src, options, 'models', payload.mapping, edits);
  let modelNode = memberOf(options,'models').value;
  for (const [alias, id] of Object.entries(payload.mapping)) {
    src = append(src, modelNode, alias, id, edits);
    const freshPlugins = at(src,['plugins']);
    const fresh = freshPlugins.items.find(n => decode(src,n)?.options?.providerID === 'llamacpp');
    modelNode = memberOf(memberOf(fresh,'options').value,'models').value;
  }
  return src;
})];

const receipt = {changed:[], parser_sha256:hash(parserText), no_models_loaded:true,
  preserved:'Every original byte outside appended model/mapping spans; Strata,9B,defaults,credentials,MCP unchanged'};
if (staged.some(x=>x.before!==x.after) && fs.existsSync(payload.receipt))
  throw new Error('Registration receipt already exists; preserve original before mutation');
if (process.argv.includes('--idle-service')) assertIdle();
for (const item of staged) {
  if (item.before === item.after) continue;
  if (fs.readFileSync(item.file,'utf8') !== item.before) throw new Error('Configuration changed concurrently');
  const tmp = item.file + '.hey-dummy-' + process.pid + '.tmp';
  let created = false;
  try {
    fs.writeFileSync(tmp,item.after,{flag:'wx',mode:item.mode}); created = true;
    const fd = fs.openSync(tmp,'r'); try { fs.fsyncSync(fd); } finally { fs.closeSync(fd); }
    if (fs.readFileSync(item.file,'utf8') !== item.before) throw new Error('Configuration changed before commit');
    fs.renameSync(tmp,item.file); created = false;
  } finally { if (created) fs.unlinkSync(tmp); }
  receipt.changed.push({file:item.file, before_sha256:hash(item.before), after_sha256:hash(item.after),
    insertions:item.edits, rollback:'Remove these insertions in reverse order only after checking after_sha256'});
}
if (receipt.changed.length) {
  if (fs.existsSync(payload.receipt)) throw new Error('Registration receipt already exists; preserve it');
  fs.writeFileSync(payload.receipt,JSON.stringify(receipt,null,2)+'\n',{flag:'wx',mode:0o600});
}
console.log(JSON.stringify({changed:receipt.changed.map(x=>x.file), aliases:Object.keys(payload.providerModels),
  bytes_outside_insertions_preserved:true, models_loaded:false}));
