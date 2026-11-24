"""Bounded OpenAI-compatible SSE transport; no model lifecycle or configuration."""
import http.client
import json
import math
import socket
import threading
import time


class StreamFailure(RuntimeError):
    def __init__(self,message,partial):
        super().__init__(message)
        self.partial=partial


def failure_message(error,expired):
    if expired:return 'Absolute stream deadline reached'
    if isinstance(error,TimeoutError):return 'Stream timeout (absolute deadline remains enforced): '+str(error)
    return str(error)


def post_stream(port,key,body,timeout,*,host='127.0.0.1',max_bytes=8*2**20,observe=None):
    if isinstance(timeout,bool) or not math.isfinite(timeout) or timeout<=0:
        raise ValueError('A finite positive stream deadline is required')
    if type(max_bytes) is not int or max_bytes<=0:raise ValueError('A positive stream byte bound is required')
    if observe is not None:observe('before_request')
    connection=http.client.HTTPConnection(host,port,timeout=timeout)
    started=time.monotonic();ended=threading.Event();expired=threading.Event()
    captured=[];response=None
    result={'request_id':None,'ttft_seconds':None,'content':'','reasoning':'',
        'finish':None,'usage':{},'timings':{},'received_bytes':0,'started_monotonic':started}

    def watch():
        if ended.wait(timeout):return
        expired.set()
        for sock in captured:
            try:sock.shutdown(socket.SHUT_RDWR)
            except OSError:pass

    watcher=threading.Thread(target=watch,name='bounded-sse-deadline',daemon=True)
    watcher.start()
    try:
        connection.connect();captured.append(connection.sock)
        if expired.is_set():raise TimeoutError('Absolute stream deadline reached')
        connection.request('POST','/v1/chat/completions',json.dumps(body),
            {'Content-Type':'application/json','Authorization':'Bearer '+key})
        response=connection.getresponse()
        if response.status!=200:raise RuntimeError('HTTP '+str(response.status)+': '+response.read(2048).decode('utf-8','replace'))
        while True:
            if expired.is_set() or time.monotonic()-started>=timeout:
                raise TimeoutError('Absolute stream deadline reached')
            line=response.readline(max_bytes-result['received_bytes']+1)
            result['received_bytes']+=len(line)
            if result['received_bytes']>max_bytes:raise RuntimeError('Stream byte bound exceeded')
            if not line:break
            if not line.startswith(b'data:'):continue
            data=line[5:].strip()
            if data==b'[DONE]':break
            chunk=json.loads(data)
            if chunk.get('error'):raise RuntimeError('Upstream stream error: '+str(chunk['error'])[:400])
            identity=chunk.get('id')
            if identity:
                if result['request_id'] and identity!=result['request_id']:raise RuntimeError('Stream request identity changed')
                result['request_id']=identity
            result['usage']=chunk.get('usage') or result['usage']
            result['timings']=chunk.get('timings') or result['timings']
            for choice in chunk.get('choices',[]):
                delta=choice.get('delta') or {}
                for field,target in (('content','content'),('reasoning_content','reasoning')):
                    text=delta.get(field) or ''
                    if text and result['ttft_seconds'] is None:
                        result['first_token_monotonic']=time.monotonic();result['ttft_seconds']=result['first_token_monotonic']-started
                        if observe is not None:observe('first_token')
                    result[target]+=text
                result['finish']=choice.get('finish_reason') or result['finish']
        if expired.is_set():raise TimeoutError('Absolute stream deadline reached')
        if not result['finish']:raise RuntimeError('Incomplete stream: no terminal finish reason')
        if not result['request_id']:raise RuntimeError('Incomplete stream: no request identity')
        result['finished_monotonic']=time.monotonic();result['wall_seconds']=result['finished_monotonic']-started
        if observe is not None:observe('after_request')
        return result
    except BaseException as error:
        message=failure_message(error,expired.is_set())
        result.update(wall_seconds=time.monotonic()-started,error=message[:600])
        raise StreamFailure(message,result) from error
    finally:
        ended.set();watcher.join(timeout=1)
        if response:response.close()
        connection.close()
