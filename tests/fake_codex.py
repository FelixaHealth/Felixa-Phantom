"""A stand-in for the `codex` program (OpenAI Codex), for tests. It answers `codex exec ... -` the way the real one is asked to: the prompt comes on stdin,
the last message goes to the file named by --output-last-message. The answer comes from the fake model server (tests/fake_ollama.py) over its Claude-shaped
route, and every call is written to FAKE_CODEX_LOG so a test can see how it was run. This is not the real program: the real one has not been run here.
"""
import json
import os
import sys
import urllib.request

MARKER = '\n\nThe text to read follows.'


def main():
    args = sys.argv[1:]
    value = lambda flag: args[args.index(flag) + 1] if flag in args else None      # noqa: E731
    text = sys.stdin.read()
    with open(os.environ['FAKE_CODEX_LOG'], 'a') as log:
        log.write(json.dumps({'args': args, 'cwd': os.getcwd(), 'stdin': text,
                              'has_api_key': any(k in os.environ for k in ('OPENAI_API_KEY', 'FELIXA_OPENAI_API_KEY', 'CODEX_API_KEY'))}) + '\n')
    mode = os.environ.get('FAKE_CODEX_MODE', 'ok')
    if mode == 'old' and '--ephemeral' in args:
        print("error: unexpected argument '--ephemeral' found", file=sys.stderr)
        sys.exit(2)
    if mode == 'notsignedin':
        print('Not logged in. Run codex login', file=sys.stderr)
        sys.exit(1)
    if mode == 'limit':
        print('You have hit your usage limit', file=sys.stderr)
        sys.exit(1)
    system, _, content = text.partition(MARKER)
    body = {'model': 'x', 'system': system, 'messages': [{'role': 'user', 'content': content.split('\n\n', 1)[-1] if _ else text}]}
    request = urllib.request.Request(os.environ['FAKE_CODEX_URL'] + '/v1/messages', data=json.dumps(body).encode(),
                                     headers={'content-type': 'application/json', 'x-api-key': os.environ['FAKE_CODEX_KEY']})
    with urllib.request.urlopen(request) as response:
        answer = json.load(response)
    with open(value('--output-last-message'), 'w') as out:
        out.write(answer['content'][0]['text'])


main()
