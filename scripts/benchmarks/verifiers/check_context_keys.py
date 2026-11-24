"""Read constant bindings only; never execute generated code to check ordered retrieval."""
import ast,json,pathlib
def extract_keys(code):
    bindings={}
    def value(node):
        if isinstance(node,ast.Constant):return node.value
        if isinstance(node,ast.Name):return bindings[node.id]
        if isinstance(node,(ast.Tuple,ast.List)):return tuple(value(x) for x in node.elts)
        raise ValueError('Nonconstant retrieval binding')
    for node in ast.parse(code).body:
        if isinstance(node,ast.Assign):
            try:constant=value(node.value)
            except (KeyError,ValueError):continue
            for target in node.targets:
                if isinstance(target,ast.Name):bindings[target.id]=constant
    return bindings.get('CONTEXT_KEYS')
if __name__=='__main__':
    root=pathlib.Path(r'F:\Lean-AMD');rows=[]
    for receipt in sorted((root/'evidence').glob('strata-tps2-*.json')):
        data=json.loads(receipt.read_text('utf-8-sig'))
        if not isinstance(data,dict) or 'expected_keys' not in data:continue
        for req in data.get('requests',[]):
            path=root/'strata'/f'{data["label"]}-output-{req["i"]}.py'
            if not path.exists():continue
            actual=extract_keys(path.read_text())
            rows.append(dict(label=data['label'],request=req['i'],passed=actual==tuple(data['expected_keys'])))
    result=dict(passed=bool(rows) and all(x['passed'] for x in rows),method='AST constant bindings only; exact tuple equality and order',rows=rows)
    (root/'evidence/strata-tps2-retrieval-audit.json').write_text(json.dumps(result,indent=2))
    print(json.dumps(result))
