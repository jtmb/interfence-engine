"""Bounded Linux metadata for one private client session; no memory-page reads."""
import json
import os
from pathlib import Path
import subprocess
import time


def process_stat(text):
    fields=text.rsplit(') ',1)[1].split()
    return {'state':fields[0],'pgid':int(fields[2]),'sid':int(fields[3]),'start_ticks':fields[19]}


def memory_status(text):
    wanted={'VmRSS','VmHWM','VmSize','VmSwap','RssAnon','RssFile','RssShmem'};result={}
    for line in text.splitlines():
        key,_,value=line.partition(':')
        if key not in wanted:continue
        parts=value.split()
        if len(parts)!=2 or parts[1]!='kB' or not parts[0].isdecimal():
            raise ValueError('Invalid Linux client memory metadata')
        result[key+'_bytes']=int(parts[0])*1024
    if 'VmRSS_bytes' not in result:raise ValueError('Client RSS unavailable')
    return result


def sample(owner,proc=Path('/proc')):
    root=proc/str(owner['pid']);actual=process_stat((root/'stat').read_text())
    if any(str(actual[key])!=str(owner[key]) for key in ('start_ticks','pgid','sid')):
        raise RuntimeError('Private client session identity changed')
    if owner['sid']!=owner['pid'] or owner['pgid']!=owner['pid']:
        raise RuntimeError('Private session ownership not established')
    if actual['state']=='Z':raise ProcessLookupError('Private client has exited')
    rows=[];scanned=0;unreadable=0
    for path in proc.iterdir():
        if not path.name.isdecimal():continue
        scanned+=1
        if scanned>8192:raise RuntimeError('Bounded process scan exceeded')
        try:
            identity=process_stat((path/'stat').read_text())
            if identity['sid']!=owner['sid'] or identity['state']=='Z':continue
            values=memory_status((path/'status').read_text())
            after=process_stat((path/'stat').read_text())
            if any(after[key]!=identity[key] for key in ('start_ticks','pgid','sid')):
                raise RuntimeError('Client descendant identity changed during read')
            if after['state']=='Z':continue
            rows.append({'pid':int(path.name),**identity,**values})
            if len(rows)>32:raise RuntimeError('Bounded private descendant count exceeded')
        except (FileNotFoundError,ProcessLookupError):continue
        except PermissionError:unreadable+=1
    after=process_stat((root/'stat').read_text())
    if any(after[key]!=actual[key] for key in ('start_ticks','pgid','sid')):raise RuntimeError('Client root changed during read')
    if after['state']=='Z':raise ProcessLookupError('Private client has exited')
    if not any(row['pid']==owner['pid'] for row in rows):raise RuntimeError('Private client root missing')
    return {'at_epoch':time.time(),'at_monotonic':time.monotonic(),'processes':rows,
        'session_rss_sum_bytes':sum(row['VmRSS_bytes'] for row in rows),'unreadable_processes':unreadable,
        'caveat':'Session RSS sums may count shared pages more than once; not Windows host commitment or GPU charge.'}


def observe(child,directory,owner,*,interval=1.,maximum_seconds=610):
    if not .02<=interval<=2 or not 0<maximum_seconds<=610:
        raise ValueError('Explicit finite client observation required')
    directory=Path(directory);path=directory/'client-memory.jsonl';started=time.monotonic()
    summary={'status':'failed','identity':{k:owner[k] for k in ('pid','start_ticks','pgid','sid')},
        'samples':0,'peak_session_rss_sum_bytes':0,'reads_page_contents':False,'memory_mutations':False}
    try:
        with path.open('x',encoding='utf-8') as stream:
            while child.poll() is None:
                if time.monotonic()-started>maximum_seconds or summary['samples']>=640:
                    raise RuntimeError('Finite private-client observation bound exceeded')
                try:row=sample(owner)
                except (FileNotFoundError,ProcessLookupError):
                    if child.poll() is not None:break
                    raise
                text=json.dumps(row,separators=(',',':'))+'\n'
                if stream.tell()+len(text.encode())>2*2**20:raise RuntimeError('Private-client metadata output bound exceeded')
                stream.write(text);stream.flush();summary['samples']+=1
                summary['peak_session_rss_sum_bytes']=max(summary['peak_session_rss_sum_bytes'],row['session_rss_sum_bytes'])
                try:child.wait(timeout=interval)
                except subprocess.TimeoutExpired:pass
        summary.update(status='observed_client_exit',client_exit=child.returncode)
        return child.returncode
    except BaseException as error:summary['error']=type(error).__name__+': '+str(error);raise
    finally:
        summary['wall_seconds']=time.monotonic()-started
        with (directory/'client-memory-summary.json').open('x') as stream:json.dump(summary,stream,indent=2)
