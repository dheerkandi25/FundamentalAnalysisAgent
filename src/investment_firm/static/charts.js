'use strict';

// All visuals are derived from the selected report. No remote chart assets or market feeds.
const Dashboard = (() => {
  const ns='http://www.w3.org/2000/svg';
  const colors={revenue:'#097b67',net_income:'#8d82db',free_cash_flow:'#2bb4a0',operating_margin:'#df9336',net_margin:'#8775d1',capex:'#f1ae55'};
  const metrics={
    revenue:'Revenue', operating_income:'Operating income', net_income:'Net income',
    operating_cash_flow:'Operating cash flow',capex:'Capital expenditures',free_cash_flow:'Free cash flow',
    stock_compensation:'Stock compensation',diluted_shares:'Diluted shares',
    cash:'Cash & equivalents',long_term_debt:'Long-term debt',current_debt:'Current debt',
    equity:'Equity',assets:'Total assets',
    operating_margin:'Operating margin',net_margin:'Net margin',cash_conversion:'Cash conversion'
  };
  const definitions={
    revenue:'Annual sales reported by the company.',
    net_income:'Profit after expenses and taxes.',
    free_cash_flow:'Operating cash flow less capital expenditures for the same fiscal period.',
    operating_margin:'Operating income divided by revenue. Changes are in percentage points.'
  };
  const ratio=key=>['operating_margin','net_margin','cash_conversion'].includes(key);
  const finite=Number.isFinite;
  const fmt=(x,max=2,min=0)=>x.toLocaleString('en-US',{maximumFractionDigits:max,minimumFractionDigits:min});
  const dimensions=[[1e12,'T'],[1e9,'B'],[1e6,'M'],[1e3,'K'],[1,'']];
  const performance=['revenue','net_income','free_cash_flow'];
  const margins=['operating_margin','net_margin'];
  const plots=new Map();
  let rows=[],latest={},currency='USD',symbol='$',viewId,range=0,style='bar',hidden=new Set(),series,fx;
  let serial=0;
  const accent=key=>colors[key] || '#127f6c';
  const signed=(n,unit)=> (n<0?'−':n>0?'+':'')+fmt(Math.abs(n),1,1)+unit;
  function compact(value,key='',exact=false){
    if(!finite(value))return '—';
    if(ratio(key))return fmt(value*100,exact?2:1,1)+'%';
    const [div,suffix]=exact?[1,'']:dimensions.find(([limit])=>Math.abs(value)>=limit) || [1,''];
    return (value<0?'−':'')+(key==='diluted_shares'?'':symbol)+fmt(Math.abs(value)/div,2)+suffix;
  }
  function change(key,now,prior){
    const a=now?.[key],b=prior?.[key];
    if(!finite(a)||!finite(b))return null;
    const gap=(Date.parse(now.period_end)-Date.parse(prior.period_end))/86400000;
    if(!(gap>=330 && gap<=380))return null;
    if(ratio(key))return {delta:a-b,text:signed((a-b)*100,' pp')};
    if(b<=0)return null;
    return {delta:a-b,text:signed((a-b)*100/b,'%')};
  }
  function svg(tag,attributes={},text){
    const node=document.createElementNS(ns,tag);
    for(const [name,value] of Object.entries(attributes))node.setAttribute(name,String(value));
    if(text!==undefined)node.textContent=text;
    return node;
  }
  function linePath(points){
    return points.map((p,i)=>p?((points[i-1]?'L':'M')+p.join(' ')):'').join(' ');
  }
  function fillUnder(canvas,points,color,base){
    if(points.some(p=>!p)||points.length<2)return;
    const id='fade-'+(++serial);
    const gradient=svg('linearGradient',{id,x1:'0%',x2:'0%',y1:'0%',y2:'100%'});
    for(const [offset,opacity] of [[0,.21],[1,0]])gradient.append(svg('stop',{offset,'stop-opacity':opacity,'stop-color':color}));
    canvas.append(gradient,svg('path',{fill:'url(#'+id+')',d:linePath(points)+' L'+points.at(-1)[0]+' '+base+' L'+points[0][0]+' '+base+'Z'}));
  }
  function spark(key,data){
    const values=data.map(row=>row[key]),available=values.filter(finite);
    if(available.length<2)return null;
    const node=svg('svg',{viewBox:'0 0 112 44',class:'spark','aria-hidden':'true'});
    const min=Math.min(...available),max=Math.max(...available);
    const points=values.map((v,i)=>finite(v)?[3+i*103/(values.length-1),min===max?21:36-(v-min)/(max-min)*30]:null);
    const color=accent(key);
    fillUnder(node,points,color,44);
    node.append(svg('path',{d:linePath(points),stroke:color,fill:'none','stroke-width':2.25,'stroke-linejoin':'round','stroke-linecap':'round'}));
    points.forEach((p,i)=>{
      if(p && (i===points.length-1 || (!points[i+1]&&!points[i-1])))node.append(svg('circle',{cx:p[0],cy:p[1],r:3.2,fill:color}));
    });
    return node;
  }
  function statCards(){
    clear('stat-grid');
    const index=rows.indexOf(latest);
    for(const key of [...performance,'operating_margin']){
      const card=element('button',undefined,'stat');
      card.type='button';
      const caption=element('span',metrics[key],'stat-label');
      caption.append(icon('arrow'));
      const value=element('strong',compact(latest[key],key),'stat-value');
      const movement=element('span',undefined,'movement');
      const diff=change(key,latest,rows[index-1]);
      if(diff){
        const chip=element('span',undefined,'change '+(diff.delta>0?'positive':diff.delta<0?'negative':'neutral'));
        if(diff.delta!==0)chip.append(icon(diff.delta>0?'upRight':'downRight'));
        chip.append(diff.text.replace(/^[+−]/,''));
        movement.append(chip,element('span','YoY'));
        card.setAttribute('aria-label',metrics[key]+' '+value.textContent+', '+diff.text+' year over year. View history');
      }else movement.textContent='No comparison';
      card.append(caption,value,movement);
      const line=spark(key,rows.slice(0,index+1));
      if(line)card.append(line);
      card.onclick=()=>detail(key);
      $('stat-grid').append(card);
    }
  }
  function detail(key){
    setText('detail-title',metrics[key]);
    setText('detail-note',definitions[key]);
    $('metric-dialog').showModal();
    plot('detail-chart',rows,[key],'line');
    table('detail-table',['Period end',ratio(key)?'Margin':currency,'Year over year'],rows.map((row,i)=>[
      row.period_end,compact(row[key],key,true),change(key,row,rows[i-1])?.text || '—'
    ]).reverse());
  }
  function legend(id,keys){
    clear(id);
    for(const key of keys){
      const button=element('button',undefined,'legend-key');
      const swatch=element('span',undefined,'swatch');
      swatch.style.backgroundColor=accent(key);
      button.append(swatch,metrics[key]);
      button.setAttribute('aria-pressed',String(!hidden.has(key)));
      button.onclick=()=>{
        if(hidden.has(key))hidden.delete(key);
        else if(keys.filter(k=>!hidden.has(k)).length>1)hidden.add(key);
        else keys.forEach(k=>hidden.delete(k));
        overviewPlots();
        $(id).children[keys.indexOf(key)].focus({preventScroll:true});
      };
      $(id).append(button);
    }
  }
  function niceScale(values){
    const lo=Math.min(0,...values),hi=Math.max(0,...values);
    if(hi===lo)return {lo:0,hi:1,step:.25};
    const raw=(hi-lo)/4.5,unit=10**Math.floor(Math.log10(raw));
    const step=([1,1.5,2,2.5,3,4,5,6,8,10].find(n=>n*unit>=raw) || 10)*unit;
    return {lo:Math.floor(lo/step)*step,hi:Math.ceil(hi/step)*step,step};
  }
  function plot(id,records,keys,kind){
    const node=$(id);
    plots.set(node,{records,keys,kind});
    draw(node,records,keys,kind);
  }
  function draw(node,records,keys,kind){
    const width=node.clientWidth, height=node.clientHeight;
    node.replaceChildren();
    if(!width||!height)return;
    const values=records.flatMap(row=>keys.map(key=>row[key])).filter(finite);
    if(!values.length){node.append(element('p','No figures reported for this selection.','no-values'));return;}
    const canvas=svg('svg',{viewBox:'0 0 '+width+' '+height,width,height,role:'img',
      'aria-label':keys.map(k=>metrics[k]).join(', ')+' by fiscal year. Focus a year for values.'});
    const scale=niceScale(values);
    const maxAbs=Math.max(Math.abs(scale.hi),Math.abs(scale.lo));
    const [div,suffix]=dimensions.find(([limit])=>maxAbs>=limit) || [1,''];
    const top=12,bottom=height-28,left=width<350?43:52,right=width-9;
    const plotWidth=right-left, band=plotWidth/records.length;
    const y=value=>bottom-((value-scale.lo)/(scale.hi-scale.lo))*(bottom-top);
    const x=i=>kind==='bar'||records.length===1?left+band*(i+.5):left+8+i*(plotWidth-16)/(records.length-1);
    const count=Math.round((scale.hi-scale.lo)/scale.step);
    for(let i=0;i<=count;i++){
      const v=scale.lo+scale.step*i;
      const val=Math.abs(v)<scale.step*1e-6?0:v;
      const tick=ratio(keys[0])?fmt(val*100,2)+'%':(val<0?'−':'')+(keys[0]==='diluted_shares'?'':symbol)+fmt(Math.abs(val)/div,2)+(val===0?'':suffix);
      canvas.append(svg('line',{x1:left,y1:y(val),x2:right,y2:y(val),stroke:val===0?'#d6dfdd':'#e1e7e7','stroke-dasharray':val===0?'':'4 4'}));
      canvas.append(svg('text',{x:left-9,y:y(val)+4,'text-anchor':'end'},tick));
    }
    const cols=keys.length;
    const gap=Math.min(4,band*.046);
    const bar=Math.min(44,(band*.76-gap*(cols-1))/cols);
    for(const [k,key] of keys.entries()){
      const color=accent(key);
      const pts=records.map((row,i)=>finite(row[key])?[x(i),y(row[key])]:null);
      if(kind==='bar'){
        pts.forEach((p,i)=>{
          if(!p)return;
          const h=Math.abs(y(0)-p[1]),start=p[0]+(k-(cols-1)/2)*(bar+gap)-bar/2;
          const radius=Math.min(4,h/2,bar/3);
          const d='M0 '+h+' V'+radius+' Q0 0 '+radius+' 0 H'+(bar-radius)+' Q'+bar+' 0 '+bar+' '+radius+' V'+h+' Z';
          canvas.append(svg('path',{d,fill:color,transform:'translate('+start+' '+p[1]+') scale(1 '+(records[i][key]<0?-1:1)+')'}));
        });
      }else{
        if(cols===1 && scale.lo===0)fillUnder(canvas,pts,color,bottom);
        canvas.append(svg('path',{d:linePath(pts),fill:'none',stroke:color,'stroke-width':2.7,'stroke-linejoin':'round'}));
        for(const p of pts)if(p)canvas.append(svg('circle',{cx:p[0],cy:p[1],r:4,stroke:'white','stroke-width':1.7,fill:color}));
      }
    }
    const tip=element('div',undefined,'chart-tip');
    tip.hidden=true;
    const cursor=svg('line',{y1:top,y2:bottom,stroke:'#77908e','stroke-dasharray':'3 3',opacity:0});
    canvas.append(cursor);
    const close=()=>{tip.hidden=true;cursor.setAttribute('opacity',0);};
    let activeTip=null;
    for(const [i,row] of records.entries()){
      const date=row.period_end;
      const year=date.slice(0,4);
      const sameYear=records.some(other=>other!==row && other.period_end.startsWith(year));
      const tick=sameYear?date.slice(2,7):band<42?'’'+year.slice(2):year;
      canvas.append(svg('text',{x:x(i),y:height-5,'text-anchor':'middle'},tick));
      const start=i===0?left:(x(i)+x(i-1))/2;
      const end=i===records.length-1?right:(x(i)+x(i+1))/2;
      const values=keys.map(key=>metrics[key]+' '+compact(row[key],key,true));
      const hit=svg('rect',{x:start,y:top,width:end-start,height:bottom-top,fill:'transparent',class:'hit',tabindex:0,
          role:'img','aria-label':[date,...values].join(', ')});
      const show=()=>{
        if(activeTip===hit && !tip.hidden)return;
        activeTip=hit;
        tip.replaceChildren(element('strong',date));
        for(const key of keys){
          const item=element('div');
          item.append(element('span',metrics[key]),element('b',compact(row[key],key)));
          tip.append(item);
        }
        cursor.setAttribute('x1',x(i));cursor.setAttribute('x2',x(i));cursor.setAttribute('opacity',.5);
        tip.hidden=false;
        tip.style.left=Math.max(0,Math.min(width-tip.offsetWidth,(x(i)>width*.6?x(i)-tip.offsetWidth-8:x(i)+8)))+'px';
      };
      hit.onpointermove=show;hit.onpointerdown=show;hit.onfocus=show;hit.onblur=close;
      hit.onkeydown=e=>{if(e.key==='Escape')close();};
      canvas.append(hit);
    }
    node.onpointerleave=close;
    node.append(canvas,tip);
  }
  function overviewPlots(){
    const data=range?rows.slice(-range):rows;
    for(const btn of $('period-options').children){
      btn.setAttribute('aria-pressed',String(+btn.dataset.years===range));
      btn.hidden=+btn.dataset.years>=rows.length && +btn.dataset.years!==0;
    }
    for(const btn of $('chart-style').children)btn.setAttribute('aria-pressed',String(btn.dataset.style===style));
    legend('performance-legend',performance);
    legend('margin-legend',margins);
    plot('performance-chart',data,performance.filter(key=>!hidden.has(key)),style);
    plot('margin-chart',data,margins.filter(key=>!hidden.has(key)),'line');
  }

  function cashBreakdown(){
    const wrap=$('cash-visual');
    wrap.replaceChildren();
    const {operating_cash_flow:cfo,free_cash_flow:fcf,capex}=latest;
    const valid=canSplitCash(cfo,fcf,capex);
    const info=element('div',undefined,'cash-center');
    info.append(element('strong',compact(cfo)),element('span','Operating cash flow'));
    const donut=element('div',undefined,'donut');
    if(valid){
      const ring=svg('svg',{viewBox:'0 0 180 180','aria-hidden':'true'});
      const gap=Math.min(.65,Math.min(fcf,capex)/cfo*25);
      for(const [key,start] of [['free_cash_flow',0],['capex',fcf/cfo*100]]){
        const share=latest[key]/cfo*100;
        if(share===0)continue;
        ring.append(svg('circle',{r:75,cx:90,cy:90,'stroke-width':22,fill:'none',stroke:accent(key),
          'stroke-dasharray':(share-gap)+' 100',pathLength:100,transform:'rotate('+(-90+(start+gap/2)*3.6)+' 90 90)'}));
      }
      donut.append(ring);
    }else{
      donut.classList.add('plain');
      info.append(element('span',fcf<0?'Capital spending exceeded cash from operations.':'Insufficient data for a breakdown.'));
    }
    donut.append(info);wrap.append(donut);
    for(const key of ['free_cash_flow','capex']){
      const line=element('div',undefined,'cash-row');
      const swatch=element('span',undefined,'swatch');swatch.style.backgroundColor=accent(key);
      line.append(swatch,element('span',key==='capex'?'Capex':metrics[key]));
      if(valid)line.append(element('small',pct(latest[key]/cfo)));
      line.append(element('strong',compact(latest[key])));
      wrap.append(line);
    }
  }
  function canSplitCash(cfo,fcf,capex){
    return cfo>0 && [cfo,fcf,capex].every(finite) && fcf>=0 && capex>=0 && Math.abs(cfo-fcf-capex)<.01;
  }
  function barRow(root,title,amount,text,max,color){
    const item=element('div',undefined,'bar-row');
    const row=element('div',undefined,'bar-caption');
    row.append(element('span',title),element('strong',text));item.append(row);
    const track=element('div',undefined,'bar-track');
    if(finite(amount) && max>0 && amount>=0){
      const fill=element('div');
      fill.style.width=(100*amount/max)+'%';
      fill.style.backgroundColor=color;
      track.append(fill);
    }else if(amount<0)track.hidden=true;
    item.append(track);root.append(item);
  }
  function balance(){
    const wrap=$('balance-bars');wrap.replaceChildren();
    const keys=['assets','equity','cash','long_term_debt','current_debt'];
    const max=Math.max(0,...keys.map(k=>latest[k]).filter(finite));
    const palette=['#107e6b','#57b69f','#878acf','#eaa353','#efc78a'];
    keys.forEach((key,i)=>barRow(wrap,metrics[key],latest[key],compact(latest[key]),max,palette[i]));
  }
  function statements(){
    const selector=$('trend-metric');
    const key=selector.value || 'revenue';
    selector.replaceChildren();
    for(const [id,name] of Object.entries(metrics))if(rows.some(r=>finite(r[id])))selector.add(new Option(name,id));
    if(rows.some(r=>finite(r[key])))selector.value=key;
    selector.onchange=()=>plot('trend-chart',rows,[selector.value],'bar');
    selector.onchange();
    setText('financial-units','Annual figures in '+currency+' millions. Shares in millions. A dash indicates missing data.');
    table('financial-table',['Fiscal period',...rows.map(r=>r.period_end)],
      Object.entries(metrics).map(([id,name])=>[name,...rows.map(r=>ratio(id)?pct(r[id]):millions(r[id]))]));
  }
  function valuation(v){
    const wrap=$('scenario-chart');wrap.replaceChildren();
    const cases=Object.entries(v.scenarios || {});
    const data=v.sensitivity || [];
    $('sensitivity-card').hidden=!data.length;
    $('valuation-table').hidden=!cases.length;
    list('valuation-limits',v.limitations || []);
    if(!v.available || !cases.length){
      const reason=v.missing?.length ? 'Missing inputs include '+v.missing.map(label).join(', ')+'.' : 'The required cash flow, share or coverage checks did not pass.';
      wrap.append(element('p','Valuation unavailable. '+reason,'muted'));
      return;
    }
    const max=Math.max(...cases.map(([,c])=>c.value_per_share));
    for(const [name,c] of cases){
      const caption=name[0].toUpperCase()+name.slice(1)+' case';
      barRow(wrap,caption,c.value_per_share,money(c.value_per_share,currency),max,
        {bear:'#d88a4c',base:'#0c826e',bull:'#837acd'}[name]);
    }
    if(!data.length)return;
    const rates=Array.from(new Set(data.map(row=>row.discount))).sort((a,b)=>a-b);
    const growth=Array.from(new Set(data.map(row=>row.growth))).sort((a,b)=>a-b);
    const values=data.map(r=>r.value_per_share),min=Math.min(...values),high=Math.max(...values);
    setText('sensitivity-note','Illustrative value per share by discount rate and growth rate, with '+pct(data[0].terminal_growth)+' terminal growth. Darker shading indicates a higher modeled value.');
    table('sensitivity-table',['Discount ↓ / Growth →',...growth.map(pct)],rates.map(rate=>[
      pct(rate),...growth.map(g=>{
        const item=data.find(r=>r.discount===rate && r.growth===g);
        if(!item)return '—';
        const tile=element('span',money(item.value_per_share,currency),'heat');
        const shade=(item.value_per_share-min)/(high-min || 1);
        tile.classList.add('heat-'+Math.round(shade*4));
        return tile;
      })
    ]));
  }
  function render(run){
    const f=run.report?.financials || {};
    if(viewId!==run.id){
      viewId=run.id;style='bar';range=0;hidden.clear();series=null;plots.clear();
      $('trend-metric').replaceChildren();
    }
    if(series===JSON.stringify(f))return;
    series=JSON.stringify(f);
    rows=f.history || [];
    latest=rows.find(row=>row.period_end===f.latest_period) || rows.at(-1) || {};
    fx=run.report?.fx;
    if(f.currency && f.currency!=='USD')throw Error('USD conversion is unavailable. Reload the report to try again.');
    $('visual-overview').hidden=!rows.length;
    $('no-history').hidden=!!rows.length;
    setText('no-history',terminal.has(run.status)?'Annual figures are unavailable for this report. Check Team activity for details.':'Gathering financial statements. Charts will appear as the filings are processed.');
    for(const tag of document.querySelectorAll('.fiscal-year'))tag.textContent=latest.period_end?'FY '+latest.period_end.slice(0,4):'';
    if(rows.length){statCards();overviewPlots();cashBreakdown();balance();}
    statements();
    valuation(f.valuation || {});
  }
  function download(){
    if(!rows.length)return;
    const columns=Object.keys(metrics);
    const data=[['Period end',...columns.map(k=>metrics[k]+(ratio(k)?' (ratio)':k==='diluted_shares'?' (shares)':' ('+currency+')'))],
      ...rows.map(row=>[row.period_end,...columns.map(k=>finite(row[k])?row[k]:'')])];
    if(fx){
      data[0].push('ECB reference date','USD per '+fx.base);
      for(const row of data.slice(1))row.push(fx.date,fx.rate);
    }
    const blob=new Blob([data.map(row=>row.join(',')).join('\r\n')],{type:'text/csv;charset=utf-8'});
    const a=element('a');a.href=URL.createObjectURL(blob);
    a.download=selectedRun.request.ticker+'-'+selectedRun.request.mode+'-annual-'+currency+'.csv';
    a.click();setTimeout(()=>URL.revokeObjectURL(a.href),1000);
  }
  function init(){
    for(const button of $('period-options').children)button.onclick=()=>{range=Number(button.dataset.years);overviewPlots();};
    for(const button of $('chart-style').children)button.onclick=()=>{style=button.dataset.style;overviewPlots();};
    $('export-csv').onclick=download;
    const observer=new ResizeObserver(entries=>{
      for(const {target} of entries){
        const data=plots.get(target);
        if(data && target.clientWidth)draw(target,data.records,data.keys,data.kind);
      }
    });
    for(const node of document.querySelectorAll('.plot'))observer.observe(node);
  }
  return {init,render,compact,change,niceScale,canSplitCash};
})();
