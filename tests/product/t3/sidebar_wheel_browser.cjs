// Real wheel-driven sidebar checks against result_table_server.py.
const assert = require('node:assert/strict');
(async()=>{
 const p=await(await fetch('http://127.0.0.1:19225/json')).json(), w=new WebSocket(p.find(x=>x.type==='page').webSocketDebuggerUrl);await new Promise(r=>w.onopen=r);
 let n=0;const m=new Map();w.onmessage=e=>{const x=JSON.parse(e.data);if(m.has(x.id)){m.get(x.id)(x);m.delete(x.id)}};
 const c=(method,params={})=>new Promise(r=>{m.set(++n,r);w.send(JSON.stringify({id:n,method,params}))});
 const evaluate=async expression=>{const x=await c('Runtime.evaluate',{expression,returnByValue:true,awaitPromise:true});if(x.result.exceptionDetails)throw Error(x.result.exceptionDetails.text);return x.result.result.value};
 for(const [width,height,scale] of [[1280,800,1],[1024,768,1.25],[390,844,1]]) {
  await c('Emulation.setDeviceMetricsOverride',{width,height,deviceScaleFactor:1,mobile:false}); await c('Emulation.setPageScaleFactor',{pageScaleFactor:scale});
  for(const count of [0,1,5,12,30,100]) {
   await fetch(`http://127.0.0.1:19321/test/history?count=${count}`);await c('Page.navigate',{url:'http://127.0.0.1:19321/product/user'});await new Promise(r=>setTimeout(r,200));
   for(let i=0;i<30;i++){if(await evaluate("document.querySelector('#sessions') && !document.querySelector('#sessions [role=status]')"))break;await new Promise(r=>setTimeout(r,100));}
   if(width<910) {await evaluate("document.querySelector('#sidebar-toggle').click()");await new Promise(r=>setTimeout(r,150));}
   const dimensions=await evaluate("(()=>{let s=document.querySelector('#sessions'),r=s.getBoundingClientRect(),brand=document.querySelector('.brand').getBoundingClientRect(),footer=document.querySelector('.sidebar-bottom').getBoundingClientRect();return {x:r.left+r.width/2,y:r.top+Math.min(40,r.height/2),brand:brand.top,footer:footer.top,client:s.clientHeight,scroll:s.scrollHeight}})()");
   let moved=false;
   for(let i=0;i<30;i++){
    const state=await evaluate("(()=>{let s=document.querySelector('#sessions');return {top:s.scrollTop,max:s.scrollHeight-s.clientHeight,count:s.querySelectorAll('.session').length,last:s.lastElementChild?.textContent||''}})()");
    if(count===0 || count>0 && state.count===count && state.last.includes(`Session ${count-1} `) && state.max-state.top<3)break;
    await c('Input.dispatchMouseEvent',{type:'mouseWheel',x:dimensions.x,y:dimensions.y,deltaX:0,deltaY:550}); await new Promise(r=>setTimeout(r,120));
    const next=await evaluate("document.querySelector('#sessions').scrollTop");if(next>state.top)moved=true;
   }
   const result=await evaluate("(()=>{let s=document.querySelector('#sessions'),rows=[...s.querySelectorAll('.session')],b=document.querySelector('.brand').getBoundingClientRect(),f=document.querySelector('.sidebar-bottom').getBoundingClientRect();return {count:rows.length,top:s.scrollTop,max:s.scrollHeight-s.clientHeight,last:rows.at(-1)?.textContent||'',clipped:rows.some(r=>[r.querySelector('strong'),r.querySelector('span')].some(t=>t.scrollHeight>t.clientHeight+1 || t.scrollWidth>t.clientWidth+1)),brand:b.top,footer:f.top,buttons:[...s.querySelectorAll('button')].map(b=>b.textContent)}})()");
   assert.equal(result.count,count,`load ${count} at ${width}/${scale}`);assert.ok(!result.clipped,`text ${count}`);assert.ok(!result.buttons.some(x=>x==='Next'||x==='Previous'));
   assert.ok(Math.abs(result.brand-dimensions.brand)<1 && Math.abs(result.footer-dimensions.footer)<1,'fixed sidebar');
   if(count>=12){assert.ok(moved || result.top>0,`wheel ${count}`);assert.ok(result.max-result.top<3,`last reachable ${count}`)}
  }
 }
 console.log('PASS: wheel, readable rows, fixed sidebar, incremental loading and all counts at desktop, page scale and mobile');w.close();
})().catch(e=>{console.error(e);process.exit(1)});
