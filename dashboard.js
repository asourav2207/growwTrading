'use strict';
let accessKey='',view='holdings',rows=[];
const $=s=>document.querySelector(s);
const titles={holdings:'Holdings',positions:'Cash positions',orders:'Today’s cash orders',margin:'Margin',profile:'Account settings'};
function show(){
 const box=$('#content');box.replaceChildren();
 const term=$('#filter').value.toLowerCase();
 const filtered=rows.filter(r=>JSON.stringify(r).toLowerCase().includes(term));
 if(!filtered.length){box.textContent='No matching records.';return;}
 const table=document.createElement('table'),head=document.createElement('thead'),hr=document.createElement('tr');
 const keys=[...new Set(filtered.flatMap(r=>Object.keys(r)))];
 for(const key of keys){let th=document.createElement('th');th.textContent=key.replaceAll('_',' ');hr.append(th);}head.append(hr);table.append(head);
 const body=document.createElement('tbody');
 for(const row of filtered){const tr=document.createElement('tr');for(const key of keys){const td=document.createElement('td');const v=row[key];td.textContent=v==null?'—':typeof v==='object'?JSON.stringify(v):String(v);tr.append(td);}body.append(tr);}table.append(body);box.append(table);
}
async function load(){
 $('#status').className='';$('#status').textContent='Fetching fresh account data…';$('#refresh').disabled=true;$('#heading').textContent=titles[view];rows=[];$('#content').replaceChildren();
 document.querySelectorAll('[data-view]').forEach(b=>b.classList.toggle('active',b.dataset.view===view));
 try{const r=await fetch('/api/'+view,{headers:accessKey?{Authorization:'Bearer '+accessKey}:{},cache:'no-store'});const d=await r.json();if(!r.ok)throw new Error(d.error||'Unable to retrieve account data');$('#login').hidden=true;
 const payload=d.data;const list=payload?.holdings??payload?.positions??payload?.order_list;
 rows=Array.isArray(list)?list:Array.isArray(payload)?payload:payload&&typeof payload==='object'?Object.entries(payload).map(([field,value])=>({field,value})):[];
 $('#status').textContent=`${rows.length} records · fetched ${new Date(d.as_of_utc).toLocaleString()}`;show();
 }catch(e){$('#status').className='error';$('#status').textContent=e.message;$('#login').hidden=false;}finally{$('#refresh').disabled=false;}
}
$('#connect').onclick=()=>{accessKey=$('#key').value.trim();$('#key').value='';load();};
$('#disconnect').onclick=()=>{accessKey='';rows=[];$('#key').value='';$('#content').replaceChildren();$('#login').hidden=false;$('#status').textContent='Disconnected in this tab. Close the local dashboard process to end local access.';};
$('#refresh').onclick=load;$('#filter').oninput=show;
document.querySelectorAll('[data-view]').forEach(b=>b.onclick=()=>{view=b.dataset.view;load();});load();
