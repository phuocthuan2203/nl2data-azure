// Run with approval_server.py and Chrome DevTools on port 19226.
const assert = require('node:assert/strict');
(async () => {
  await fetch('http://127.0.0.1:19322/test/state?role=ADMIN');
  const pages = await (await fetch('http://127.0.0.1:19226/json')).json();
  const ws = new WebSocket(pages.find(p => p.type === 'page').webSocketDebuggerUrl);
  await new Promise(resolve => ws.addEventListener('open', resolve));
  let id = 0; const pending = new Map();
  ws.addEventListener('message', event => { const r=JSON.parse(event.data); if (pending.has(r.id)) {pending.get(r.id)(r); pending.delete(r.id);} });
  const call = (method,params={}) => new Promise(resolve=>{const n=++id;pending.set(n,resolve);ws.send(JSON.stringify({id:n,method,params}));});
  const evaluate = async expression => {const r=await call('Runtime.evaluate',{expression,returnByValue:true,awaitPromise:true}); if(r.result.exceptionDetails) throw Error(r.result.exceptionDetails.text); return r.result.result.value;};
  const check = async (expression,label) => {for(let i=0;i<40;i++){if(await evaluate(expression))return;await new Promise(r=>setTimeout(r,100));}assert.fail(label);};
  await call('Page.navigate',{url:'http://127.0.0.1:19322/product/admin'});
  await check("typeof openRun==='function' && !!document.querySelector('#admin-evidence')",'admin loaded');
  for (const engine of ['Baseline','Proposed']) {
    for (const type of ['new-success','new-failed','historical']) {
      const run={run_id:type,user_id:'owner',question:'Synthetic question',engine,status:type==='new-failed'?'FAILED':'COMPLETED',outcome:type==='new-failed'?'failed':'answer'};
      await evaluate(`show('runs'); openRun(${JSON.stringify(run)})`);
      await check(`document.querySelectorAll('#run-detail .row strong')[2].textContent === ${JSON.stringify(type === 'historical' ? 'Unavailable' : '5.03 s')}`, `${engine} ${type} elapsed`);
      await evaluate("document.querySelector('#admin-evidence summary').click()");
      await check("document.querySelector('#admin-evidence-frame').contentDocument?.querySelectorAll('section.panel').length===5",`${engine} ${type} frame`);
      await check("(()=>{let d=document.querySelector('#admin-evidence-frame').contentDocument;return d.body.textContent.includes('Usage summary') && d.body.textContent.includes('Time breakdown') && d.body.textContent.includes('Trace timeline') && d.body.textContent.includes('Model usage attempts')})()",'shared sections');
      if(type==='historical') await check("document.querySelector('#admin-evidence-status').textContent.includes('unavailable') && document.querySelector('#admin-evidence-frame').contentDocument.body.textContent.includes('Timeline evidence is unavailable')",'historical unavailable');
      else await check("document.querySelector('#admin-evidence-frame').contentDocument.body.textContent.includes('Recorded public statement')",'structured retrieval');
      if(type==='new-failed') {
        await check("!!document.querySelector('#admin-evidence-frame').contentDocument.querySelector('.outcome-summary button')",'outcome action');
        await evaluate("document.querySelector('#admin-evidence-frame').contentDocument.querySelector('.outcome-summary button').click()");
        await check("document.querySelector('#admin-evidence-frame').contentDocument.querySelector('.event-record.outcome-highlight') != null",'terminal event highlighted');
      }
    }
  }
  await evaluate("fetch('/test/state?role=USER')");
  await check("fetch('/api/admin/runs/new-success').then(r=>r.status===403)",'admin endpoint forbidden for user');
  console.log('PASS: admin structured evidence, unavailable history, outcomes, engines and endpoint boundary'); ws.close();
})().catch(e=>{console.error(e);process.exit(1)});
