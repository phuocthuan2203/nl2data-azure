// Run against a locally served product workspace with a Chrome DevTools endpoint.
const assert = require('node:assert/strict');
(async () => {
  const port = process.argv[2] || '19223';
  const pages = await (await fetch(`http://127.0.0.1:${port}/json`)).json();
  const page = pages.find(item => item.type === 'page' && item.url.includes('/product/user'));
  assert.ok(page, 'product workspace must be open');
  const ws = new WebSocket(page.webSocketDebuggerUrl);
  await new Promise(resolve => ws.addEventListener('open', resolve));
  let id = 0;
  const pending = new Map();
  ws.addEventListener('message', event => {
    const message = JSON.parse(event.data);
    if (pending.has(message.id)) { pending.get(message.id)(message); pending.delete(message.id); }
  });
  const call = (method, params = {}) => new Promise(resolve => {
    const request = ++id;
    pending.set(request, resolve);
    ws.send(JSON.stringify({id: request, method, params}));
  });
  const evaluate = async expression => {
    const response = await call('Runtime.evaluate', {expression, returnByValue: true, awaitPromise: true});
    if (response.result.exceptionDetails) throw Error(response.result.exceptionDetails.text);
    return response.result.result.value;
  };
  const check = async (expression, description) => assert.ok(await evaluate(expression), description);
  for (const engine of ['Baseline', 'Proposed']) {
    await evaluate(`openRun('${engine}', 'Test', '${engine}')`);
    await check("document.querySelectorAll('#result-content .table-scroll:not(.result-modal-scroll) tbody tr').length === 10 && document.querySelector('#result-content').textContent.includes('40 available rows')", `${engine} API result`);
  }
  await evaluate("[...document.querySelectorAll('.result-pagination button')].find(b => b.textContent === 'Next').click()");
  await check("document.querySelector('.result-pagination').textContent.includes('Page 2 of 4')", 'next page');
  await evaluate("[...document.querySelectorAll('#result-content button')].find(b => b.textContent === 'View all').click()");
  await check("document.querySelector('.result-modal').open && document.querySelectorAll('.result-modal tbody tr').length === 40 && getComputedStyle(document.querySelector('.main')).overflowY === 'hidden'", 'modal and background lock');
  await check("(()=>{const s=document.querySelector('.result-modal-scroll'), h=s.querySelector('th'), y=h.getBoundingClientRect().top; s.scrollTop=300; return s.scrollTop>0 && Math.abs(h.getBoundingClientRect().top-y)<2 && s.scrollHeight>s.clientHeight})()", 'internal scroll and sticky header');
  await check("(()=>{const s=document.querySelector('.result-modal-scroll'); s.querySelector('td').textContent='wide '.repeat(400); s.scrollLeft=500; return s.scrollWidth>s.clientWidth && s.scrollLeft>0 && document.querySelector('.result-modal').scrollWidth<=document.querySelector('.result-modal').clientWidth})()", 'horizontal overflow stays in modal');
  await call('Input.dispatchKeyEvent', {type:'keyDown', key:'Escape', code:'Escape', windowsVirtualKeyCode:27});
  await call('Input.dispatchKeyEvent', {type:'keyUp', key:'Escape', code:'Escape', windowsVirtualKeyCode:27});
  await new Promise(resolve => setTimeout(resolve, 50));
  await check("!document.querySelector('.result-modal').open && document.querySelector('.result-pagination').textContent.includes('Page 2 of 4') && document.activeElement.textContent === 'View all'", 'Escape, focus, page preserved');
  await evaluate("[...document.querySelectorAll('#result-content button')].find(b => b.textContent === 'View all').click(); document.querySelector('.result-modal button').click()");
  await new Promise(resolve => setTimeout(resolve, 50));
  await check("!document.querySelector('.result-modal').open && !document.body.classList.contains('result-modal-open')", 'close button');
  for (const n of [0, 1, 10, 11, 35, 1000]) {
    const result = await evaluate(`(()=>{const h=document.createElement('div'), data={columns:[{name:'A'}],rows:Array.from({length:${n}},(_,i)=>[{value:i}]),row_count:${n},is_complete:false};const node=resultPages(data,h);return {visible:node.querySelectorAll('.table-scroll:not(.result-modal-scroll) tbody tr').length,button:!!h.querySelector('button'), warning:node.textContent.includes('Result is incomplete'), label:node.textContent.includes('${n} available')};})()`);
    assert.deepEqual(result, {visible: Math.min(n, 10), button: n > 10, warning: true, label: true}, `size ${n}`);
  }
  await call('Emulation.setDeviceMetricsOverride', {width: 390, height: 844, deviceScaleFactor: 1, mobile: true});
  await evaluate("[...document.querySelectorAll('#result-content button')].find(b => b.textContent === 'View all').click()");
  await check("(()=>{const d=document.querySelector('.result-modal'),s=d.querySelector('.result-modal-scroll'); return d.getBoundingClientRect().width <= innerWidth && ['auto','scroll'].includes(getComputedStyle(s).overflowX) && getComputedStyle(d).maxHeight !== 'none'})()", 'mobile modal confines overflow');
  await evaluate("document.querySelector('.result-modal').close(); openRun('Baseline','Test','Baseline')");
  await evaluate("document.querySelector('#trace').hidden=false; trace()");
  await new Promise(resolve => setTimeout(resolve, 300));
  await check("document.querySelector('#evidence-frame').contentDocument.querySelectorAll('.bounded-timeline .step').length===4", 'short baseline timeline');
  await check("(()=>{const t=document.querySelector('#evidence-frame').contentDocument.querySelector('.bounded-timeline'); return [...t.querySelectorAll('.op')].slice(0,3).map(x=>x.textContent).join('|')==='Proposed workflow|Interpreter|SQL execution' && t.textContent.includes('Within: Proposed workflow')})()", 'baseline chronological order and parent');
  await check("(()=>{const d=document.querySelector('#evidence-frame').contentDocument, rows=[...d.querySelectorAll('.bounded-timeline .step')];return rows[1].textContent.includes('Question: How many accounts?') && rows[1].textContent.includes('Decision: ACCEPT') && rows[1].textContent.includes('Validation: SUPPORTED 1') && rows[3].textContent.includes('Input: Unavailable') && rows[3].textContent.includes('Output: Unavailable')})()", 'baseline recorded model summaries and missing evidence');
  await evaluate("openRun('Proposed','Test','Proposed')");
  await evaluate("document.querySelector('#trace').hidden=false; trace()");
  await new Promise(resolve => setTimeout(resolve, 300));
  await check("(()=>{const f=document.querySelector('#evidence-frame'),d=f.contentDocument,c=d.querySelectorAll('.table tbody td');return c.length===7 && c[4].textContent==='—' && c[5].textContent==='1.20 s' && c[6].textContent.includes('$0.00000003') && getComputedStyle(c[6]).textAlign==='right' && !d.body.textContent.includes('Values reflect recorded evidence')})()", 'usage formatting and redundant text');
  await check("(()=>{const d=document.querySelector('#evidence-frame').contentDocument,t=d.querySelector('.bounded-timeline'); return t.scrollHeight>t.clientHeight && t.textContent.includes('Graph retrieval') && t.textContent.includes('K012') && t.textContent.includes('DEPENDS_ON') && t.textContent.includes('Count customers.') && t.textContent.includes('count customers') && t.textContent.includes('0.005') && t.textContent.includes('Interpret the question') && t.textContent.includes('K012 DEPENDS_ON K013') && t.textContent.includes('Within: Proposed workflow') && [...t.querySelectorAll('.op')].slice(0,3).map(x=>x.textContent).join('|')==='Proposed workflow|Interpreter|SQL execution' && t.textContent.includes('16.78 ms') && t.textContent.includes('0.10 ms')})()", 'timeline, graph and parent');
  await evaluate("document.querySelector('#evidence-frame').contentDocument.querySelectorAll('.bounded-timeline .step')[1].querySelector('summary').click()");
  await check("document.querySelector('#evidence-frame').contentDocument.querySelectorAll('.bounded-timeline .step')[1].querySelector('details').open", 'expanded model component');
  await check("(()=>{const rows=[...document.querySelector('#evidence-frame').contentDocument.querySelectorAll('.bounded-timeline .step')];const t=rows[1].textContent;return t.includes('Knowledge needs: account count') && t.includes('Knowledge: K012') && t.includes('Validation SQL: SELECT count(*)') && t.includes('Public SQL: SELECT count(*)')})()", 'proposed model inputs and outputs');
  await check("decimalCurrency(3e-8)==='$0.00000003' && decimalCurrency(1e-12)==='$0.000000000001' && readableDuration(null)==='—' && readableDuration(42)==='42.00 ms' && readableDuration(0.000001)==='0.0000010 ms' && readableDuration(1850)==='1.85 s'", 'formatting edge cases');
  await evaluate("(()=>{document.querySelector('#evidence-frame').style.height='2500px'; const d=document.querySelector('#evidence-frame').contentDocument; const extra=d.createElement('div'); extra.style.height='25px'; d.body.append(extra); setTimeout(()=>extra.remove(),100)})()");
  const heightCheck = "(()=>{const f=document.querySelector('#evidence-frame');return Math.abs(parseFloat(f.style.height)-f.contentDocument.body.getBoundingClientRect().height)<3 && parseFloat(f.style.height)<2000})()";
  for (let i = 0; i < 30 && !(await evaluate(heightCheck)); i++) await new Promise(resolve => setTimeout(resolve, 100));
  await check(heightCheck, 'iframe shrinks to actual content height');
  console.log('PASS: both engines, pagination, modal, mobile, trace height, usage formatting and missing values');
  ws.close();
})().catch(error => { console.error(error); process.exit(1); });
