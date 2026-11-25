"""CPU-only native fixture Location regression; no OpenCode server or model."""

import ast
import json
import os
from pathlib import Path
import subprocess
import shutil
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "benchmarks"))
import native_fixture


class NativeFixtureTests(unittest.TestCase):
    def test_strict_final_contract_is_additive_scoped_and_does_not_inject_the_marker(
        self,
    ):
        source = Path(__file__).resolve().parents[1] / "benchmarks/agentic9b_screen.py"
        scope = {"json": json}
        for node in ast.parse(source.read_text()).body:
            constant = isinstance(node, ast.Assign) and any(
                isinstance(t, ast.Name)
                and t.id in ("FINAL_CONTRACT_SENTINEL", "FINAL_CONTRACT")
                for t in node.targets
            )
            function = isinstance(node, ast.FunctionDef) and node.name in (
                "model_config",
                "fixture_config",
            )
            if constant or function:
                exec(
                    compile(ast.Module([node], type_ignores=[]), str(source), "exec"),
                    scope,
                )
        with tempfile.TemporaryDirectory(
            dir=os.environ.get("STRATA_TEST_TMP")
        ) as directory:
            root = Path(directory)
            with self.assertRaises(ValueError):
                scope["fixture_config"](root, strict_final_contract=True)
            self.assertEqual(list(root.iterdir()), [])
            scope["fixture_config"](
                root,
                {"registered": "native-id"},
                request_budget=10,
                strict_final_contract=True,
            )
            config = json.loads((root / "opencode.json").read_text())
            text = (root / "final-response-contract.md").read_text()
            self.assertEqual(config["instructions"], ["final-response-contract.md"])
            self.assertIn(scope["FINAL_CONTRACT_SENTINEL"], text)
            self.assertIn("Thinking stays enabled", text)
            self.assertNotIn("CONTEXT_KEY_", text)
            plugin = (root / "goal-stub/index.js").read_text()
            self.assertIn(
                "Declared final-response contract missing from actual wire context",
                plugin,
            )
            self.assertIn("JSON.stringify(b.messages??[]).includes(", plugin)
            self.assertFalse(config["snapshots"])

    @unittest.skipUnless(
        shutil.which("node"), "Node required for generated fixture-hook checks"
    )
    def test_generated_hooks_refuse_escape_and_eleventh_request_without_a_model(self):
        source = Path(__file__).resolve().parents[1] / "benchmarks/agentic9b_screen.py"
        scope = {"json": json}
        cases = []
        for node in ast.parse(source.read_text()).body:
            constant = isinstance(node, ast.Assign) and any(
                isinstance(t, ast.Name)
                and t.id in ("FINAL_CONTRACT_SENTINEL", "FINAL_CONTRACT")
                for t in node.targets
            )
            function = isinstance(node, ast.FunctionDef) and node.name in (
                "model_config",
                "fixture_config",
            )
            if constant or function:
                exec(
                    compile(ast.Module([node], type_ignores=[]), str(source), "exec"),
                    scope,
                )
        for strict in (False, True):
            with tempfile.TemporaryDirectory(
                dir=os.environ.get("STRATA_TEST_TMP")
            ) as directory:
                root = Path(directory)
                scope["fixture_config"](
                    root,
                    {"registered-alias": "native-id"},
                    request_budget=10,
                    strict_final_contract=strict,
                )
                code = "\n".join(
                    line
                    for line in (root / "goal-stub/index.js").read_text().splitlines()
                    if not line.startswith("import ")
                ).replace("export default", "return")
                cases.append(
                    {
                        "code": code,
                        "strict": strict,
                        "sentinel": scope["FINAL_CONTRACT_SENTINEL"],
                    }
                )
        probe = r"""import assert from 'node:assert/strict';
import {posix} from 'node:path';import {readFileSync} from 'node:fs';
const cases=JSON.parse(readFileSync(0,'utf8'));
for(const {code:source,strict,sentinel} of cases){
const writes=[],hooks={};
const Plugin={define:x=>x},goalRpc={},appendFileSync=(p,text)=>writes.push({p,text}),realpathSync=p=>p;
process.env.PWD='/fixture';
const ctx={location:{directory:'/fixture'},rpc:{register:async()=>({dispose(){}})},
 session:{hook:async(n,fn)=>{(hooks[n]??=[]).push(fn)}},tool:{hook:async(n,fn)=>{hooks['tool.'+n]=[fn]}},
 shell:{hook:async(n,fn)=>{hooks['shell.'+n]=[fn]}},plugin:{list:async()=>({data:[{id:'agentic9b-private-screen'}]})},mcp:{list:async()=>({data:[]})}};
const plugin=new Function('Plugin','goalRpc','appendFileSync','realpathSync','resolve',source)(Plugin,goalRpc,appendFileSync,realpathSync,posix.resolve);
await plugin.setup(ctx);const tool=hooks['tool.execute.before'][0];
tool({tool:'read',input:{path:'/fixture/README.md'}});tool({tool:'write',input:{path:'events.py'}});
for(const e of [{tool:'read',input:{path:'/etc/hostname'}},{tool:'write',input:{path:'test_events.py'}},
 {tool:'shell',input:{command:'pwd'}},{tool:'execute',input:{code:'fetch("https://example.com")'}}])assert.throws(()=>tool(e));
const missing={clone:()=>({json:async()=>({model:'native-id'})})};
if(strict){
 await assert.rejects(async()=>{for(const fn of hooks['http.request'])await fn({request:missing,model:{providerID:'llamacpp',id:'registered-alias'},kind:'primary'})},/final-response contract missing/);
 assert.equal(writes.filter(x=>x.p.endsWith('/route.jsonl')).length,0);
 assert.equal(writes.filter(x=>x.p.endsWith('/fixture-dispatch-context.jsonl')).length,0);
}
const request={clone:()=>({json:async()=>({model:'native-id',messages:[{role:'system',content:sentinel}]})})};
for(let i=0;i<10;i++)for(const fn of hooks['http.request'])await fn({request,model:{providerID:'llamacpp',id:'registered-alias'},kind:'primary'});
await assert.rejects(async()=>{for(const fn of hooks['http.request'])await fn({request,model:{providerID:'llamacpp',id:'registered-alias'},kind:'primary'})},/budget exhausted/);
assert.equal(writes.filter(x=>x.p.endsWith('/route.jsonl')).length,10);
assert.deepEqual(writes.filter(x=>x.p.endsWith('/fixture-dispatch-context.jsonl')).map(x=>JSON.parse(x.text).sequence),[1,2,3,4,5,6,7,8,9,10]);
ctx.location.directory='/outside';await assert.rejects(()=>plugin.setup(ctx),/Location\/PWD mismatch/);
}
console.log('SCOPE_AND_REQUEST_BUDGET_PASSED');"""
        result = subprocess.run(
            ["node", "--input-type=module", "-e", probe],
            input=json.dumps(cases),
            capture_output=True,
            text=True,
            timeout=15,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("SCOPE_AND_REQUEST_BUDGET_PASSED", result.stdout)

    def test_pwd_and_cwd_are_both_fixture_without_changing_parent_environment(self):
        with tempfile.TemporaryDirectory(dir=os.environ.get("STRATA_TEST_TMP")) as temp:
            root = Path(temp).resolve()
            parent = {"PWD": "/unrelated/repository", "KEEP": "preserved"}
            env = native_fixture.environment(root, parent)
            self.assertEqual(parent["PWD"], "/unrelated/repository")
            self.assertEqual(env["KEEP"], "preserved")
            self.assertEqual(env["PWD"], str(root))
            self.assertEqual(env["TMPDIR"], str(root / "tmp"))
            result = subprocess.run(
                [
                    sys.executable,
                    "-B",
                    "-c",
                    'import os;from pathlib import Path;assert Path.cwd()==Path(os.environ["PWD"])',
                ],
                cwd=root,
                env=env,
                capture_output=True,
                text=True,
                timeout=10,
            )
            self.assertEqual(result.returncode, 0, result.stderr)

    def test_drive_mapping_is_not_redirected_between_drives(self):
        self.assertEqual(
            native_fixture.wsl_path(r"H:\AgentArtifacts\fixture"),
            "/mnt/h/AgentArtifacts/fixture",
        )
        self.assertEqual(
            native_fixture.wsl_path(r"D:\Codex\fixture"), "/mnt/d/Codex/fixture"
        )
        for path in (
            "relative",
            r"H:relative",
            r"\\server\share\fixture",
            r"H:\owned\..\other",
        ):
            with self.assertRaises(ValueError):
                native_fixture.wsl_path(path)


if __name__ == "__main__":
    unittest.main()
