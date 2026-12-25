'use strict';
const test = require('node:test');
const assert = require('node:assert/strict');
const {readFileSync} = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

const asset = name => readFileSync(path.join(__dirname, '..', 'src', 'investment_firm', 'static', name), 'utf8');
const dashboard = vm.runInNewContext(asset('charts.js') + '\nDashboard;');

test('dashboard controls are unique and wired to existing elements', () => {
  const html = asset('index.html');
  const ids = Array.from(html.matchAll(/\bid="([^"]+)"/g), m => m[1]);
  assert.equal(new Set(ids).size, ids.length);
  const code = asset('app.js') + asset('charts.js');
  for (const [,id] of code.matchAll(/\$\('([^']+)'\)/g))assert.ok(ids.includes(id),id);
  for (const [,id] of html.matchAll(/data-(?:panel|go)="([^"]+)"/g))assert.ok(ids.includes(id),id);
});

test('company and discovery forms require live setup and always submit live research', async () => {
  const elements = new Map();
  const getElementById = id => {
    if (!elements.has(id)) elements.set(id, {
      addEventListener(){}, classList:{toggle(){}}, elements:{namedItem:getElementById},
      replaceChildren(){this.children=[];}, append(item){this.children.push(item);},
      setAttribute(){}, focus(){}, showModal(){this.open=true;},
      closest(){return {};}, checked:true
    });
    return elements.get(id);
  };
  const requests = [];
  const context = vm.createContext({
    window:{}, setTimeout, clearTimeout, document:{getElementById, body:getElementById('body'), createElement:()=>({append(){}}),
      querySelectorAll:()=>[], addEventListener(){}},
    Dashboard:{init(){}}, FormData: class {constructor(form){return Object.entries(form);}},
    fetch:async (url,options)=>{
      if(url==='/api/config')return {ok:true,json:async()=>({live_ready:false,live_error:'Missing Groq key.'})};
      if(url==='/api/runs?mode=live')return {ok:true,json:async()=>({runs:[{request:{mode:'demo'}}]})};
      if(url==='/api/companies/lookup'){
        const {company}=JSON.parse(options.body);
        const listing={company:'MICROSOFT CORP',ticker:'MSFT',cik:'0000789019'};
        if(company==='Micro')return {ok:true,json:async()=>({match:null,choices:[listing]})};
        return {ok:true,json:async()=>({match:company==='Microsoft'?listing:null,choices:[]})};
      }
      requests.push(JSON.parse(options.body));
      return {ok:false,json:async()=>({error:'Test request stopped.'})};
    },
    location:{search:''}, URLSearchParams
  });
  await vm.runInContext(asset('app.js'),context);
  assert.equal(getElementById('new-dialog').open,true);
  assert.ok(!getElementById('page-error').textContent);
  assert.equal(vm.runInContext('historyRows.length',context),0);
  assert.match(getElementById('setup-note').textContent,/Missing Groq key/);
  for(const id of ['start-button','discover-button'])assert.equal(getElementById(id).disabled,true);
  const send=async (id,fields)=>{
    if(id==='research-form')getElementById('company-input').value=fields.company;
    getElementById(id).onsubmit({preventDefault(){},target:fields});
    await new Promise(resolve=>setImmediate(resolve));
  };
  await send('research-form',{company:'Microsoft'});
  assert.equal(requests.length,0);
  context.configureResearch({live_ready:true,provider:'groq',provider_label:'Groq'});
  assert.equal(getElementById('setup-note').hidden,true);
  for(const id of ['start-button','discover-button'])assert.equal(getElementById(id).disabled,false);
  await send('research-form',{company:'No such company'});
  assert.match(getElementById('company-status').textContent,/No SEC match/);
  await send('research-form',{company:'Micro'});
  assert.equal(requests.length,0);
  getElementById('company-choices').children[0].onclick();
  await send('research-form',{company:'MICROSOFT CORP'});
  await send('research-form',{company:'Microsoft',question:'Do earnings convert to cash?'});
  assert.match(getElementById('company-status').textContent,/MSFT/);
  await send('discovery-form',{description:'Semiconductor companies',max_companies:'2'});
  assert.deepEqual(requests,[
    {ticker:'MSFT',mode:'live',web_research:true,research_only:true},
    {ticker:'MSFT',mode:'live',web_research:true,research_only:true,question:'Do earnings convert to cash?'},
    {description:'Semiconductor companies',max_companies:2,mode:'live',web_research:true,kind:'discovery'}
  ]);
});

test('a margin change uses percentage points, a dollar change uses percentages', () => {
  const last = {period_end:'2024-12-31', revenue: 100, operating_margin: .35};
  const now = {period_end:'2025-12-31', revenue: 125, operating_margin: .33};
  assert.equal(dashboard.change('revenue',now,last).text, '+25.0%');
  assert.equal(dashboard.change('operating_margin',now,last).text, '−2.0 pp');
  assert.equal(dashboard.compact(32667300000), '$32.67B');
  assert.equal(dashboard.compact(null), '—');
});

test('missing annual observations and nonpositive bases do not show misleading growth', () => {
  const now = {period_end:'2025-12-31',net_income:100};
  for (const base of [undefined,0,-20]){
    assert.equal(dashboard.change('net_income',now,{period_end:'2024-12-31',net_income:base}),null);
  }
  assert.equal(dashboard.change('net_income',now,{period_end:'2023-12-31',net_income:95}),null);
});

test('a cash split requires aligned, available, nonnegative parts', () => {
  assert.ok(dashboard.canSplitCash(12658500000,11084900000,1573600000));
  assert.ok(dashboard.canSplitCash(100,100,0));
  for(const amounts of [[20,-5,25],[10,9,2],[0,0,0],[20,null,undefined],[-6,-9,3]]){
    assert.equal(dashboard.canSplitCash(...amounts),false);
  }
});

test('chart axes include zero and every signed value without division by zero', () => {
  for(const data of [[0],[.003,.12],[32300000000,11000000000],[-150,-8],[-120,110]]){
    const {lo,hi,step} = dashboard.niceScale(data);
    assert.ok(lo<=Math.min(0,...data) && hi>=Math.max(0,...data));
    assert.ok(hi>lo && Number.isFinite(step) && step>0);
  }
});
