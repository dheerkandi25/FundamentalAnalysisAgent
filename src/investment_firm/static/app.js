'use strict';
const $ = (id) => document.getElementById(id);
const terminal = new Set(['completed', 'incomplete', 'failed', 'interrupted']);
let selectedId = null, selectedRun = null, polling = null, loading = false, configReady = false;
const money = (value,currency='USD') => Number.isFinite(value) ? new Intl.NumberFormat('en-US', {style:'currency',currency,maximumFractionDigits:2}).format(value) : 'Missing';
const millions = (value) => Number.isFinite(value) ? (value / 1e6).toLocaleString('en-US', {maximumFractionDigits:1}) : '—';
const pct = (value) => Number.isFinite(value) ? (value * 100).toFixed(1) + '%' : '—';
const label = (value) => String(value || '').replaceAll('_',' ');
function element(tag, text, className) { const el = document.createElement(tag); if(text !== undefined) el.textContent = text; if(className) el.className = className; return el; }
function setText(id, text) { $(id).textContent = text || ''; }
function clear(id) { $(id).replaceChildren(); }
function list(id, items) { clear(id); for(const text of items) $(id).append(element('li', text)); }
function safeLink(url, text) { const a = element('a', text); if(/^https:\/\/(www\.)?sec\.gov\//.test(url) || /^https:\/\/data\.sec\.gov\//.test(url)) { a.href = url; a.target='_blank'; a.rel='noopener noreferrer'; } return a; }
async function api(path, options={}) { const response = await fetch(path, {headers:{'Content-Type':'application/json'}, ...options}); const data = await response.json(); if(!response.ok) throw new Error(data.error || 'Request failed.'); return data; }
function table(id, headers, rows) { clear(id); const t = element('table'), head = element('thead'), tr = element('tr'); for(const h of headers) tr.append(element('th',h)); head.append(tr); t.append(head); const body = element('tbody'); for(const row of rows){ const r = element('tr'); for(const item of row){ const cell = element('td'); if(item instanceof Node) cell.append(item); else cell.textContent = item; r.append(cell); } body.append(r); } if(!rows.length){const r=element('tr'), c=element('td','Not available yet.');c.colSpan=headers.length;r.append(c);body.append(r);} t.append(body); $(id).append(t); }

const paths={
  grid:'M3 3h7v7H3z M14 3h7v7h-7z M3 14h7v7H3z M14 14h7v7h-7z',
  chart:'M3 20h18 M5.5 16v-5 M12 16V4 M18.5 16V8',
  scale:'M12 3v17 M6 21h12 M3 6h18 M5 6l-3.5 8h7L5 6 M19 6l-3.5 8h7L19 6 M1.5 14q3.5 5 7 0 M15.5 14q3.5 5 7 0',
  file:'M6 2h8l5 5v15H5V2h1 M14 2v6h5 M8 12h8 M8 16h6',
  layers:'M2 7l10-5 10 5-10 5z M2 12l10 5 10-5 M2 17l10 5 10-5',
  pulse:'M2 12h5l3-9 4 18 3-9h5',
  history:'M3 4v6h6 M4 9a9 9 0 1 1 0 7 M12 7v5l3 2',
  search:'M18 10.5a7.5 7.5 0 1 1-15 0 7.5 7.5 0 0 1 15 0 M16 16l5 5',
  message:'M21 11.5a9 9 0 0 1-9 9c-1.7 0-3-.3-4.4-1L3 21l1.5-4.6A9 9 0 1 1 21 11.5z M8.5 11.6h.1 M12 11.6h.1 M15.5 11.6h.1',
  download:'M12 3v12 M7 10l5 5 5-5 M4 15v5h16v-5',
  refresh:'M3 4v6h6 M21 20v-6h-6 M4 10A8.5 8.5 0 0 1 20 8 M20 14A8.5 8.5 0 0 1 4 16',
  menu:'M3 6h18 M3 12h18 M3 18h18',plus:'M5 12h14 M12 5v14',close:'M6 6l12 12 M18 6L6 18',
  chevron:'M9 6l6 6-6 6',down:'M6 9l6 6 6-6',arrow:'M6 18L18 6 M6 6h12v12',
  upRight:'M4 18L18 4 M6 4h12v12',downRight:'M4 6l14 14 M6 20h12V8',
  line:'M3 18l6-7 4 3 8-10 M3 21h18',
  calendar:'M4 5h16v16H4z M8 3v4 M16 3v4 M4 10h16',
  alert:'M12 3l10 18H2L12 3z M12 10v4 M12 17h.1',
};
function icon(name){
  const ns='http://www.w3.org/2000/svg';
  const node=document.createElementNS(ns,'svg'),p=document.createElementNS(ns,'path');
  p.setAttribute('d',paths[name]);
  node.append(p);
  node.setAttribute('viewBox','0 0 24 24');node.setAttribute('class','icon');
  node.setAttribute('aria-hidden','true');
  return node;
}
for(const slot of document.querySelectorAll('[data-icon]'))slot.replaceWith(icon(slot.dataset.icon));

let historyRows=[];
const titleCase=text=>String(text).replace(/\b[A-Z]{3,}\b/g,word=>
  /^(LLC|PLC|USA|ASML|ADR|ETF|IBM|NVIDIA|AMD|SEC|AG|NVE|LVMH|AT&T)$/.test(word)?word:word[0]+word.slice(1).toLowerCase());
function companyName(value,ticker){
  if(!value)return ticker;
  return titleCase(value);
}
function mark(symbol,large=false){
  const node=element('span',symbol.length>5?symbol.slice(0,3):symbol,'badge'+(large?' large':''));
  node.setAttribute('aria-hidden','true');
  const hash=Array.from(symbol).reduce((n,c)=>n+c.charCodeAt(0),0);
  node.dataset.tone=({ASML:'blue',NVDA:'lime',RRX:'berry'})[symbol] || ['stone','berry','blue','lime','gold'][hash%5];
  return node;
}
const niceDate=date=>new Date(date).toLocaleDateString('en-US',{month:'short',day:'numeric',year:'numeric'});
function recent(){
  clear('recent-list');
  const seen=new Set();
  for(const run of historyRows){
    const symbol=run.request.ticker;
    if(!symbol || !run.latest_period || seen.has(symbol) || ['failed','interrupted'].includes(run.status))continue;
    const button=element('button',undefined,'recent-item');
    const name=companyName(run.company,symbol);
    const copy=element('span',undefined,'recent-copy');
    copy.append(element('strong',symbol),element('small',name));
    button.append(mark(symbol),copy);
    if(symbol===selectedRun?.request?.ticker)button.classList.add('selected');
    button.title=name;
    button.onclick=()=>selectRun(run.id);
    $('recent-list').append(button);
    seen.add(symbol);if(seen.size===5)break;
  }
  if(!seen.size)$('recent-list').append(element('p','Your company reports will appear here.','muted'));
}
function historyList(){
  clear('run-list');
  const phrase=$('filter-history').value.toLowerCase().trim();
  for(const run of historyRows){
    const discovery=run.request.kind==='discovery';
    const title=discovery?run.request.description:companyName(run.company,run.request.ticker);
    const info=[run.status,niceDate(run.created),new Date(run.created).toLocaleTimeString([],{hour:'2-digit',minute:'2-digit'})].join(' · ');
    if(![title,info,run.request.ticker,run.request.question].join(' ').toLowerCase().includes(phrase))continue;
    const b=element('button',undefined,'run-item'+(run.id===selectedId?' selected':''));
    const text=element('span');
    text.append(element('strong',title),element('small',info));
    b.append(discovery?icon('search'):mark(run.request.ticker),text,icon('chevron'));
    b.onclick=()=>{$('history-dialog').close();selectRun(run.id);};
    $('run-list').append(b);
  }
  if(!$('run-list').children.length)$('run-list').append(element('p',phrase?'No saved research matches.':'No research saved yet.','muted'));
}
async function refreshRuns(){
  historyRows=(await api('/api/runs?mode=live')).runs.filter(run=>run.request.mode==='live');
  recent();
  if($('history-dialog').open)historyList();
}
function showPanel(name){
  if(!selectedRun || selectedRun.request.kind==='discovery')return;
  for(const btn of document.querySelectorAll('.tab')){
    const active=btn.dataset.panel===name;
    btn.classList.toggle('active',active);
    if(active){btn.setAttribute('aria-current','page');setText('page-title',btn.textContent);}
    else btn.removeAttribute('aria-current');
  }
  for(const panel of document.querySelectorAll('.tab-panel'))panel.hidden=panel.id!==name;
  nav(false);
  window.scrollTo(0,0);
}
function nav(open){
  document.body.classList.toggle('nav-open',open);
  $('shade').hidden=!open;
  $('menu').setAttribute('aria-expanded',String(open));
  if(open)$('close-nav').focus();
}
function openDialog(id){
  nav(false);
  $('export-menu').open=false;
  if(id==='new-dialog')setText('form-error','');
  if(id==='ask-dialog')setText('ask-error','');
  $(id).showModal();
  if(id==='history-dialog'){
    $('filter-history').value='';historyList();
    refreshRuns().catch(e=>setText('page-error',e.message));
  }else if(id==='new-dialog'){
    ($('discovery-form').hidden?$('company-input'):$('discovery-description')).focus();
  }else if(id==='ask-dialog')$('followup-question').focus();
}
async function selectRun(id,followMatch=false){
  const changed=id!==selectedRun?.id;
  selectedId=id;
  clearTimeout(polling);
  nav(false);
  setText('page-error','');
  try {
    const run=await api('/api/runs/'+id+'?currency=USD');
    if(selectedId!==id)return;
    if(run.request.mode!=='live'){
      window.history.replaceState(null,'','/');
      await refreshRuns();
      return openHome();
    }
    const companyId=run.report?.direct_match && run.report.children?.[0]?.run_id;
    if(followMatch && companyId)return selectRun(companyId);
    if(changed){
      $('followup-question').value='';
      $('export-menu').open=false;
      window.scrollTo(0,0);
    }
    selectedRun=run;
    const discovery=run.request.kind==='discovery';
    $('export-menu').hidden=discovery||!run.report;
    $('export-csv').hidden=!run.report?.financials?.history?.length;
    if(changed){
      if(discovery){
        setText('page-title','Discovery');
        for(const tab of document.querySelectorAll('.tab')){
          tab.classList.remove('active');tab.removeAttribute('aria-current');
        }
      }else showPanel('overview');
    }
    render(run);
    if(new URLSearchParams(location.search).get('run')!==id)window.history.replaceState(null,'','?run='+id);
    if(changed || terminal.has(run.status))await refreshRuns();
    if(selectedId===id&&!terminal.has(run.status))polling=setTimeout(()=>selectRun(id,followMatch),2000);
  }catch(error){
    if(selectedId!==id)return;
    setText('page-error',error.message);
    if(changed){
      selectedRun=null;
      for(const section of ['run-section','discovery-section','export-menu','empty-state'])$(section).hidden=true;
      setText('page-title','Report unavailable');
      if(new URLSearchParams(location.search).get('run')!==id)await refreshRuns();
    }
  }
}
function canSearch(){
  return configReady && ['groq','openrouter'].includes(window.workbenchConfig?.provider);
}
function documentLink(doc,text){
  if(doc.source_type!=='Web excerpt') return safeLink(doc.url,text);
  try {
    const url=new URL(doc.url);
    if(url.protocol==='https:' && !url.username && !url.password){
      const link=element('a',text);
      link.href=url.href;
      link.target='_blank';
      link.rel='noopener noreferrer';
      return link;
    }
  } catch {}
  return document.createTextNode(text);
}
const checkLabels={
  customer_disclosure:'Found a customer concentration disclosure',
  annual_data:'Matched annual figures',recent_outlook:'Found a recent outlook passage',
  annual_risk:'Found an annual risk disclosure',web_material:'Retrieved web sources for review',
  no_new_material:'No new web source retrieved',reused_search:'Already searched this topic',
  search_deferred:'Search unavailable or budget reached',filings_only:'SEC filings only',
  awaiting_review:'Filings reviewed first'
};
function renderSources(run){
  const r=run.report || {}, docs=r.dossier?.documents || [], rounds=r.source_rounds || [];
  const cited=new Set();
  for(const event of run.events){
    for(const claim of event.payload?.report?.claims || []){
      for(const id of claim.evidence_ids)cited.add(id);
    }
  }
  clear('source-rounds');
  $('source-rounds-card').hidden=!rounds.length;
  $('source-coverage').hidden=!docs.length;
  const web=docs.filter(doc=>doc.source_type==='Web excerpt').length;
  const exhibits=docs.filter(doc=>doc.exhibit).length;
  setText('source-coverage',[docs.length-exhibits-web+' filings',exhibits+' SEC exhibits',web+' web excerpts','See Evidence library'].join(' · '));
  for(const round of rounds){
    const section=element('section',undefined,'source-round');
    section.append(element('h4','Round '+round.round+' · '+round.new_document_ids.length+' new sources'));
    for(const [index,question] of round.questions.entries()){
      section.append(element('p',question));
      const check=round.evidence_checks?.find(item=>item.question_index===index);
      if(check){
        const note=element('div',checkLabels[check.status] || label(check.status),'check-note');
        for(const key of check.evidence_ids){
          const item=r.excerpts?.find(e=>e.id===key) || r.dossier?.facts?.find(e=>e.id===key);
          if(item?.url)note.append(documentLink(item,item.title || label(item.metric)+' · '+item.period_end));
        }
        section.append(note);
      }
      for(const search of round.searches || []){
        if(search.question_index!==index)continue;
        if(search.web_query)section.append(element('p','Web search · '+search.web_query,'small'));
        section.append(element('p',search.web_note,'muted small'));
        if(search.input_tokens>0)section.append(element('p',search.input_tokens.toLocaleString('en-US')+' search input tokens','muted small'));
      }
    }
    const carried=r.rounds?.find(item=>item.round===round.round)?.carried_specialists;
    if(carried?.length)section.append(element('p','Reused earlier reviews · '+carried.map(label).join(', '),'muted small'));
    if(round.sec_note)section.append(element('p',round.sec_note,'muted'));
    if(round.web_query)section.append(element('p','Web search · '+round.web_query));
    if(round.web_note)section.append(element('p',round.web_note,'muted'));
    for(const id of round.new_document_ids){
      const doc=docs.find(item=>item.id===id);
      if(!doc)continue;
      const count=(r.excerpts || []).filter(item=>item.document_id===id && cited.has(item.id)).length;
      const row=element('div',undefined,'source-row');
      const date=doc.retrieved_at ? 'Retrieved '+doc.retrieved_at.slice(0,10)+' · ' : '';
      row.append(documentLink(doc,doc.title),element('small',date+(count ? count+' cited passage'+(count===1?'':'s') : 'No passage cited'),count?'cited':''));
      section.append(row);
    }
    $('source-rounds').append(section);
  }
}
function renderFindings(run,current){
  const r=run.report || {};
  const claims=current.research?.claims || [];
  clear('supported-findings');
  $('research-findings').hidden=!claims.length;
  setText('research-question',run.request.question || 'What the sources show');
  const evidence=new Map([...(r.excerpts || []),...(r.dossier?.facts || []),...(r.financials?.metrics || [])].map(item=>[item.id,item]));
  for(const claim of claims){
    const row=element('div',undefined,'finding');
    row.append(element('p',claim.text));
    for(const id of claim.evidence_ids){
      const item=evidence.get(id);
      if(!item)continue;
      const name=item.title || label(item.metric || item.name)+' · '+item.period_end;
      const citation=item.url ? documentLink(item,name) : element('span',name);
      citation.title=id;
      row.append(citation);
    }
    $('supported-findings').append(row);
  }
}

function openIssues(lead){
  if(lead?.questions?.length)return lead.questions;
  return (lead?.unresolved || []).map(question=>({question,priority:'Unresolved'}));
}
function summary(run){
  const r=run.report || {},d=r.dossier || {};
  const stats=$('summary-stats');
  stats.replaceChildren();
  const reports=run.events.filter(e=>e.payload?.report);
  const counts=[
    ['Sources',d.documents?.length || 0,'evidence'],['Financial facts',d.facts?.length || 0,'evidence'],
    ['Agent reviews',reports.length,'activity'],['Research rounds',r.rounds?.length || 0,'activity'],
    ['Open questions',r.lead?openIssues(r.lead).length:'—','memo']
  ];
  for(const [title,value,target] of counts){
    const btn=element('button');btn.append(element('strong',String(value)),element('span',title));
    btn.onclick=()=>showPanel(target);stats.append(btn);
  }
  setText('summary-decision',$('decision-label').textContent);
  setText('summary-text',$('client-summary').textContent);
}
function header(run,f,d,r){
  const ticker=run.request.ticker;
  const name=companyName(d.company,ticker);
  $('company-mark').replaceChildren(mark(ticker,true));
  $('ticker-badge').hidden= !d.company || name===ticker;
  setText('ticker-badge',ticker);
  setText('company-name',name);
  document.title=ticker+' · Fundamental — Research Workbench';
  const period=f.latest_period || f.history?.at(-1)?.period_end;
  const meta=$('report-meta');meta.replaceChildren(icon('calendar'));
  const fields=[period?'FY '+period.slice(0,4):null,r.fx?'USD':f.currency || d.currency,d.annual_form,
    'Report from '+niceDate(run.created)];
  for(const field of fields.filter(Boolean))meta.append(element('span',field));
  if(r.fx){
    const rate=element('a','Fixed ECB rate · '+r.fx.rate+' USD per '+r.fx.base+' · '+r.fx.date,'fx-link');
    rate.href='https://www.ecb.europa.eu/stats/policy_and_exchange_rates/euro_reference_exchange_rates/html/index.en.html';
    rate.target='_blank';rate.rel='noopener noreferrer';
    rate.title='All financial periods use this fixed exchange rate. Source excerpts retain their original currency.';
    meta.append(rate);
  }
  setText('run-meta',['Live research',r.provider || '', 'Version '+(r.version || 1)].filter(Boolean).join(' · '));
  const finished=terminal.has(run.status);
  const open=openIssues(r.lead).length;
  const status=$('run-status');
  const description=run.error?'Research stopped':!finished?titleCase(label(run.status)):
    r.decision==='insufficient_evidence'?(open?open+' open question'+(open>1?'s':''):'Limited evidence'):
    ({watchlist:'Watchlist',research_only:'Research only',reject:'Rejected'})[r.decision] || label(run.status);
  status.textContent=description[0].toUpperCase()+description.slice(1);
  status.classList.toggle('attention',!!run.error || r.decision==='insufficient_evidence' && finished);
  status.title='View the analyst assessment and open questions';
  $('live-progress').hidden=finished;
  const event=run.events.at(-1);
  if(!finished)setText('live-progress',event?label(event.agent)+' · '+event.message:'Queued for research');
}
function render(run) {
  if(run.request.kind==='discovery'){renderDiscovery(run);return;}
  $('discovery-section').hidden=true;
  $('empty-state').hidden=true;
  $('run-section').hidden=false;
  const r=run.report || {}, d=r.dossier || {}, f=r.financials || {}, v=f.valuation || {}, current=r.rounds?.at(-1) || {};
  header(run,f,d,r);
  renderSources(run);
  renderFindings(run,current);
  $('followup-web-options').hidden=!canSearch();
  if($('followup-web').runId!==run.id){
    $('followup-web').runId=run.id;
    $('followup-web').checked=Boolean(run.request.web_research);
  }
  const currency=f.currency || d.currency || 'USD';
  setText('quote-note',run.request.research_only?'Research only · No share price supplied. Values use fixed assumptions.':money(run.request.price)+' per share · '+run.request.price_date+' · User-supplied quote');
  setText('run-error',run.error || r.error || '');
  $('back-to-discovery').hidden=!run.request.discovery_id;
  $('back-to-discovery').onclick=()=>selectRun(run.request.discovery_id);
  $('run-progress').classList.toggle('done',terminal.has(run.status));
  for(const [id,suffix] of [['export-md','report.md'],['export-json','report.json']]){
    $(id).href='/api/runs/'+run.id+'/'+suffix+'?currency=USD';
  }
  const finished=terminal.has(run.status);
  const latestEvent=run.events.at(-1);
  const progress=latestEvent ? label(latestEvent.agent)+' · '+latestEvent.message : 'Waiting for the research team to start.';
  setText('decision-label',finished ? label(run.error ? 'research stopped' : r.decision || run.status) : 'Research in progress');
  const partial=current.research?.summary;
  const stopped=partial ? 'Partial researcher findings · '+partial : 'The run ended before a summary was ready. See Team activity for details.';
  setText('client-summary',r.client?.summary || (finished ? stopped : progress));
  setText('lead-summary',r.lead?.summary || (finished ? 'No lead assessment was produced.' : 'Awaiting lead analyst review.'));
  setText('challenger-summary',current.challenger?.summary || (finished ? 'No challenger review was produced.' : 'The challenger will examine the strongest case against investing.'));list('thesis-breakers',r.lead?.thesis_breakers || []);
  clear('open-questions');
  const questions=openIssues(r.lead);
  if(!questions.length)$('open-questions').append(element('p',r.lead?'No additional requests from the lead.':finished?'No research questions available.':'Research questions will appear here.','muted'));
  for(const q of questions){
    const p=element('p');
    p.append(element('strong',q.priority.toUpperCase()+' · '),document.createTextNode(q.question));
    $('open-questions').append(p);
    if(q.reason)$('open-questions').append(element('p',q.reason+' '+q.acceptance_criteria,'muted'));
    if(configReady && ['completed','incomplete'].includes(run.status) && r.dossier){
      const ask=element('button','Research this question ↗','text-link');
      ask.onclick=()=>{
        $('followup-question').value=[q.question,q.acceptance_criteria].filter(Boolean).join(' ').slice(0,2000);
        openDialog('ask-dialog');
      };
      $('open-questions').append(ask);
    }
  }
  setText('coverage',d.coverage || 'Source coverage is being determined.');list('limitations',[...new Set([...(r.limitations || []),...(r.guardrails || []),...(current.challenger?.unresolved || [])])]);
  $('followup-button').disabled=!configReady||!['completed','incomplete'].includes(run.status)||!r.dossier;

  for(const btn of document.querySelectorAll('[data-ask]'))btn.disabled=$('followup-button').disabled;
  Dashboard.render(run);
  summary(run);
  setText('valuation-method',v.method || 'No valuation available.');
  table('valuation-table',['Scenario','Value/share','Growth','Discount','Terminal growth','Margin of safety'],Object.entries(v.scenarios || {}).map(([name,x])=>[label(name),money(x.value_per_share,currency),pct(x.growth),pct(x.discount),pct(x.terminal_growth),pct(x.margin_of_safety)]));
  table('metric-table',['Metric','Period','Value','Formula','Input evidence IDs'],(f.metrics || []).map(x=>[label(x.name),x.period_end,x.unit==='ratio'?pct(x.value):money(x.value,x.unit),x.formula,x.input_ids.join(', ')]));
  clear('passages');for(const x of r.excerpts || []){const details=element('details',undefined,'passage');details.append(element('summary',x.title),element('p',x.id,'evidence-id'),element('p',x.location,'muted'),element('p',x.text),documentLink(x,x.source_type==='Web excerpt'?'Open web source ↗':'Open original filing ↗'));$('passages').append(details);}
  table('fact-table',['Metric','Period','Value','Filed','Tag','Evidence ID','Source'],(d.facts || []).map(x=>[label(x.metric),x.period_end,x.value.toLocaleString('en-US')+' '+x.unit,x.filed,x.tag,x.id,safeLink(x.url,x.form==='DEMO'?'Fictional source':x.form+' ↗')]));
  clear('source-snapshots');for(const x of d.snapshots || []){const block=element('div',undefined,'snapshot');const a=element('a','Download original snapshot ↓');a.href='/api/runs/'+run.id+'/sources/'+x.sha256;a.download='';block.append(element('p',x.url),element('p','SHA-256 '+x.sha256,'evidence-id'),a);$('source-snapshots').append(block);}
  clear('events');for(const x of run.events){const block=element('div',undefined,'event'), heading=element('div',undefined,'event-label');heading.append(element('span',label(x.agent)),element('span',new Date(x.created).toLocaleTimeString(),'event-time'));block.append(heading,element('p',x.message));const output=x.payload?.report;if(output){const details=element('details');details.append(element('summary','View supported claims and open questions'));const ul=element('ul');for(const claim of output.claims)ul.append(element('li',claim.text+' ['+claim.evidence_ids.join(', ')+']'));for(const gap of output.unresolved)ul.append(element('li','Unresolved: '+gap));for(const q of output.questions)ul.append(element('li',q.priority+': '+q.question+' · '+q.acceptance_criteria));details.append(ul);block.append(details);}$('events').append(block);}
}

function showHistory(){
  if(document.querySelector('dialog[open]'))return;
  openDialog('history-dialog');
}
$('menu').onclick=()=>nav(true);
$('shade').onclick=$('close-nav').onclick=()=>nav(false);
for(const btn of document.querySelectorAll('[data-panel],[data-go]')){
  btn.onclick=()=>{
    if(!selectedRun || selectedRun.request.kind==='discovery'){
      const report=historyRows.find(item=>item.latest_period);
      if(report)selectRun(report.id).then(()=>showPanel(btn.dataset.panel));
      else openDialog('new-dialog');
    }else showPanel(btn.dataset.panel || btn.dataset.go);
  };
}
for(const btn of document.querySelectorAll('[data-history]'))btn.onclick=showHistory;
for(const btn of document.querySelectorAll('[data-new]'))btn.onclick=()=>openDialog('new-dialog');
for(const btn of document.querySelectorAll('[data-ask]'))btn.onclick=()=>openDialog('ask-dialog');
for(const btn of document.querySelectorAll('[data-close]'))btn.onclick=()=>btn.closest('dialog').close();
$('filter-history').oninput=historyList;
$('refresh').onclick=async()=>{
  $('refresh').classList.add('refreshing');
  try{await refreshRuns();}catch(e){setText('page-error',e.message);}
  finally{$('refresh').classList.remove('refreshing');}
};
document.addEventListener('keydown',event=>{
  if(event.key==='Escape'){nav(false);$('export-menu').open=false;}
  if((event.ctrlKey||event.metaKey) && event.key.toLowerCase()==='k'){event.preventDefault();showHistory();}
});
document.addEventListener('click',event=>{
  if(!event.target.closest('#export-menu')||event.target.closest('.export-options'))$('export-menu').open=false;
});
async function submit(dialog,button,fields,path='/api/runs',direct=false){
  if(loading||!configReady)return;
  loading=true;
  const error=dialog==='ask-dialog'?'ask-error':'form-error';
  setText(error,'');$(button).disabled=true;
  try{
    const run=await api(path,{method:'POST',body:JSON.stringify(fields)});
    $(dialog).close();await selectRun(run.id,direct);
  }catch(e){setText(error,e.message);}
  finally{loading=false;if(button!=='followup-button'||$(dialog).open)$(button).disabled=false;}
}
function researchFields(form){
  const fields=Object.fromEntries(new FormData(form));
  fields.mode='live';
  if(canSearch())fields.web_research=$('web-research').checked;
  return fields;
}
const companyInput=$('company-input');
const lookupHint=$('company-status').textContent;
let lookup=null, lookupTimer=null;
function companyStatus(message,matched=false){
  setText('company-status',message);
  $('company-status').classList.toggle('matched',matched);
  clear('company-choices');
  $('company-choices').hidden=true;
}
function showCompany(company){
  companyStatus(companyName(company.company,company.ticker)+' · '+company.ticker+' · SEC listing',true);
}
function showChoices(result){
  if(!result.choices.length){
    companyStatus('No SEC match. Check the spelling or try the company’s full legal name.');
    return;
  }
  companyStatus(result.more?'Choose a listing or type more of the name.':'Select the company and listing you mean.');
  const list=$('company-choices');
  list.hidden=false;
  for(const choice of result.choices){
    const button=element('button',undefined,'company-choice');
    button.type='button';
    button.append(element('strong',choice.ticker),element('span',companyName(choice.company,choice.ticker)),
                  element('small','CIK '+choice.cik));
    button.onclick=()=>{
      companyInput.value=choice.company;
      lookup={query:choice.company,promise:Promise.resolve(choice)};
      showCompany(choice);
      $('start-button').focus();
    };
    list.append(button);
  }
}
function findCompany(){
  clearTimeout(lookupTimer);
  const query=companyInput.value.trim();
  if(!configReady || !query){
    if(!query)companyStatus('Enter a company name.');
    return Promise.resolve(null);
  }
  if(lookup?.query===query)return lookup.promise;
  const current=lookup={query};
  companyStatus('Checking the SEC directory…');
  current.promise=api('/api/companies/lookup',{method:'POST',body:JSON.stringify({company:query})})
    .then(result=>{
      if(current!==lookup || companyInput.value.trim()!==query)return null;
      if(result.match)showCompany(result.match);
      else showChoices(result);
      return result.match;
    }).catch(error=>{
      if(current===lookup){lookup=null;companyStatus(error.message);}
      return null;
    });
  return current.promise;
}
companyInput.oninput=()=>{
  clearTimeout(lookupTimer);
  lookup=null;
  setText('form-error','');
  companyStatus(lookupHint);
  if(companyInput.value.trim() && configReady)lookupTimer=setTimeout(findCompany,300);
};
let companySubmission=0;
$('new-dialog').addEventListener('close',()=>{companySubmission++;clearTimeout(lookupTimer);});
$('research-form').onsubmit=async event=>{
  event.preventDefault();
  if(!configReady || loading)return;
  const attempt=++companySubmission;
  const company=await findCompany();
  if(attempt!==companySubmission || !company || $('research-form').hidden || !$('new-dialog').open)return;
  const fields=researchFields(event.target);
  delete fields.company;
  fields.ticker=company.ticker;
  if($('research-only').checked){fields.research_only=true;delete fields.price;delete fields.price_date;}
  else fields.price=Number(fields.price);
  submit('new-dialog','start-button',fields);
};
$('discovery-form').onsubmit=event=>{
  event.preventDefault();
  const fields=researchFields(event.target);
  fields.kind='discovery';fields.max_companies=Number(fields.max_companies);
  submit('new-dialog','discover-button',fields,'/api/runs',true);
};
$('followup-form').onsubmit=event=>{
  event.preventDefault();
  if(!selectedId || selectedRun?.request.mode!=='live')return;
  const fields={question:$('followup-question').value,web_research:canSearch() && $('followup-web').checked};
  submit('ask-dialog','followup-button',fields,'/api/runs/'+selectedId+'/followup');
};
$('price-date').value=new Date().toISOString().slice(0,10);
function updateResearchInputs(){
  const researchOnly=$('research-only').checked;
  for(const name of ['price','price_date']){
    const field=$('research-form').elements.namedItem(name);
    field.disabled=researchOnly;
    field.required=!researchOnly;
    field.closest('label').hidden=researchOnly;
  }
}
$('research-only').addEventListener('change',updateResearchInputs);
updateResearchInputs();
function chooseInput(discovery){
  companySubmission++;
  $('discovery-form').hidden=!discovery;
  $('research-form').hidden=discovery;
  for(const [id,active] of [['choose-discovery',discovery],['choose-company',!discovery]]){
    $(id).classList.toggle('active',active);
    $(id).setAttribute('aria-pressed',String(active));
  }
  setText('form-error','');
  (discovery?$('discovery-description'):companyInput).focus();
}
$('choose-discovery').onclick=()=>chooseInput(true);
$('choose-company').onclick=()=>chooseInput(false);
function renderDiscovery(run){
  $('empty-state').hidden=true;$('run-section').hidden=true;$('discovery-section').hidden=false;
  const report=run.report || {};
  setText('discovery-description-view',run.request.description);setText('discovery-status',label(run.status));setText('discovery-error',run.error || report.error || '');
  $('discovery-progress').classList.toggle('done',terminal.has(run.status));
  for(const [id,suffix] of [['discovery-export','report.md'],['discovery-json','report.json']]){$(id).href='/api/runs/'+run.id+'/'+suffix+'?currency=USD';$(id).hidden=!run.report;}
  setText('discovery-summary',report.summary || (terminal.has(run.status) ? 'No shortlist was produced. Review the reason above.' : 'Checking the SEC directory and gathering evidence.'));list('discovery-criteria',report.criteria || []);list('discovery-limitations',report.limitations || []);
  clear('discovery-candidates');const children=new Map((report.children || []).map(child=>[child.ticker,child]));
  for(const candidate of report.candidates || []){const child=children.get(candidate.ticker), card=element('article',undefined,'card candidate-card');card.append(element('div',candidate.ticker+' · '+(child?label(child.status):'Awaiting research'),'eyebrow'),element('h3',candidate.company),element('p',candidate.reason),element('p','Selection evidence: '+candidate.evidence_ids.join(', '),'evidence-id'));card.append(element('h4','Unverified at selection'));const gaps=element('ul');for(const text of candidate.unverified_criteria)gaps.append(element('li',text));card.append(gaps);if(child){card.append(element('p',child.summary || 'The team is reviewing SEC evidence against your description.'));const open=element('button','Open fundamental research ↗','primary');open.onclick=()=>selectRun(child.run_id);card.append(open);}else{card.append(element('p',terminal.has(run.status)?'Research was not started. Check the run limits and errors.':'Research will start within this investigation.','muted'));}$('discovery-candidates').append(card);}
  clear('discovery-evidence');for(const item of report.evidence || []){const detail=element('details',undefined,'passage');detail.append(element('summary',item.id+' · '+item.source_ids.join(', ')),element('p',item.text));$('discovery-evidence').append(detail);}
  clear('discovery-sources');for(const source of report.sources || []){const a=element('a',source.id+' · '+source.title+' ↗');try{const u=new URL(source.url);if(u.protocol==='https:'){a.href=u.href;a.target='_blank';a.rel='noopener noreferrer';}}catch{}const row=element('p');row.append(a);$('discovery-sources').append(row);}
  const widget=$('search-widget');widget.hidden=!report.search_widget;if(report.search_widget){const src='/api/runs/'+run.id+'/search-widget';if(widget.getAttribute('src')!==src)widget.src=src;}else{widget.removeAttribute('src');}
  clear('discovery-events');for(const item of run.events){const event=element('div',undefined,'event');event.append(element('div',label(item.agent)+' · '+new Date(item.created).toLocaleTimeString(),'event-label'),element('p',item.message));$('discovery-events').append(event);}
}

function openHome(){
  const home=historyRows.find(row=>
    (row.latest_period && !['interrupted','failed'].includes(row.status)) || !terminal.has(row.status));
  if(home)return selectRun(home.id,true);
  setText('empty-title','Start with a company or an idea.');
  $('welcome').hidden=false;
  openDialog('new-dialog');
}
function configureResearch(config){
  window.workbenchConfig=config;
  configReady=config.live_ready===true;
  const provider=config.provider_label || 'your provider';
  setText('live-status',configReady?provider+' configured':'Setup required');
  $('live-status').classList.toggle('needs-setup',!configReady);
  setText('provider-note',configReady?'Google ADK · '+config.model:'Check your local .env');
  $('setup-note').hidden=configReady;
  if(!configReady){
    const reason=config.live_error || 'Check the provider key and SEC_USER_AGENT in your local .env.';
    setText('setup-note',reason+' Restart the server and refresh this page after setup.');
  }
  $('research-note').hidden=!configReady;
  setText('research-note','SEC evidence and your questions go to '+provider+'. Model and search fees may apply.');
  $('web-options').hidden=!canSearch();
  const cap=config.max_company_searches || 2;
  const limit='Up to '+cap+' extra model call'+(cap===1?'':'s')+' per company.';
  setText('search-limit',limit);
  setText('followup-limit','Search the web for unanswered questions. '+limit);
  $('start-button').disabled=$('discover-button').disabled=!configReady;
}
async function start(){
  Dashboard.init();
  try{
    configureResearch(await api('/api/config'));
  }catch(error){
    configureResearch({live_ready:false,live_error:'Unable to load research settings.'});
    throw error;
  }
  const id=new URLSearchParams(location.search).get('run');
  if(/^[a-f0-9]{32}$/.test(id))return selectRun(id);
  await refreshRuns();
  return openHome();
}
start().catch(error=>{setText('page-error','Could not load the workspace. '+error.message);setText('empty-title','Research unavailable');});
