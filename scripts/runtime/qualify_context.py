"""One bounded long-context recall check for a local OpenAI-compatible server.

The document is synthetic and deterministic. It is about 3,000 tokens, inside
the declared 4,096-token qualification context, so the prompt + answer stay in
the pinned profile instead of borrowing a larger context.
"""
import json
import sys
import time
import urllib.request

NEEDLE = 'The verification code is SILVER-FOX-731.'
FILLER = ('Line {n}: the maintenance log records a routine check of valve {n}, '
          'a pressure reading of {p} kPa, and no outstanding fault for this station.')


def document(lines=80):
    rows = []
    for number in range(1, lines + 1):
        if number == 50:
            rows.append(NEEDLE)
        rows.append(FILLER.format(n=number, p=100 + number % 40))
    return '\n'.join(rows)


def main():
    base, model, output = sys.argv[1:4]
    text = document()
    messages = [
        {'role': 'user', 'content': 'Read the maintenance log below and answer the question with the exact code only.\n\n' + text +
         '\n\nQuestion: what verification code appears in the document?'},
    ]
    body = json.dumps({'model': model, 'messages': messages, 'temperature': 0,
                       'max_tokens': 900, 'stream': False}).encode()
    request = urllib.request.Request(base.rstrip('/') + '/v1/chat/completions', data=body,
                                     headers={'Content-Type': 'application/json'})
    started = time.monotonic()
    try:
        with urllib.request.urlopen(request, timeout=1800) as response:
            answer = json.loads(response.read())
        choice = (answer.get('choices') or [{}])[0]
        message = choice.get('message') or {}
        result = {'finish_reason': choice.get('finish_reason'), 'content': message.get('content'),
                  'reasoning_chars': len(message.get('reasoning_content') or ''),
                  'usage': answer.get('usage'), 'timings': answer.get('timings'),
                  'wall_s': round(time.monotonic() - started, 3),
                  'document_characters': len(text), 'needle_present': NEEDLE in text}
    except Exception as error:  # noqa: BLE001 - preserve the failure
        detail = ''
        try:
            detail = error.read().decode(errors='replace')[:500]
        except Exception:  # noqa: BLE001 - the body may be absent
            pass
        result = {'error': type(error).__name__ + ': ' + str(error), 'detail': detail,
                  'wall_s': round(time.monotonic() - started, 3)}
    print(json.dumps(result, ensure_ascii=False))
    with open(output, 'w', encoding='utf-8') as stream:
        json.dump(result, stream, indent=2, ensure_ascii=False)


if __name__ == '__main__':
    main()
