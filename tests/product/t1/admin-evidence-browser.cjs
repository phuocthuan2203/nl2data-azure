// Extends T2's disposable product acceptance runner; no fixture API is used.
'use strict';
const fs = require('node:fs');
const assert = require('node:assert/strict');
(async () => {
  const port = fs.readFileSync(process.argv[2], 'utf8').trim().split('\n')[0];
  const page = (await (await fetch(`http://127.0.0.1:${port}/json`)).json())
    .find(item => item.type === 'page' && item.url.includes('/product/user'));
  assert.ok(page);
  const ws = new WebSocket(page.webSocketDebuggerUrl);
  await new Promise((resolve, reject) => { ws.onopen = resolve; ws.onerror = reject; });
  let next = 0; const pending = new Map();
  ws.onmessage = event => { const m = JSON.parse(event.data); if (pending.has(m.id)) { pending.get(m.id)(m); pending.delete(m.id); } };
  const evaluate = expression => new Promise((resolve, reject) => {
    const id = ++next;
    pending.set(id, m => m.result.exceptionDetails ? reject(new Error(m.result.exceptionDetails.exception?.description || m.result.exceptionDetails.text)) : resolve(m.result.result.value));
    ws.send(JSON.stringify({id, method:'Runtime.evaluate', params:{expression, returnByValue:true, awaitPromise:true}}));
  });
  const outcome = await evaluate(String.raw`(async () => {
    const parity=${JSON.stringify(process.env.ACCEPT_PARITY || '0')};
    const wait=ms=>new Promise(r=>setTimeout(r,ms));
    const check=(ok,message)=>{if(!ok)throw Error(message)};
    const request=(path,identity='owner',method='GET',body=null)=>fetch(path,{method,headers:{'X-Accept-Identity':identity,...(body?{'Content-Type':'application/json'}:{})},...(body?{body:JSON.stringify(body)}:{})});
    const admin=await (await request('/api/me','admin')).json();
    check(admin.role==='ADMIN','admin identity');
    const owners={};
    for(const who of ['owner','other']){
      owners[who]=await (await request('/api/me',who)).json();
      check((await request('/api/admin/users/'+owners[who].id,'admin','PATCH',{status:'ACTIVE'})).ok,who+' approval');
    }
    const start=async(who,engine,question)=>{
      const r=await fetch('/api/runs',{method:'POST',headers:{'X-Accept-Identity':who,'Content-Type':'application/json','Idempotency-Key':crypto.randomUUID()},body:JSON.stringify({engine,target:'financial',question,profile:'fixture'})});
      check(r.status===202,'admission '+who+' '+engine+' '+r.status);const v=await r.json();
      for(let i=0;i<300;i++){const response=await request('/api/runs/'+v.run_id,who);const s=await response.json();if(['FAILED','COMPLETED'].includes(s.status))return s;await wait(30)}
      throw Error('run timeout');
    };
    const runs=[];
    for(const who of ['owner','other']) for(const engine of ['baseline','proposed']){
      for(const [question,category] of [['how many accounts','ANSWERED'],['synthetic refusal','REFUSED'],['synthetic failure','FAILED']]){
        const run=await start(who,engine,question);
        check(run.outcome_category===category,who+' '+engine+' '+question+' outcome '+run.outcome_category);
        const path='/api/runs/'+run.run_id;
        const userEvidence=await (await request(path+'/evidence',who)).json();
        const adminResponse=await request('/api/admin/runs/'+run.run_id,'admin');
        check(adminResponse.ok,'admin run access');const detail=await adminResponse.json();
        check(JSON.stringify(detail.execution_evidence)===JSON.stringify(userEvidence),'admin/user projection mismatch');
        check(detail.execution_evidence.outcome_summary?.category===category,'outcome missing');
        check(!JSON.stringify(detail.execution_evidence).includes('T2_SYNTHETIC_PRIVATE_MARKER'),'private marker exposed');
        check((await request('/api/admin/runs/'+run.run_id,who)).status===403,'ordinary user has admin access');
        if(category==='ANSWERED'){
          check(userEvidence.timeline.some(x=>x.operation==='product.model_summary' && x.input_summary && x.output_summary),'model summaries absent');
          check(userEvidence.usage.length>0 && userEvidence.candidates.length>0,'usage/candidates absent');
          const components=userEvidence.architecture?.components || [];
          const model=components.find(x=>x.component===(engine==='proposed'?'Planner':'SQL generation'));
          check(model?.input_summary?.question && model?.output_summary?.decision,'architecture model input/output absent');
          check(model.model_summaries?.length===1 && model.technical_span_ids.includes(model.model_summaries[0].span_id),'summary parent missing');
          const candidate=userEvidence.candidates.find(c=>c.is_selected && c.is_delivered);
          check(candidate?.sql && candidate.sql===userEvidence.selected_sql && /\bFROM\s+example\b/i.test(candidate.sql),'persisted non-aggregate-release SQL absent');
          check(components.some(c=>c.operation==='sql.execute' && c.input_summary?.sql===candidate.sql && c.output_summary?.status==='SUCCESS'),'execution candidate link absent');
          if(engine==='proposed') check(userEvidence.timeline.some(x=>x.events.some(e=>e.kind==='graph_retrieval')),'graph evidence absent');
        }
        runs.push({...detail.run, evidence_span_id:detail.execution_evidence.outcome_summary?.span_id,
          first_span_id:detail.execution_evidence.timeline[0]?.id});
      }
    }
    if(parity==='1') for(const engine of ['baseline','proposed']){
      const run=await start('owner',engine,'transactions by year');
      check(run.outcome_category==='ANSWERED','year result missing');
      const result=(await (await request('/api/runs/'+run.run_id+'/result','owner')).json()).result;
      check(result.rows.length===6 && run.response.message.includes('year:') && run.response.message.includes('result table'),'multirow answer not based on delivered result');
      const evidence=(await (await request('/api/admin/runs/'+run.run_id,'admin')).json()).execution_evidence;
      check(evidence.candidates.some(c=>c.is_selected&&c.is_delivered&&c.sql&&c.sql===evidence.selected_sql),'year SQL not disclosed');
      if(engine==='proposed') check(evidence.architecture.components.some(c=>c.component==='Planner'&&c.input_summary?.question&&c.output_summary?.decision),'year planner summary missing');
    }
    const historical=await (await request('/api/admin/runs/00000000-0000-4000-8000-000000000777','admin')).json();
    check(historical.execution_evidence?.timeline.length===0 && historical.execution_evidence.usage.length===0,'historical fabricated evidence');
    runs.push(historical.run);
    document.cookie='test_identity=admin; path=/; SameSite=Strict';
    const iframe=document.createElement('iframe');iframe.src='/product/admin';document.body.append(iframe);
    for(let i=0;i<250 && !iframe.contentWindow?.openRun;i++) await wait(30);
    check(typeof iframe.contentWindow?.openRun==='function','admin UI missing');
    for(const run of runs){
      await iframe.contentWindow.openRun(run);
      const disclosure=iframe.contentDocument.querySelector('#admin-evidence');disclosure.open=true;
      let doc;
      for(let i=0;i<250;i++){
        doc=iframe.contentDocument.querySelector('#admin-evidence-frame').contentDocument;
        const ready = run.first_span_id ? [...(doc?.querySelectorAll('.step')||[])].some(n=>n.dataset.spanId===run.first_span_id)
          : doc?.body?.textContent.includes('Timeline evidence is unavailable');
        if(ready && doc?.querySelectorAll('section.panel').length===5)break;
        await wait(30);
      }
      check(doc?.querySelectorAll('section.panel').length===5,'shared renderer missing');
      const text=doc.body.textContent;
      check(['Usage summary','Time breakdown','Trace timeline','Model usage attempts'].every(x=>text.includes(x)),'renderer sections missing');
      check(!text.includes('T2_SYNTHETIC_PRIVATE_MARKER'),'DOM leaked private marker');
      if(run.run_id==='00000000-0000-4000-8000-000000000777') check(text.includes('Timeline evidence is unavailable'),'historical placeholder missing');
      else if(run.outcome==='answer') check(text.includes('Model output') && text.includes('Decision:'),'actual model evidence not rendered');
      else {
        check(doc.querySelector('.outcome-summary'),'non-answer outcome not rendered');
        if(run.evidence_span_id){
          const navigate=doc.querySelector('.outcome-summary button[data-target-span]');
          check(navigate?.dataset.targetSpan===run.evidence_span_id,'outcome span link missing');
          navigate.click();await wait(20);
          check(doc.querySelector('.outcome-highlight'),'outcome link did not highlight evidence');
        }
      }
    }
    iframe.remove();
    return {runs:runs.length, engines:2, owners:2, historical:true};
  })()`);
  assert.equal(outcome.runs, 13);
  console.log('PASS: admin PostgreSQL-backed shared renderer, 2 engines, 2 owners, success/refusal/failure and historical');
  ws.close();
})().catch(error=>{ console.error(error); process.exit(1); });
