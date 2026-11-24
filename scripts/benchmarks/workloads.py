"""Frozen public task recipes and generated-code admission, extracted unchanged."""
import ast,re

TASKS={
'graph':'''Write only complete Python code, no markdown, defining shortest_paths(graph, source) and topological_sort(graph).
shortest_paths takes a dict mapping strings to lists of (neighbor, nonnegative integer weight) pairs. Include vertices that appear only as neighbors. Return distances for reachable vertices only, including source at zero even if absent from graph. Reject any negative edge anywhere with ValueError, even if unreachable from source. Preserve inputs.
topological_sort takes a dict mapping strings to lists of neighbor strings. Include vertices appearing only as neighbors. Return the lexicographically smallest valid topological ordering; duplicate edges must work. Raise ValueError for any cycle, including a self-loop. Empty input returns []. Preserve inputs. No examples or explanations.''',
'cache':'''Write only complete Python code, no markdown, defining LRUCache(capacity) and ExpiringLRUCache(capacity, ttl, clock).
Both expose get(key, default=None), put(key, value), pop(key, default=None), __contains__, __len__, clear. Positive integer capacity required; otherwise ValueError. get and put refresh access recency; contains, pop and len do not. Exceeding capacity evicts least recently used live entry. Do not treat stored None as missing.
ExpiringLRUCache uses the injected zero-argument clock. A finite positive ttl is required; otherwise ValueError. put sets or renews expiry to now+ttl, get never renews it. Expiry is inclusive: expired when now>=expiry. Every get/put/pop/contains/len operation samples the clock exactly once and purges ALL expired entries before doing its operation, regardless of access order. Preserve live recency when purging. clear empties it. No examples or explanations.'''
}

def source_registry(n,keys,task):
    lines=['Read this synthetic source registry; preserve its three CONTEXT_KEY constants.']
    for j in range(n):
        if j in (1,n//2,n-2):
            k=(1,n//2,n-2).index(j);lines.append(f'CONTEXT_KEY_{k+1} = "{keys[k]}"')
        lines.append(f'def registry_{j:06d}(x):\n    """Entry {j}: validate input and preserve ordinary request order."""\n    return (x + {j%997}) % {j%43+1}\n')
    return '\n'.join(lines)+'\n\n'+TASKS[task]+'\nAlso include CONTEXT_KEYS as a tuple of the three exact strings at CONTEXT_KEY_1, CONTEXT_KEY_2, CONTEXT_KEY_3 in order.'

def safe_code(text):
    code=re.sub(r'^```(?:python)?\s*|\s*```$', '',text.strip());tree=ast.parse(code)
    for node in ast.walk(tree):
        if isinstance(node,(ast.Import,ast.ImportFrom)):
            names=[x.name for x in node.names] if isinstance(node,ast.Import) else [node.module]
            if any(x not in ('heapq','collections','math') for x in names):raise ValueError('Unexpected import')
        if isinstance(node,ast.Name) and (node.id.startswith('__') or node.id in ('eval','exec','open','compile','globals','locals','input','breakpoint','vars','getattr','setattr','delattr')):raise ValueError('Unexpected executable authority')
        if isinstance(node,ast.Attribute) and node.attr.startswith('__'):raise ValueError('Dunder attribute forbidden')
    return code
