"""CPU-only reproduction against the installed Strata frontend, without inference."""
import argparse
import json
from pathlib import Path
import sys


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--control-root', type=Path, required=True)
    args = parser.parse_args()
    sys.path.insert(0, str(args.control_root.resolve()))
    from serve.frontend import OutputParser

    tools = [{'name': 'execute', 'parameters': {'type': 'object', 'properties': {'code': {'type': 'string'}}}},
             {'name': 'shell', 'parameters': {'type': 'object', 'properties': {'command': {'type': 'string'}}}}]
    code = 'return await tools.opencode.session_move({directory:"/public/fixture"});'
    wrong = '<tool_call>\n<function=tools.opencode>\n<parameter=code>\n' + code + '\n</parameter>\n</function>\n</tool_call>'
    corrected = wrong.replace('<function=tools.opencode>', '<function=execute>')
    results = []
    for name, value in [('namespace-as-top-level', wrong), ('execute-wrapper', corrected)]:
        output = OutputParser(thinking=False, tools=tools, stream_tools=True, declared_only=True)
        events = []
        for char in value:
            events.extend(output.feed(char))
        events.extend(output.finish('stop'))
        calls = [e.call for e in events if e.kind == 'tool_call']
        text = ''.join(e.text or '' for e in events if e.kind == 'content')
        if name == 'namespace-as-top-level':
            assert not calls and text == wrong and output.unread == 1
        else:
            assert len(calls) == 1 and calls[0].name == 'execute' and calls[0].arguments == {'code': code}
            assert not text.strip()
        results.append({'case': name, 'calls': len(calls), 'unread': output.unread, 'passed': True})
    print(json.dumps({'cases': results, 'GPUInitialized': False, 'realInference': False}))


if __name__ == '__main__':
    main()
