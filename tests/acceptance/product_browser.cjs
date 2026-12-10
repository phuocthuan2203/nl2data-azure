'use strict';
const fs = require('node:fs');
const assert = require('node:assert/strict');
(async () => {
  const port = fs.readFileSync(process.argv[2], 'utf8').trim().split('\n')[0];
  const output = process.argv[3], mode = process.argv[4], parity = process.argv[5];
  let page;
  for (let i=0;i<100&&!page;i++) {
    page=(await (await fetch(`http://127.0.0.1:${port}/json`)).json()).find(item => item.type === 'page' && item.url.includes('/product/user'));
    if(!page) await new Promise(resolve=>setTimeout(resolve,50));
  }
  assert.ok(page, 'product workspace must be open');
  const ws = new WebSocket(page.webSocketDebuggerUrl);
  await new Promise((resolve, reject) => { ws.onopen = resolve; ws.onerror = reject; });
  let next = 0; const pending = new Map();
  ws.onmessage = event => { const m = JSON.parse(event.data); if (pending.has(m.id)) { pending.get(m.id)(m); pending.delete(m.id); } };
  const evaluate = expression => new Promise((resolve, reject) => {
    const id = ++next;
    pending.set(id, m => m.result.exceptionDetails ? reject(new Error(m.result.exceptionDetails.exception?.description || m.result.exceptionDetails.text)) : resolve(m.result.result.value));
    ws.send(JSON.stringify({id, method:'Runtime.evaluate', params:{expression, returnByValue:true, awaitPromise:true}}));
  });
  const result = await evaluate(String.raw`(async () => {
    const mode=${JSON.stringify(mode)}, parity=${JSON.stringify(parity)}, wait=ms=>new Promise(r=>setTimeout(r,ms));
    const check=(condition,message)=>{if(!condition)throw Error(message)};
    for(let i=0;i<100&&typeof openRun!=='function';i++) await wait(50);
    const fetchJson=async path=>{const r=await fetch(path);check(r.ok,path+' status '+r.status);return r.json()};
    const start=async(engine,question)=>{
      const r=await fetch('/api/runs',{method:'POST',headers:{'Content-Type':'application/json','Idempotency-Key':crypto.randomUUID()},body:JSON.stringify({engine,target:'financial',question,profile:'fixture'})});
      check(r.status===202,'admission '+r.status);const v=await r.json();
      for(let i=0;i<200;i++){const s=await fetchJson('/api/runs/'+v.run_id);if(['FAILED','COMPLETED'].includes(s.status))return s;await wait(50)}
      throw Error('run timeout');
    };
    const observed={}, failures=[];
    const request=async(path,method='GET',body=null,identity='owner')=>fetch(path,{method,headers:{'X-Accept-Identity':identity,...(body?{'Content-Type':'application/json'}:{})},...(body?{body:JSON.stringify(body)}:{})});
    const owner=await (await request('/api/me')).json();
    if(mode==='integration'){
      check(owner.status==='PENDING','new user is not pending');
      for(let i=0;i<100 && !document.querySelector('#approval-notice')?.textContent.includes('pending approval');i++) await wait(30);
      check(!document.querySelector('#approval-notice').hidden && document.querySelector('#question-form [type=submit]').disabled,'pending UI');
      const denied=await fetch('/api/runs',{method:'POST',headers:{'Content-Type':'application/json','Idempotency-Key':crypto.randomUUID()},body:JSON.stringify({engine:'baseline',target:'financial',question:'how many accounts',profile:'fixture'})});
      check(denied.status===403,'pending submission allowed');
      check((await (await request('/api/me')).json()).credits===owner.credits,'denied admission consumed credit');
      check((await request('/api/admin/users/'+owner.id,'PATCH',{status:'ACTIVE'})).status===403,'user self approved');
      const admin=await (await request('/api/me','GET',null,'admin')).json();
      check(admin.role==='ADMIN'&&admin.status==='ACTIVE','admin bootstrap');
      document.cookie='test_identity=admin; path=/; SameSite=Strict';
      const adminFrame=document.createElement('iframe'); adminFrame.src='/product/admin';document.body.append(adminFrame);
      for(let i=0;i<200 && !adminFrame.contentWindow?.loadUsers;i++) await wait(30);
      check(typeof adminFrame.contentWindow?.loadUsers==='function','admin workspace unavailable');
      await adminFrame.contentWindow.loadUsers();
      const ownerRow=()=>[...adminFrame.contentDocument.querySelectorAll('#user-rows tr')].find(row=>row.textContent.includes('evidence-fixture@example.test'));
      const approve=[...(ownerRow()?.querySelectorAll('button')||[])].find(b=>b.textContent==='Approve');
      check(approve,'admin approve control missing');approve.click();
      for(let i=0;i<200 && (await (await request('/api/me')).json()).status!=='ACTIVE';i++) await wait(30);
      adminFrame.remove();document.cookie='test_identity=owner; path=/; SameSite=Strict';
      check((await (await request('/api/me')).json()).status==='ACTIVE','approval not persisted');
      document.dispatchEvent(new Event('visibilitychange'));
      for(let i=0;i<100 && !document.querySelector('#approval-notice').hidden;i++) await wait(30);
      check(document.querySelector('#approval-notice').hidden,'approved UI');
    }
    const runIds=[];
    if(parity==='1'){
      for(const engine of ['baseline','proposed']) for(const [question,expected] of [['transactions by year',1056320],['loan status',682]]){
        const run=await start(engine,question), base='/api/runs/'+run.run_id;
        check(run.status==='COMPLETED'&&run.terminal_action==='ANSWER',engine+' '+question+' '+run.outcome_reason);
        const result=(await fetchJson(base+'/result')).result;
        const total=result.rows.reduce((n,row)=>n+Number(row[row.length-1].value),0);
        check(result.is_complete && total===expected,engine+' '+question+' total '+total);
        await openRun(run.run_id,question,engine);
        check(document.querySelectorAll('#result-content .table-scroll tbody tr').length>0,engine+' '+question+' missing rendered rows');
        const evidence=await fetchJson(base+'/evidence');
        check(evidence.timeline.some(x=>x.operation==='sql.execute'),engine+' '+question+' SQL evidence');
      }
      return {observed:{parity:'four engine/question cases passed'},failures:[]};
    }
    for(const [engine,question] of [['baseline','how many accounts'],['proposed','total amount']]){
      const run=await start(engine,question), base='/api/runs/'+run.run_id; runIds.push(run.run_id);
      check(run.status==='COMPLETED'&&run.terminal_action==='ANSWER',engine+' failed '+run.outcome_reason);
      const evidence=await fetchJson(base+'/evidence'),usage=await fetchJson(base+'/usage'),result=await fetchJson(base+'/result');
      for(const suffix of ['', '/result','/usage','/evidence']){
        let other=await fetch(base+suffix,{headers:{'X-Accept-Identity':'other'}});
        check(other.status===404,engine+' ownership '+suffix+' '+other.status);
        let none=await fetch(base+suffix,{headers:{'X-Accept-Identity':'none'}});
        check(none.status===401,engine+' authentication '+suffix+' '+none.status);
      }
      check(result.result.row_count===1 && Number(result.result.rows[0][0].value)===5,engine+' result');
      check(usage.usage.input_tokens===(engine==='baseline'?10:50),engine+' input tokens');
      check(usage.usage.output_tokens===(engine==='baseline'?2:10),engine+' output tokens');
      check(usage.usage.chat_attempts===(engine==='baseline'?1:5),engine+' attempts');
      check(usage.durations.complete && usage.durations.processing_seconds>=0 && usage.durations.queue_wait_seconds>=0,engine+' durations');
      if(mode==='integration') {
        check(!JSON.stringify(evidence).includes('T2_SYNTHETIC_PRIVATE_MARKER'),engine+' evidence leaked marker');
        const summaries=evidence.timeline.filter(x=>x.operation==='product.model_summary');
        check(summaries.length===(engine==='baseline'?1:5),engine+' missing model summaries '+summaries.length);
        for(const s of summaries){
          const input=s.events.find(e=>e.kind==='model_summary')?.data;
          check(input && input.input_fields.length && input.decision,engine+' summary lacks input/output');
          check(evidence.usage.some(u=>u.span_id===s.parent_id),engine+' summary not linked to usage');
          check(s.model_purpose,engine+' missing model purpose');
          check(s.input_summary?.question===question,engine+' recorded input question');
          check(s.output_summary?.decision===input.decision,engine+' recorded output decision');
        }
        if(engine==='proposed') check(summaries.some(s=>s.events.some(e=>e.data.input_knowledge_ids?.length)), 'knowledge input absent');
      }
      await openRun(run.run_id,question,engine); document.querySelector('#trace').hidden=false; await trace();
      let frame; for(let i=0;i<100;i++){frame=document.querySelector('#evidence-frame').contentDocument;if(frame?.querySelectorAll('.timeline .step').length && frame.querySelector('.usage-tile strong')?.textContent.replaceAll(',','')===String(usage.usage.input_tokens))break;await wait(30)}
      check(frame?.querySelector('.timeline .step'),engine+' trace missing');
      const sections=frame.querySelectorAll('section.panel'), tiles=[...sections[0].querySelectorAll('.usage-tile strong')].map(x=>x.textContent);
      check(tiles[0].replaceAll(',','')===String(usage.usage.input_tokens),engine+' displayed input');
      check(tiles[1].replaceAll(',','')===String(usage.usage.output_tokens),engine+' displayed output');
      check(usage.usage.cached_tokens===null && tiles[2]==='Unavailable',engine+' unavailable cached usage mismatch');
      const legend=[...sections[1].querySelectorAll('.duration-legend span')].map(x=>x.textContent);
      for(const [i,key] of ['queue_wait_seconds','processing_seconds','clarification_wait_seconds'].entries()){
        check(legend[i].includes(String(usage.durations[key])),engine+' duration mismatch '+key);
      }
      if(mode==='integration'){
        const f=document.querySelector('#evidence-frame');
        for(let i=0;i<100;i++){if(Math.abs(parseFloat(f.style.height)-frame.body.getBoundingClientRect().height)<3)break;await wait(30)}
        if(!Number.isFinite(parseFloat(f.style.height)) || Math.abs(parseFloat(f.style.height)-frame.body.getBoundingClientRect().height)>=3) failures.push('UX-01 '+engine+': iframe height does not match content');
        if(frame.body.textContent.includes('Values reflect recorded evidence')) failures.push('UX-02 '+engine+': redundant disclaimer');
        const timeline=sections[2].querySelector('.timeline');
        if(!['auto','scroll'].includes(getComputedStyle(timeline).overflowY) || (engine==='proposed' && timeline.scrollHeight<=timeline.clientHeight)) failures.push('UX-04 '+engine+': timeline is not independently scrollable');
        if(engine==='proposed'){const old=timeline.scrollTop; timeline.scrollTop=80; if(timeline.scrollTop<=old) failures.push('UX-04 proposed: timeline does not scroll');}
        const cells=[...sections[4].querySelectorAll('thead th:nth-child(n+4), tbody td:nth-child(n+4)')];
        if(!cells.length||cells.some(cell=>getComputedStyle(cell).textAlign!=='right')) failures.push('UX-08 '+engine+': numeric columns are not right aligned');
        let text=sections[2].textContent;
        check(!frame.body.textContent.includes('T2_SYNTHETIC_PRIVATE_MARKER'),engine+' marker exposed in DOM');
        if(engine==='proposed'){
          check(text.includes('Knowledge: K') && text.includes('Validation:') && text.includes('Requirements:'), 'planner input or validator output not rendered');
        }
        check(text.includes('Recorded input fields') && text.includes('Decision:'),engine+' summaries not displayed');
        check(text.includes(engine==='baseline'?'Generate a SQL decision':'Plan a SQL candidate'),engine+' purpose not displayed');
        check(text.includes('Tokens: Input 10'),engine+' usage not displayed');
        const modelNodes=[...sections[2].querySelectorAll('.step')].filter(n=>n.querySelector(':scope > .step-head > .op')?.textContent==='Model output');
        check(modelNodes.length===evidence.timeline.filter(x=>x.operation==='product.model_summary').length,engine+' rendered model summaries missing');
        for(const n of modelNodes){
          const own=n.querySelector(':scope > .event')?.textContent||'';
          if(own.includes('Input: Unavailable')||own.includes('Output: Unavailable')) failures.push('UX-06 '+engine+': model input/output shown as Unavailable');
          if(!own.includes('Question: '+question) || !/Output: Decision: (answer|PROCEED|ACCEPT|REVISE)/.test(own)) failures.push('UX-06 '+engine+': actual input question or output decision absent from DOM');
        }
      }
      if(mode==='integration'){
        const answer=document.querySelector('#result-content > p')?.textContent||'';
        if(!answer.includes('5') || /"(?:columns|rows)"\s*:/.test(answer)) failures.push('UX-03 '+engine+': scalar answer missing or serialized');
        if(Array.isArray(evidence.architecture?.components)){
          const visibleOrder=[...sections[2].querySelector('.timeline').children].filter(n=>n.dataset.spanId).map(n=>n.dataset.spanId);
          const expectedOrder=evidence.architecture.components.map(x=>x.id);
          const recorded=[...sections[2].querySelectorAll('[data-span-id]')].map(n=>n.dataset.spanId);
          if(JSON.stringify(visibleOrder)!==JSON.stringify(expectedOrder) || new Set(recorded).size!==evidence.timeline.length || evidence.timeline.some(x=>!recorded.includes(x.id))) failures.push('UX-05 '+engine+': architecture order or recorded evidence differs');
        } else {
          const apiOrder=evidence.timeline.map(x=>x.component);
          const domOrder=[...sections[2].querySelectorAll('.step')].map(n=>n.querySelector(':scope > .step-head > .op')?.textContent);
          if(JSON.stringify(apiOrder)!==JSON.stringify(domOrder)) failures.push('UX-05 '+engine+': timeline order differs from recorded order');
        }
        const queryEvents=evidence.timeline.flatMap(x=>x.events).filter(e=>['retrieval','graph_retrieval','knowledge'].includes(e.kind));
        if(engine==='proposed'){
          const graph=queryEvents.find(e=>e.kind==='graph_retrieval')?.data;
          const retrieval=queryEvents.find(e=>e.data.items?.some(k=>k.id==='K060' && k.score===1))?.data;
          const details=sections[2].textContent;
          if(!queryEvents.some(e=>e.data.queries?.some(q=>q.includes('amount'))) || !details.includes('Recorded retrieval queries: amount')) failures.push('UX-07 proposed: recorded query missing from API or DOM');
          if(!retrieval?.items?.some(k=>k.id==='K060' && k.statement && k.source && k.score===1) || !details.includes('Relevance score: 1') || !details.includes('Statement:') || !details.includes('Source:')) failures.push('UX-07 proposed: knowledge content missing');
          if(!graph?.selected_ids?.includes('K060') || !graph?.knowledge_edges?.some(e=>e.source_id==='K060'&&e.target_id==='K012'&&e.relation==='DEPENDS_ON') || !details.includes('K060 DEPENDS_ON K012')) failures.push('UX-07 proposed: selection or graph relationship missing');
        }
        const durations=[...sections[2].querySelectorAll('.duration'),...sections[4].querySelectorAll('tbody tr td:nth-child(6)')].map(n=>n.textContent);
        if(durations.some(v=>/\d+\.\d{5,}\s*ms/.test(v)) || (typeof readableDuration==='function' && /\d+\.\d{5,}\s*ms/.test(readableDuration(16.781000000000002)))) failures.push('UX-09 '+engine+': excessive duration precision');
        if(typeof decimalCurrency==='function' && (decimalCurrency(3e-8)!=='$0.00000003'||decimalCurrency(1e-12)!=='$0.000000000001')) failures.push('UX-09 '+engine+': small cost formatting');
      }
      const table=document.querySelector('#result-content .table-scroll');
      check(table && table.textContent.includes('5'),engine+' rendered result missing');
      const css=node=>{const s=getComputedStyle(node);return {font:s.fontSize,color:s.color,background:s.backgroundColor,display:s.display}};
      observed[engine]={usage:{input:usage.usage.input_tokens,output:usage.usage.output_tokens,attempts:usage.usage.chat_attempts},result:result.result, summaryTiles:tiles, summaryCSS:[sections[0],...sections[0].querySelectorAll('*')].map(css), timeCSS:[sections[1],...sections[1].querySelectorAll('*')].map(css), tableCSS:css(table), tableText:table.textContent};
    }
    const many=await start('baseline','rows'); runIds.push(many.run_id);
    check(many.status==='COMPLETED','multirow run failed '+many.outcome_reason);
    check(many.response?.message?.includes('35 rows'),'35-row answer not established before revoke');
    if(mode==='integration') check(['value: 1','value: 2','value: 3'].every(v=>many.response.message.includes(v)),'multi-row answer lacks delivered values');
    const manyResult=await fetchJson('/api/runs/'+many.run_id+'/result');
    check(manyResult.result.rows.length===35,'multirow API result');
    await openRun(many.run_id,'rows','baseline');
    check(document.querySelectorAll('#result-content .table-scroll:not(.result-modal-scroll) tbody tr').length===10,'first page length');
    const next=[...document.querySelectorAll('.result-pagination button')].find(b=>b.textContent==='Next');
    check(next && !next.disabled,'next button absent');next.click();
    check(document.querySelector('.result-pagination').textContent.includes('Page 2 of 4'),'pagination failed');
    const all=[...document.querySelectorAll('#result-content button')].find(b=>b.textContent==='View all');
    check(all,'View all absent');all.click();
    check(document.querySelector('.result-modal').open && document.querySelectorAll('.result-modal tbody tr').length===35,'View all rows');
    observed.pagination={rows:manyResult.result.rows.length, page:document.querySelector('.result-pagination').textContent, modalRows:document.querySelectorAll('.result-modal tbody tr').length};
    document.querySelector('.result-modal').close();
    if(mode==='integration'){
      const failed=await start('proposed','failure');
      check(failed.status==='FAILED' && failed.outcome_category==='FAILED','recorded failure category');
      const failedEvidence=await fetchJson('/api/runs/'+failed.run_id+'/evidence');
      check(failedEvidence.outcome_summary?.category==='FAILED','failure outcome summary missing');
      await openRun(failed.run_id,'failure','proposed');
      check(document.querySelector('#result-status').textContent==='Failed','failure badge');
      document.querySelector('#trace').hidden=false;await trace();
      let failureFrame;
      for(let i=0;i<100;i++){failureFrame=document.querySelector('#evidence-frame').contentDocument; if(failureFrame?.querySelector('.outcome-summary'))break;await wait(30)}
      check(failureFrame?.querySelector('.outcome-summary'),'failure summary missing from DOM');
      const summary=failureFrame.querySelector('.outcome-summary');
      if(!failedEvidence.outcome_summary.component) check(!summary.textContent.includes('Component:'),'unrecorded cause attributed');
      await openRun(many.run_id,'rows','baseline');
      check(document.querySelector('#result-content').textContent.includes('35 rows'),'answer absent before revoke');
      document.querySelector('#trace').hidden=false; await trace();
      const before=await (await request('/api/me')).json();
      document.cookie='test_identity=admin; path=/; SameSite=Strict';
      const revFrame=document.createElement('iframe'); revFrame.src='/product/admin';document.body.append(revFrame);
      for(let i=0;i<200 && !revFrame.contentWindow?.loadUsers;i++) await wait(30);
      check(typeof revFrame.contentWindow?.loadUsers==='function','admin revoke workspace unavailable');
      await revFrame.contentWindow.loadUsers();
      const revRow=[...revFrame.contentDocument.querySelectorAll('#user-rows tr')].find(row=>row.textContent.includes('evidence-fixture@example.test'));
      const revoke=[...(revRow?.querySelectorAll('button')||[])].find(b=>b.textContent==='Revoke access');
      check(revoke,'admin revoke control missing');revoke.click();
      for(let i=0;i<200 && (await (await request('/api/me')).json()).status!=='PENDING';i++) await wait(30);
      revFrame.remove();document.cookie='test_identity=owner; path=/; SameSite=Strict';
      const after=await (await request('/api/me')).json();
      check(after.status==='PENDING' && before.credits===after.credits,'revocation credit or status');
      const history=await (await request('/api/runs')).json();
      check(runIds.every(id=>history.items.some(item=>item.run_id===id)),'history lost');
      for(const id of runIds){
        const base='/api/runs/'+id, polled=await (await request(base)).json();
        check(polled.response===null,'revoked response exposed');
        check((await request(base+'/result')).status===403,'revoked result exposed');
        check((await request(base+'/clarifications','POST',{reply:'all'})).status===403,'revoked clarification allowed');
        const evidenceResponse=await request(base+'/evidence');
        if(evidenceResponse.status!==403){
          const e=await evidenceResponse.json();
          if(id===many.run_id && (e.candidates||[]).some(c=>c.row_count===35)) failures.push('APPROVAL: revoked evidence reveals 35-row answer via candidates.row_count');
          else failures.push('APPROVAL: revoked evidence not denied');
        }
      }
      const denied=await fetch('/api/runs',{method:'POST',headers:{'Content-Type':'application/json','Idempotency-Key':crypto.randomUUID()},body:JSON.stringify({engine:'proposed',target:'financial',question:'total amount',profile:'fixture'})});
      check(denied.status===403 && (await (await request('/api/me')).json()).credits===after.credits,'revoked stale admission or credits');
      document.dispatchEvent(new Event('visibilitychange'));
      for(let i=0;i<100 && document.querySelector('#approval-notice').hidden;i++) await wait(30);
      check(!document.querySelector('#approval-notice').hidden && document.querySelector('#question-form [type=submit]').disabled,'revoked UI');
      check(!document.querySelector('#result-content').textContent.includes('35 rows') && document.querySelector('#trace').hidden && document.querySelector('#trace-toggle').disabled,'revoked stale session still displays result or trace');
      check((await request('/api/admin/users','GET',null,'admin')).status===200,'admin unavailable after revoke');
      observed.approval={enrolled:'PENDING',approved:'ACTIVE',revoked:'PENDING',history:runIds.length,creditsPreserved:true};
    }
    return {observed,failures};
  })()`);
  fs.writeFileSync(output, JSON.stringify(result, null, 2)+'\n', {flag:'wx'});
  ws.close();
  if(result.failures.length){ console.error('FAIL: '+[...new Set(result.failures)].join(' | ')); process.exitCode=1; }
  else console.log('PASS: real engines, product routes, synthetic transport, PostgreSQL, Chrome, owner and usage checks');
})().catch(error=>{ console.error(error); process.exit(1); });
