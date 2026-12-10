// Run against local fixture servers and Chrome; exercises actual UI and iframe interactions.
const assert = require('node:assert/strict');
const timeline = [
 {id:'w',sequence:1,component:'Proposed workflow',operation:'proposed.workflow',status:'success',started_at:'2026-01-01T00:00:00Z',events:[{kind:'correction',occurred_at:'2026-01-01T00:00:09.500Z',data:{attempt:1,source:'validator'}}]},
 {id:'i',sequence:2,component:'Interpreter',operation:'model.invoke',status:'success',started_at:'2026-01-01T00:00:01Z',events:[]},
 {id:'is',parent_id:'i',sequence:3,component:'Model output',operation:'product.model_summary',status:'success',started_at:'2026-01-01T00:00:02Z',input_summary:{question:'How many accounts?'},output_summary:{decision:'PROCEED'},events:[]},
 {id:'r',parent_id:'w',sequence:4,component:'Knowledge retrieval',operation:'retrieval',status:'success',started_at:'2026-01-01T00:00:03Z',events:[{kind:'retrieval',data:{retrieved_ids:['K001'],items:[{id:'K001',statement:'Public statement'}]}}]},
 {id:'r2',parent_id:'w',sequence:5,component:'Knowledge retrieval',operation:'retrieval',status:'success',started_at:'2026-01-01T00:00:03.500Z',events:[]},
 {id:'t',parent_id:'r',sequence:6,component:'Search transport',operation:'search.transport',status:'success',started_at:'2026-01-01T00:00:04Z',events:[]},
 {id:'p',sequence:6,component:'Planner',operation:'model.invoke',status:'success',started_at:'2026-01-01T00:00:05Z',events:[]},
 {id:'ps',parent_id:'p',sequence:7,component:'Model output',operation:'product.model_summary',status:'success',started_at:'2026-01-01T00:00:06Z',input_summary:{question:'How many accounts?',knowledge_ids:['K001']},output_summary:{decision:'PROCEED',sql:'SELECT count(*)'},events:[]},
 {id:'s',sequence:8,component:'SQL execution',operation:'sql.execute',status:'success',started_at:'2026-01-01T00:00:07Z',events:[]},
 {id:'v',sequence:9,component:'Validator',operation:'model.invoke',status:'success',started_at:'2026-01-01T00:00:08Z',events:[]},
 {id:'p2',sequence:10,component:'Planner',operation:'model.invoke',status:'success',started_at:'2026-01-01T00:00:10Z',events:[]},
 {id:'s2',sequence:11,component:'SQL execution',operation:'sql.execute',status:'error',started_at:'2026-01-01T00:00:11Z',events:[{kind:'sql_execution',data:{status:'EXECUTION_ERROR'}}]},
 {id:'x',sequence:12,component:'Model invocation',operation:'model.invoke',status:'error',started_at:'2026-01-01T00:00:12Z',events:[]}
];
for(let i=0;i<100;i++) timeline.push({id:`extra-${i}`,parent_id:'r',sequence:100+i,component:'Search transport',operation:'search.transport',status:'success',started_at:`2026-01-01T00:01:${String(i%60).padStart(2,'0')}Z`,events:[]});
const componentIds=['w','i','r','r2','p','s','v','p2','s2'];
const evidence={timeline,architecture:{components:timeline.filter(x=>componentIds.includes(x.id)).map(x=>x.id==='s'?({...x,input_summary:{sql:'SELECT count(*)'},output_summary:{status:'SUCCESS',row_count:1}}):({...x})),unassigned_span_ids:['x']},usage:[],candidates:[{candidate_id:'example',sql:'SELECT count(*)',is_selected:true}],outcome_summary:{category:'FAILED',component:'SQL execution',reason:'Recorded failure',span_id:'s2',supporting_evidence:[{span_id:'s2',kind:'sql_execution',data:{status:'EXECUTION_ERROR'},disposition:'terminal'}]}};
(async()=>{
 const mode=process.argv[2]||'user', port=mode==='admin'?19226:19225, base=mode==='admin'?19322:19321;
 if(mode==='admin') await fetch(`http://127.0.0.1:${base}/test/state?role=ADMIN`);
 const pages=await(await fetch(`http://127.0.0.1:${port}/json`)).json(),w=new WebSocket(pages.find(x=>x.type==='page').webSocketDebuggerUrl);await new Promise(r=>w.onopen=r);let n=0;const pending=new Map();w.onmessage=e=>{let x=JSON.parse(e.data);if(pending.has(x.id)){pending.get(x.id)(x);pending.delete(x.id)}};
 const call=(method,params={})=>new Promise(r=>{pending.set(++n,r);w.send(JSON.stringify({id:n,method,params}))});
 const evaljs=async expression=>{let r=await call('Runtime.evaluate',{expression,returnByValue:true,awaitPromise:true});if(r.result.exceptionDetails)throw Error(r.result.exceptionDetails.text);return r.result.result.value};
 const wait=async(expression,label)=>{for(let i=0;i<40;i++){if(await evaljs(expression))return;await new Promise(r=>setTimeout(r,100))}assert.fail(label)};
 const marker=Date.now().toString(); await call('Page.navigate',{url:`http://127.0.0.1:${base}/product/${mode}?test=${marker}`});await wait(`location.search.includes(${JSON.stringify(marker)}) && document.readyState==='complete' && typeof api==='function' && typeof renderExecutionTrace==='function'`,'page loaded');
 if(mode==='user') await wait("typeof supported !== 'undefined' && !!supported && !document.querySelector('#question-form [type=submit]').disabled",'user initialization');
 await evaljs(`window.archFixture=${JSON.stringify(evidence)}; window.originalApi=api; api=async (path,...args)=>{const result=await window.originalApi(path,...args); if(path.includes('/evidence')) return window.archFixture; if(path.includes('/api/admin/runs/')) result.execution_evidence=window.archFixture; return result}`);
 if(mode==='user') {await evaljs("openRun('Proposed','Question','Proposed')"); await evaljs("currentRun={status:'FAILED',outcome_category:'FAILED'}; document.querySelector('#trace').hidden=false; trace()");}
 else {await evaljs("show('runs'); openRun({run_id:'new-failed',user_id:'owner',question:'Question',engine:'Proposed',status:'FAILED',outcome:'failed'})"); await wait("document.querySelector('#run-detail .section-head .status').classList.contains('error') && [...document.querySelectorAll('#runs thead th')].some(x=>x.textContent==='User')",'admin run status and header'); await evaljs("document.querySelector('#admin-evidence summary').click()");}
 const frame=mode==='admin'?'#admin-evidence-frame':'#evidence-frame';
 await wait(`document.querySelector('${frame}').contentDocument?.querySelector('.bounded-timeline .step')`,'timeline loaded');
 const read=expr=>`(()=>{const d=document.querySelector('${frame}').contentDocument;${expr}})()`;
 await wait(read("const t=d.querySelector('.bounded-timeline');return t.scrollHeight>t.clientHeight && !!d.querySelector('.outcome-summary button')"),'scrollable and outcome');
 const names=await evaljs(read("return [...d.querySelector('.bounded-timeline').children].filter(x=>x.classList.contains('step')).map(x=>x.querySelector('.op').textContent)"));
 assert.deepEqual(names,['Proposed workflow','Interpreter','Knowledge retrieval','Planner','SQL execution','Validator','Correction · iteration 1','Planner','SQL execution']);
 await wait(read("const s=d.querySelector('[data-span-id=p]');s.querySelector(':scope > details.event').open=true;return s.textContent.includes('How many accounts?') && s.textContent.includes('SELECT count(*)') && !s.querySelector('.technical-details')?.open"),'planner summary direct');
 await wait(read("const s=d.querySelector('[data-span-id=r]'),t=s.querySelector(':scope > .technical-details');return !!t && !t.open && t.textContent.includes('Search transport')"),'retrieval transport grouped');
 await evaljs(read("d.querySelector('.outcome-summary button').click();return true"));
 await wait(read("const s=d.querySelector('[data-span-id=s2]');return s.querySelector(':scope > details.event').open && s.querySelector('.outcome-highlight') && d.querySelector('.bounded-timeline').scrollTop>0"),'outcome navigation');
 await wait(read("return d.querySelector('.sqlbox').textContent.includes('SELECT count(*)')"),'SQL candidate');
 // Navigation to a low-level recorded event opens its actual technical ancestors.
 await evaljs("window.archFixture.timeline.find(x=>x.id==='t').events=[{kind:'attempt',data:{status:'error',attempt:1}}];window.archFixture.outcome_summary={category:'FAILED',reason:'Recorded failure',span_id:'t',component:'Search transport',supporting_evidence:[{span_id:'t',kind:'attempt',data:{status:'error',attempt:1},disposition:'terminal'}]}");
 if(mode==='user') {await evaljs("currentRun={status:'FAILED',outcome_category:'FAILED'}; trace()");}
 else {await evaljs("show('runs'); openRun({run_id:'new-failed',user_id:'owner',question:'Question',engine:'Proposed',status:'FAILED',outcome:'failed'})");await evaljs("document.querySelector('#admin-evidence summary').click()");}
 await wait(read("return d.querySelector('.outcome-summary button')?.dataset.targetSpan==='t'"),'technical outcome ready');
 await evaljs(read("d.querySelector('.outcome-summary button').click();return true"));
 await wait(read("const s=d.querySelector('[data-span-id=t]');return s.closest('.technical-details').open && s.querySelector(':scope > details.event').open && !!s.querySelector('.event-record.outcome-highlight')"),'technical outcome ancestors opened');
 // Refusal is backed by a recorded decision rather than inferred from a model error.
 await evaljs("window.archFixture.timeline[0].events.push({kind:'decision',data:{action:'refuse'}}); window.archFixture.outcome_summary={category:'REFUSED',reason:'Recorded refusal',span_id:'w',component:'Proposed workflow',supporting_evidence:[{span_id:'w',kind:'decision',data:{action:'refuse'},disposition:'terminal'}]}");
 if(mode==='user') { await evaljs("openRun('Baseline','Question','Baseline')"); await evaljs("currentRun={status:'COMPLETED',terminal_action:'REFUSE',outcome_category:'REFUSED'}; document.querySelector('#trace').hidden=false; trace()"); }
 else { await evaljs("show('runs'); openRun({run_id:'new-success',user_id:'owner',question:'Question',engine:'Baseline',status:'COMPLETED',outcome:'refused'})"); await evaljs("document.querySelector('#admin-evidence summary').click()"); }
 await wait(read("return d.querySelector('.outcome-summary')?.textContent.includes('Refused')"),'refusal outcome');
 await evaljs(read("d.querySelector('.outcome-summary button').click();return true"));
 await wait(read("return !!d.querySelector('[data-span-id=w] .event-record.outcome-highlight')"),'refusal navigation');
 // Answered runs with earlier errors do not acquire a terminal failure summary.
 await evaljs("window.archFixture.outcome_summary={category:'ANSWERED',reason:'Answered',supporting_evidence:[{span_id:'s2',disposition:'recovered'}]}");
 if(mode==='user') {await evaljs("openRun('Baseline','Question','Baseline')"); await evaljs("document.querySelector('#trace').hidden=false; trace()");}
 else {await evaljs("show('runs'); openRun({run_id:'new-success',user_id:'owner',question:'Question',engine:'Baseline',status:'COMPLETED',outcome:'answer'})");await evaljs("document.querySelector('#admin-evidence summary').click()");}
 await wait(read("return !!d.querySelector('[data-span-id=p]') && !d.querySelector('.outcome-summary')"),'recovered error and success');
 if(mode==='admin') await wait("!document.querySelector('#run-detail .section-head .status').classList.contains('error')",'successful admin run not red');
 console.log(`PASS: ${mode} architecture order, correction, direct model details, technical grouping, outcome, refusal, recovered errors, both engines and SQL`);w.close();
})().catch(e=>{console.error(e);process.exit(1)});
