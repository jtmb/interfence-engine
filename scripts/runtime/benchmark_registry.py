"""Model-agnostic suite/protocol extension points. No model IDs or inventory caps."""
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation
import json
import math
import re


def finite(value):
    return float(value) if type(value) in (int,float) and math.isfinite(value) and value>=0 else None


@dataclass(frozen=True)
class Suite:
    id: str
    name: str
    description: str
    make_prompt: object
    evaluate: object = None
    dataset: str | None = None
    max_samples: int = 100
    count_label: str = 'Questions/model'
    requirements: tuple = ('text_chat',)

    def document(self):
        return {'id':self.id,'name':self.name,'description':self.description,'dataset':self.dataset,
                'max_samples':self.max_samples,'count_label':self.count_label,
                'requirements':list(self.requirements),'scored':self.evaluate is not None}


SUITES = {}
ADAPTERS = {}


def register_suite(suite):
    if suite.id in SUITES: raise ValueError('Benchmark suite already registered: '+suite.id)
    SUITES[suite.id]=suite


def register_adapter(adapter):
    if adapter.engine in ADAPTERS: raise ValueError('Benchmark adapter already registered: '+adapter.engine)
    ADAPTERS[adapter.engine]=adapter


@dataclass(frozen=True)
class OpenAIChatAdapter:
    """Implement another adapter for another wire protocol, not another model name."""
    engine: str
    route: str = '/v1/chat/completions'
    capabilities: dict = field(default_factory=lambda:{'text_chat':True,'thinking_control':True})
    extra_parameters: tuple = ('top_k','min_p','repeat_penalty','cache_prompt','timings_per_token')

    def model_capabilities(self, profile):
        metadata=profile.get('benchmark') or {}
        if not isinstance(metadata,dict):raise ValueError('Benchmark metadata must be an object')
        overrides=metadata.get('capabilities',profile.get('capabilities') or {})
        if not isinstance(overrides,dict): raise ValueError('Model capabilities must be an object')
        return {**self.capabilities,**{key:value for key,value in overrides.items() if type(value) is bool}}

    def parameters(self, profile, protocol):
        metadata=profile.get('benchmark') or {}
        limits=profile.get('limit') or {}
        if not isinstance(metadata,dict) or not isinstance(limits,dict):raise ValueError('Model capability limits must be objects')
        limit=metadata.get('max_output_tokens',limits.get('output'))
        if limit is not None and (type(limit) is not int or limit<1):
            raise ValueError('Model output capability must be a positive integer')
        parameters={key:protocol[key] for key in ('temperature','top_p','seed','presence_penalty','frequency_penalty')}
        parameters.update(stream=True,stream_options={'include_usage':True},
                          max_tokens=min(protocol['max_tokens'],limit) if limit else protocol['max_tokens'])
        extensions={'top_k':protocol['top_k'],'min_p':protocol['min_p'],
                    'repeat_penalty':protocol['repeat_penalty'],'cache_prompt':bool(protocol.get('cache_prompt',False)),'timings_per_token':True}
        parameters.update({key:extensions[key] for key in self.extra_parameters if key in extensions})
        if self.model_capabilities(profile).get('thinking_control') is True:
            parameters['chat_template_kwargs']={'enable_thinking':protocol['thinking']}
        return parameters

    def payload(self, model, text, profile, protocol):
        return {'model':model,'messages':[{'role':'user','content':text}],**self.parameters(profile,protocol)}

    def event(self, value):
        if value.get('error'): raise RuntimeError('Backend reported an inference error')
        content='';reasoning='';finish=None
        for choice in value.get('choices',[]):
            delta=choice.get('delta') or {}
            content+=delta.get('content') or '';reasoning+=delta.get('reasoning_content') or ''
            if choice.get('finish_reason') is not None: finish=choice['finish_reason']
        timing=value.get('timings') or {};stats=value.get('stats') or {};usage=value.get('usage') or {}
        native=finite(timing.get('predicted_n'));used=finite(usage.get('completion_tokens'))
        tokens=native if native is not None else used
        milliseconds=finite(timing.get('predicted_ms'));rate=finite(stats.get('tokens_per_second'))
        seconds=(milliseconds/1000 if milliseconds not in (None,0) else tokens/rate if tokens and rate else None)
        return {'request_id':value.get('id'),'content':content,'reasoning':reasoning,'finish':finish,
            'native_tokens':native,'usage_tokens':used,'output_tokens':tokens,'decode_seconds':seconds,
            'prompt_tokens':finite(usage.get('prompt_tokens')),
            'prefill_tps':finite(timing.get('prompt_per_second',stats.get('prompt_tokens_per_second'))),
            'cache_n':finite(timing.get('cache_n')),'prompt_n':finite(timing.get('prompt_n')),
            'prompt_ms':finite(timing.get('prompt_ms')),'predicted_n':finite(timing.get('predicted_n')),
            'predicted_ms':finite(timing.get('predicted_ms')),
            'predicted_per_second':finite(timing.get('predicted_per_second')),
            'draft_n':finite(timing.get('draft_n')),'draft_n_accepted':finite(timing.get('draft_n_accepted'))}

    def events(self, response, check):
        pending=b'';total=0
        while block:=response.read1(16384):
            check();total+=len(block)
            if total>4*1024*1024:raise RuntimeError('Bounded benchmark response exceeded')
            pending+=block
            while b'\n' in pending:
                line,pending=pending.split(b'\n',1)
                if not line.startswith(b'data:'):continue
                data=line[5:].strip()
                if data==b'[DONE]':continue
                yield self.event(json.loads(data))


def adapter_for(profile):
    engine=profile.get('engine') or 'strata'
    return ADAPTERS.get(engine.lower()) if isinstance(engine,str) else None


def incompatible_reason(suite, capabilities):
    missing=[key for key in suite.requirements if capabilities.get(key) is not True]
    return 'Requires capability: '+', '.join(missing) if missing else None


def choice_score(text,target):
    match=re.fullmatch(r'(?:Answer:\s*)?\(?([ABCD])\)?[.\s]*',text.strip(),re.I)
    return bool(match and match[1].upper()==target)


def number_score(text,target):
    match=re.search(r'####\s*(-?\d[\d,]*(?:\.\d+)?)\s*$',text.strip())
    if not match: return False
    try: return Decimal(match[1].replace(',',''))==Decimal(target.replace(',',''))
    except InvalidOperation: return False


def ok_score(text,target):
    return text.strip().upper().startswith('OK')


PROMPT_CACHE_TEXT = ('''Implement a bounded interval merger.

def merge_intervals(intervals):
    if not intervals:
        return []
    intervals.sort(key=lambda pair: pair[0])
    merged = [intervals[0]]
    for start, end in intervals[1:]:
        last_start, last_end = merged[-1]
        if start <= last_end:
            merged[-1] = (last_start, max(last_end, end))
        else:
            merged.append((start, end))
    return merged

Explain the half-open contract, endpoint handling and complexity.

''') * 120


register_suite(Suite('speed-v1','Generation performance',
    'Natural text completion; raw reasoning-inclusive native speed, not a correctness benchmark.',
    lambda task:'Explain how hash tables handle collisions and resizing, with a worked example, complexity analysis, and practical tradeoffs. Finish your explanation naturally.',
    max_samples=10,count_label='Repeats/model'))
register_suite(Suite('mmlu-0shot-v1','MMLU · generated answer',
    'Seed-42 test sample, 0-shot, greedy generated-choice accuracy; not canonical 5-shot log-likelihood MMLU.',
    lambda task:task['question']+'\n\n'+'\n'.join(f'{letter}. {choice}' for letter,choice in zip('ABCD',task['choices']))+'\n\nThink as needed, then put only the letter A, B, C, or D in your final answer.',
    choice_score,'mmlu'))
register_suite(Suite('gsm8k-0shot-v1','GSM8K · exact answer',
    'Seed-42 test sample, 0-shot, greedy final-number exact match; not a full leaderboard evaluation.',
    lambda task:task['question']+'\n\nSolve the problem. End your final answer with #### followed by the numerical answer.',
    number_score,'gsm8k'))
register_suite(Suite('prompt-cache-v1','Prompt cache · multi-turn TTFT',
    'Repeats one long identical prompt. Turn 1 is cold; later turns must reuse the cached prefix. Reports TTFT, prefill and OK correctness for each turn.',
    lambda task:'Context:\n'+PROMPT_CACHE_TEXT+'\nReply with exactly OK.',
    ok_score,max_samples=4,count_label='Turns/model'))
for engine in ('strata','llamacpp','lmstudio'):
    register_adapter(OpenAIChatAdapter(engine))
