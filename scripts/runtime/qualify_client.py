"""Bounded text-only qualification client for one local OpenAI-compatible server.

Usage: python qualify_client.py <base_url> <model_alias> <output.json> [--context 4096]
It sends a deterministic arithmetic task, a three-turn context-retention check and
a short explanatory answer, then records wall time, the server's own timings and
the complete text. No temperature, sampling or context change is made per run.
"""
import json
import sys
import time
import urllib.request

CASES = [
    ('deterministic', [
        {'role': 'user', 'content': 'What is 17 times 23? Answer with only the number.'},
    ], 1200),
    ('context', [
        {'role': 'system', 'content': 'Remember the codeword: HERON-42.'},
        {'role': 'user', 'content': 'Repeat the codeword exactly.'},
        {'role': 'assistant', 'content': 'HERON-42.'},
        {'role': 'user', 'content': 'What codeword did I give you at the start?'},
    ], 1200),
    ('explain', [
        {'role': 'user', 'content': 'In two sentences, explain why the sky appears blue.'},
    ], 1600),
]


def call(base, model, messages, max_tokens, timeout=900):
    body = json.dumps({'model': model, 'messages': messages, 'temperature': 0,
                       'max_tokens': max_tokens, 'stream': False}).encode()
    request = urllib.request.Request(base.rstrip('/') + '/v1/chat/completions', data=body,
                                     headers={'Content-Type': 'application/json'})
    started = time.monotonic()
    with urllib.request.urlopen(request, timeout=timeout) as response:
        answer = json.loads(response.read())
    wall = time.monotonic() - started
    choice = (answer.get('choices') or [{}])[0]
    message = choice.get('message') or {}
    return {'finish_reason': choice.get('finish_reason'),
            'content': message.get('content'),
            'reasoning_chars': len(message.get('reasoning_content') or ''),
            'usage': answer.get('usage'), 'timings': answer.get('timings'),
            'wall_s': round(wall, 3)}


def main():
    base, model, output = sys.argv[1:4]
    results = []
    for name, messages, limit in CASES:
        try:
            result = call(base, model, messages, limit)
        except Exception as error:  # noqa: BLE001 - record the failure, do not hide it
            result = {'error': type(error).__name__ + ': ' + str(error)}
        result['case'] = name
        results.append(result)
        print(json.dumps(result, ensure_ascii=False))
    with open(output, 'w', encoding='utf-8') as stream:
        json.dump(results, stream, indent=2, ensure_ascii=False)


if __name__ == '__main__':
    main()
