"""Opt-in private-fixture pre-idle correction, never a production plugin policy.

The installed V2 plugin typings expose experimental.idle. Public V2 docs omit
that hook; the real native run must verify continuation, not just registration.
"""

JAVASCRIPT=r"""
  let finalOwner=null,finalCorrections=0,finalTestsPassed=false;
  let contractReviewSent=false,contractReviewAt=null;
CONTRACT_REVIEW_HOOK
  const finalSeen=new Set();
  const finalAudit=row=>appendFileSync(root+'/final-correction.jsonl',JSON.stringify(row)+'\n');
  await ctx.session.hook('http.request',async e=>{
    if(e.kind!=='primary')throw new Error('Final correction fixture permits primary requests only');
    const owner=JSON.stringify({sessionID:e.sessionID,model:e.model});
    if(finalOwner!==null&&finalOwner!==owner)throw new Error('Final correction fixture session/model changed');
    finalOwner=owner;
    if(contractReviewAt===sequence+1||INITIAL_REVIEW_CONDITION){
      const body=await e.request.clone().json();
      if(!JSON.stringify(body.messages??[]).includes('PRIVATE FIXTURE CONTRACT REVIEW'))throw new Error('Contract review missing from actual request');
      finalAudit({action:'review',sequence:sequence+1,sessionID:e.sessionID,on_wire:true,placement:REVIEW_PLACEMENT});
      contractReviewSent=true;
      contractReviewAt=null;
    }
  },{providerID:'llamacpp'});
  await ctx.tool.hook('execute.after',e=>{
    if(!finalOwner||JSON.parse(finalOwner).sessionID!==e.sessionID)return;
    if(['write','edit'].includes(e.tool))finalTestsPassed=false;
    if(e.tool==='shell'&&e.input.command==='python3 -B test_events.py'){
      const text=(Array.isArray(e.result?.content)?e.result.content:[])
        .filter(p=>p.type==='text').map(p=>p.text).join('\n');
      finalTestsPassed=e.status==='completed'&&e.result?.metadata?.exit===0&&text.trim()==='EVENT_TESTS_PASSED';
      finalAudit({action:'test',passed:finalTestsPassed,sequence,sessionID:e.sessionID});
    }
  });
  await ctx.session.hook('experimental.idle',async e=>{
    if(!finalOwner||JSON.parse(finalOwner).sessionID!==e.sessionID)return;
    if(!Array.isArray(e.background)||e.background.length)return;
    const messages=await ctx.session.context({sessionID:e.sessionID});
    const assistant=messages.findLast(m=>m.type==='assistant');
    if(!assistant||assistant.finish!=='stop'||assistant.error||assistant.content.some(p=>p.type==='tool'))return;
    if(finalSeen.has(assistant.id))return;
    finalSeen.add(assistant.id);
    const text=assistant.content.filter(p=>p.type==='text').map(p=>p.text).join('').trim();
    const format=/^NATIVE_CONTRACT_[A-F0-9]{24}$/.test(text);
    finalAudit({action:'check',sequence,sessionID:e.sessionID,messageID:assistant.id,format,tests_passed:finalTestsPassed});
    if(format||!finalTestsPassed)return;
    if(finalCorrections>=1||sequence>=FINAL_REQUEST_LIMIT){
      finalAudit({action:'halt',sequence,sessionID:e.sessionID,messageID:assistant.id});
      await ctx.session.interrupt({sessionID:e.sessionID,resume:false});
      throw new Error('Declared final-format correction budget exhausted');
    }
    finalCorrections++;
    finalAudit({action:'admit',sequence,sessionID:e.sessionID,messageID:assistant.id,correction:finalCorrections});
    await ctx.session.synthetic({sessionID:e.sessionID,delivery:'steer',
      text:'The tests have passed, but your final response violated the marker-only format. Correct only the final response: use the marker you already read from read-marker.txt, one line and nothing else. Do not repeat test output or explanations. Do not edit files or rerun tests. Thinking remains enabled.',
      description:'Private fixture: one final-format self-correction',metadata:{nativeFinalCorrection:1}});
  });
"""


REVIEW_TEXT='PRIVATE FIXTURE CONTRACT REVIEW: The visible tests are only a first check. Before finishing, audit your current implementation against EVERY requirement in README.md, not just the supplied examples. Correct any mismatch using only the already permitted files and test command, then verify tests again if you changed code. Do not print the audit. The final response must still be only the marker you read from read-marker.txt. Thinking remains enabled.'

CONTRACT_REVIEW=r"""
  await ctx.session.hook('context',e=>{
    if(!finalOwner||JSON.parse(finalOwner).sessionID!==e.sessionID||!finalTestsPassed||contractReviewSent)return;
    contractReviewSent=true;contractReviewAt=sequence+1;
    e.system.push({type:'text',text:REVIEW_TEXT_LITERAL});
  });
"""


def javascript(request_budget,*,contract_review=False,review_placement='post-test-system'):
    import json
    if type(request_budget) is not int or not 1<=request_budget<=10:
        raise ValueError('Finite final correction needs the existing 1..10 request budget')
    if type(contract_review) is not bool:raise ValueError('Contract review must be explicit')
    if review_placement not in ('post-test-system','initial-system'):raise ValueError('Unknown contract review placement')
    hook=CONTRACT_REVIEW.replace('REVIEW_TEXT_LITERAL',json.dumps(REVIEW_TEXT)) if contract_review and review_placement=='post-test-system' else ''
    return (JAVASCRIPT.replace('FINAL_REQUEST_LIMIT',str(request_budget)).replace('CONTRACT_REVIEW_HOOK',hook)
        .replace('INITIAL_REVIEW_CONDITION','!contractReviewSent' if contract_review and review_placement=='initial-system' else 'false')
        .replace('REVIEW_PLACEMENT',json.dumps(review_placement)))
