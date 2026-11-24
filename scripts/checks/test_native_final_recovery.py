"""Execute generated pre-idle hook with native-shaped stubs; no model/server."""
import ast
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest


class FinalRecoveryTests(unittest.TestCase):
    @unittest.skipUnless(shutil.which('node'),'Existing Node required')
    def test_initial_review_uses_identical_text_without_changing_the_system_after_tools(self):
        source=Path(__file__).resolve().parents[1]/'benchmarks/agentic9b_screen.py';scope={'json':json}
        for node in ast.parse(source.read_text()).body:
            constant=isinstance(node,ast.Assign) and any(isinstance(t,ast.Name) and
                t.id in ('FINAL_CONTRACT_SENTINEL','FINAL_CONTRACT') for t in node.targets)
            function=isinstance(node,ast.FunctionDef) and node.name in ('model_config','fixture_config')
            if constant or function:exec(compile(ast.Module([node],type_ignores=[]),str(source),'exec'),scope)
        with tempfile.TemporaryDirectory(dir=os.environ.get('STRATA_TEST_TMP')) as directory:
            root=Path(directory);scope['fixture_config'](root,{'selected':'native-id'},request_budget=10,
                strict_final_contract=True,final_correction=True,contract_review=True,review_placement='initial-system')
            contract=(root/'final-response-contract.md').read_text()
            from native_final_recovery import REVIEW_TEXT
            self.assertEqual(contract.count(REVIEW_TEXT),1)
            code='\n'.join(line for line in (root/'goal-stub/index.js').read_text().splitlines()
                if not line.startswith('import ')).replace('export default','return')
        probe=r'''import assert from 'node:assert/strict';import {readFileSync} from 'node:fs';import {posix} from 'node:path';
const {code,contract}=JSON.parse(readFileSync(0,'utf8')),hooks={},writes=[];
process.env.PWD='/fixture';
const ctx={location:{directory:'/fixture'},rpc:{register:async()=>({dispose(){}})},
 session:{hook:async(n,f)=>{(hooks[n]??=[]).push(f)}},tool:{hook:async(n,f)=>{(hooks['tool.'+n]??=[]).push(f)}},
 shell:{hook:async()=>{}},plugin:{list:async()=>[{id:'agentic9b-private-screen'}]},mcp:{list:async()=>[]}};
const plugin=new Function('Plugin','goalRpc','appendFileSync','realpathSync','resolve',code)(
 {define:x=>x},{},(path,text)=>writes.push({path,text}),p=>p,posix.resolve);
await plugin.setup(ctx);
for(let i=0;i<3;i++){
 const system=[];for(const f of hooks.context??[])await f({sessionID:'s',system});assert.deepEqual(system,[]);
 const body={messages:[{role:'system',content:contract}]},before=JSON.stringify(body);
 for(const f of hooks['http.request'])await f({sessionID:'s',model:{providerID:'llamacpp',id:'selected'},kind:'primary',request:{clone:()=>({json:async()=>body})}});
 assert.equal(JSON.stringify(body),before);
}
const reviews=writes.filter(x=>x.path.endsWith('/final-correction.jsonl')).map(x=>JSON.parse(x.text));
assert.equal(reviews.length,1);assert.equal(reviews[0].sequence,1);assert.equal(reviews[0].placement,'initial-system');
console.log('INITIAL_REVIEW_PREFIX_STABILITY_PASSED');'''
        run=subprocess.run(['node','--input-type=module','-e',probe],input=json.dumps({'code':code,'contract':contract}),
            capture_output=True,text=True,timeout=15)
        self.assertEqual(run.returncode,0,run.stderr)
        self.assertIn('INITIAL_REVIEW_PREFIX_STABILITY_PASSED',run.stdout)

    @unittest.skipUnless(shutil.which('node'),'Existing Node required')
    def test_real_generated_hook_is_bounded_scoped_and_never_rewrites_answers(self):
        source=Path(__file__).resolve().parents[1]/'benchmarks/agentic9b_screen.py';scope={'json':json}
        for node in ast.parse(source.read_text()).body:
            constant=isinstance(node,ast.Assign) and any(isinstance(t,ast.Name) and
                t.id in ('FINAL_CONTRACT_SENTINEL','FINAL_CONTRACT') for t in node.targets)
            function=isinstance(node,ast.FunctionDef) and node.name in ('model_config','fixture_config')
            if constant or function:exec(compile(ast.Module([node],type_ignores=[]),str(source),'exec'),scope)
        with tempfile.TemporaryDirectory(dir=os.environ.get('STRATA_TEST_TMP')) as directory:
            root=Path(directory)
            with self.assertRaises(ValueError):scope['fixture_config'](root,final_correction=True)
            scope['fixture_config'](root,{'selected':'native-id'},request_budget=10,
                strict_final_contract=True,final_correction=True,contract_review=True)
            code='\n'.join(line for line in (root/'goal-stub/index.js').read_text().splitlines()
                if not line.startswith('import ')).replace('export default','return')
        probe=r'''import assert from 'node:assert/strict';
import {posix} from 'node:path';import {readFileSync} from 'node:fs';
const {code,sentinel}=JSON.parse(readFileSync(0,'utf8'));
async function fixture(){
 const writes=[],hooks={},synthetics=[],interrupts=[];let messages=[],system=[];
 const Plugin={define:x=>x},goalRpc={},appendFileSync=(p,text)=>writes.push({p,text}),realpathSync=p=>p;
 const ctx={location:{directory:'/fixture'},rpc:{register:async()=>({dispose(){}})},
  session:{hook:async(n,fn)=>{(hooks[n]??=[]).push(fn)},context:async()=>messages,
   synthetic:async x=>{synthetics.push(x)},interrupt:async x=>interrupts.push(x)},
  tool:{hook:async(n,fn)=>{(hooks['tool.'+n]??=[]).push(fn)}},
  shell:{hook:async(n,fn)=>{(hooks['shell.'+n]??=[]).push(fn)}},
  plugin:{list:async()=>[{id:'agentic9b-private-screen'}]},mcp:{list:async()=>[]}};
 process.env.PWD='/fixture';
 const plugin=new Function('Plugin','goalRpc','appendFileSync','realpathSync','resolve',code)(Plugin,goalRpc,appendFileSync,realpathSync,posix.resolve);
 await plugin.setup(ctx);
 const call=async(n,e)=>{for(const f of hooks[n]??[])await f(e)};
 const dispatch=async()=>{system=[];await call('context',{sessionID:'owned',system});
  await call('http.request',{sessionID:'owned',model:{providerID:'llamacpp',id:'selected'},kind:'primary',
  request:{clone:()=>({json:async()=>({model:'native-id',messages:[{role:'system',content:sentinel+JSON.stringify(system)}]})})}})};
 const test=exit=>call('tool.execute.after',{sessionID:'owned',tool:'shell',input:{command:'python3 -B test_events.py'},
  status:'completed',result:{metadata:{exit},content:[{type:'text',text:exit===0?'EVENT_TESTS_PASSED\n':'AssertionError'}]}});
 const response=(id,text,finish='stop')=>{messages=[{id:'u',type:'user'},
  {id,type:'assistant',finish,content:[{type:'text',text}]}];return messages};
 const idle=(sessionID='owned',background=[])=>call('experimental.idle',{sessionID,background});
 const audit=()=>writes.filter(x=>x.p.endsWith('/final-correction.jsonl')).map(x=>JSON.parse(x.text));
 return {dispatch,test,response,idle,audit,synthetics,interrupts};
}
const marker='NATIVE_CONTRACT_1234567890ABCDEF12345678';
const f=await fixture();await f.dispatch();await f.test(0);
const original=f.response('bad','EVENT_TESTS_PASSED\n\n'+marker),before=JSON.stringify(original);
await f.idle('other');assert.equal(f.synthetics.length,0);
await f.idle('owned',[{kind:'shell'}]);assert.equal(f.synthetics.length,0);
await f.idle();await f.idle();assert.equal(f.synthetics.length,1);
assert.equal(JSON.stringify(original),before);assert.equal(f.synthetics[0].delivery,'steer');
assert.ok(!JSON.stringify(f.synthetics).includes(marker));assert.ok(!code.includes(marker));
assert.equal(f.audit().filter(x=>x.action==='admit').length,1);
await f.dispatch();f.response('good',marker);await f.idle();assert.equal(f.synthetics.length,1);
assert.equal(f.audit().filter(x=>x.action==='review').length,1);
assert.ok(!JSON.stringify(f.audit()).includes(marker));
assert.ok(!code.includes('math.isfinite')&&!code.includes('float("nan")'));
f.response('bad-again','Extra\n'+marker);await assert.rejects(f.idle(),/correction budget exhausted/);
assert.equal(f.interrupts[0].resume,false);
for(const finish of ['length','error','tool-calls']){
 const g=await fixture();await g.dispatch();await g.test(0);g.response('x','Extra\n'+marker,finish);
 await g.idle();assert.equal(g.synthetics.length,0);
}
const failed=await fixture();await failed.dispatch();await failed.test(1);failed.response('x','Extra\n'+marker);
await failed.idle();assert.equal(failed.synthetics.length,0);
const exhausted=await fixture();for(let i=0;i<10;i++)await exhausted.dispatch();await exhausted.test(0);
exhausted.response('x','Extra\n'+marker);await assert.rejects(exhausted.idle(),/correction budget exhausted/);
assert.equal(exhausted.synthetics.length,0);
await assert.rejects(exhausted.dispatch(),/request budget exhausted/);
console.log('NATIVE_FINAL_CORRECTION_BOUNDARIES_PASSED');'''
        run=subprocess.run(['node','--input-type=module','-e',probe],input=json.dumps({'code':code,
            'sentinel':scope['FINAL_CONTRACT_SENTINEL']}),capture_output=True,text=True,timeout=15)
        self.assertEqual(run.returncode,0,run.stderr)
        self.assertIn('NATIVE_FINAL_CORRECTION_BOUNDARIES_PASSED',run.stdout)


if __name__=='__main__':unittest.main()
