'use strict';
const el=id=>document.getElementById(id), html=(id,s)=>el(id).innerHTML=s;
const num=(x,k=1)=>Number.isFinite(x)?x.toFixed(k):'—', pct=x=>Number.isFinite(x)?num(100*x)+'%':'—';
const date=x=>x?x.slice(0,4)+'-'+x.slice(4,6)+'-'+x.slice(6,8):'—';
const empty=s=>'<div class="empty">'+s+'</div>';
function grid(pairs){return '<div class="grid">'+pairs.map(([k,v])=>'<div><small>'+k+'</small><b>'+v+'</b></div>').join('')+'</div>'}
function table(head,rows,sel=''){
 return '<div class="scroll"><table><thead><tr>'+head.map(x=>'<th>'+x+'</th>').join('')+'</tr></thead><tbody>'+rows.map(r=>'<tr class="'+(sel===r[0]?'active':'')+'">'+r.map(x=>'<td>'+x+'</td>').join('')+'</tr>').join('')+'</tbody></table></div>'
}
const names={'P0.1':'P0.1 价格','hold':'买入持有',dca:'分月定投',MA60:'MA60',PE:'低估值',V1:'V1 基准',V2:'V2 实验',CSI300:'沪深300'};
const labels=['估值','盈利','恐慌','宽度','宏观','催化'];
let data,ledger,review,sector,study,model='V1',nonce=0;
const read=async name=>{
 const r=await fetch('data/'+name+'.json',{cache:'no-store'});
 if(!r.ok)throw Error('no feed');
 return r.json()
};
function chart(id,lines,scale=false){
 const w=Math.max(270,el(id).clientWidth||320),h=w>540?248:180;
 const pts=lines.flatMap(x=>x[0].filter(a=>Number.isFinite(a[1])));
 if(new Set(pts.map(p=>p[0])).size<2){html(id,empty('可验证的历史观测不足两期'));return}
 const a=scale?0:Math.min(...pts.map(p=>p[1])),z=scale?1:Math.max(...pts.map(p=>p[1]));
 const all=Array.from(new Set(lines.flatMap(x=>x[0].map(p=>p[0])))).sort();
 const idx=new Map(all.map((d,i)=>[d,i])),x=d=>48+idx.get(d)*(w-60)/(all.length-1),y=v=>12+(z-v)*(h-45)/(z-a||1);
 let svg='<svg role="img" aria-label="'+lines.map(l=>l[2]).join('、')+'" viewBox="0 0 '+w+' '+h+'">';
 for(let k=0;k<5;k++){
  const v=a+(z-a)*k/4;
  svg+='<line x1="48" x2="'+(w-10)+'" y1="'+y(v)+'" y2="'+y(v)+'" stroke="#253548"/><text x="0" y="'+(y(v)+4)+'">'+(scale?num(v*100,0)+'%':num(v,2))+'</text>'
 }
 for(const [arr,col] of lines){
  let path='',move=true;
  for(const [d,v] of arr){
   if(!Number.isFinite(v)){move=true;continue}
   path+=(move?'M':'L')+x(d).toFixed(1)+' '+y(v).toFixed(1)+' ';move=false
  }
  svg+='<path d="'+path+'" fill="none" stroke="'+col+'" stroke-width="2"/>'
 }
 svg+='<text x="48" y="'+(h-6)+'">'+date(all[0])+'</text><text x="'+(w-10)+'" text-anchor="end" y="'+(h-6)+'">'+date(all.at(-1))+'</text></svg>';
 html(id,svg+'<p class="caption">'+lines.map(x=>'<span style="color:'+x[1]+'">━ '+x[2]+'</span>').join('')+'</p>')
}
function overview(){
 const all=data.sectors.slice(),rank=all.every(s=>s.models?.[model]?.grade)&&new Set(all.map(s=>s.models?.[model]?.coverage)).size===1;
 if(rank)all.sort((a,b)=>b.models[model].score-a.models[model].score);
 el('universe').textContent=rank?'综合评分排名':'板块监测 · 未排名';
 const n=all.filter(s=>s.price).length;
 el('notice').textContent=(Date.now()-Date.parse(date(data.asof)+'T15:00:00+08:00')>86400000*3?'请核对休市或数据延迟。':'')+'行情可用 '+n+'/9　'+(rank?'按同口径评分排序。':'部分板块缺少可比数据，按固定顺序展示。')+'风险分越高，价格风险越大。';
 html('boards',all.map(s=>{
  const v=s.models?.[model];
  return '<button aria-pressed="'+(sector===s)+'" data-code="'+s.code+'"><div class="row"><b>'+s.name+'</b><strong>'+(v?.grade?v.grade+' '+num(v.score):'—')+'</strong></div><p>'+(s.error||('择时 '+num(s.timing,0)+'　风险 '+num(s.risk,0)))+'</p><small>'+(v?'有效权重 '+v.coverage+'%':s.code)+'</small></button>'
 }).join(''));
 for(const btn of el('boards').children)btn.onclick=()=>{select(all.find(s=>s.code===btn.dataset.code));el('research').scrollIntoView({behavior:'smooth'})}
}
function draw(){
 if(!study)return;
 const t=el('test').value,tests=study.tests,selected=tests[t];
 if(selected){
  const lines=[[selected.curve,'#5ce0ca',names[t]+(selected.start?' · '+date(selected.start)+' 起':'')]];
  if(!selected.start&&t!=='hold')lines.push([tests.hold.curve,'#869cbd','买入持有']);
  if(!selected.start&&t!=='CSI300')lines.push([tests.CSI300.curve,'#e8ae64','沪深300']);
  chart('chart',lines)
 }else html('chart',empty('缺少完整时点历史，暂不回测'));
 html('stats',table(['策略','累计','年化','最大回撤','夏普','胜率','入场/平仓','超额','索提诺','卡玛','盈亏比','累计换手','期末仓位'],Object.entries(tests).map(([k,r])=>[names[k]+(r?.start?' · '+date(r.start)+' 起':''),...(r?[pct(r.total),pct(r.cagr),pct(r.drawdown),num(r.sharpe,2),pct(r.win),r.entries+'/'+r.closed,pct(r.excess),num(r.sortino,2),num(r.calmar,2),num(r.payoff,2),pct(r.turnover),pct(r.position)]:['历史不足',...Array(11).fill('—')])]),names[t]));
 chart('val',[[study.percentiles,'#5ce0ca','过去三年分位']],true);
 chart('scores',[[Object.keys(ledger).sort().map(d=>[d,ledger[d].rows[sector.code]?.models[model].score==null?null:ledger[d].rows[sector.code].models[model].score/100]),'#5ce0ca',model]],true)
}
async function select(s){
 sector=s;study=null;const id=++nonce;overview();
 el('selected').textContent=s.name;el('code').textContent=s.code+' · '+date(s.live)+' 发布';
 for(const k of ['stats','span','val','scores','events','fold','compare'])html(k,'');
 html('chart',empty(s.error||'加载研究结果…'));
 if(s.error){html('detail',empty(s.error));return}
 const p=s.price,b=s.breadth,e=s.earnings,r=s.models[model];
 html('detail',grid([['价值',num(s.value)],['择时',num(s.timing)],['风险',num(s.risk)],['模拟仓位',pct(r.position)],['90日盈利修正',pct(e.revision)],['预测权重覆盖',pct(e.coverage)],['20日回撤',pct(p.dd20)],['60日回撤',pct(p.dd60)],['250日回撤',pct(p.dd250)],['RSI 14',num(p.rsi)],['20日相对强度',pct(p.relative20)],['P0.1',p.signal?'触发':'未触发'],['MA20 上方',pct(b.ma20)],['MA60 上方',pct(b.ma60)],['MA250 上方',pct(b.ma250)],['60日新低',pct(b.low60)],['上涨占比',pct(b.up)],['宽度5日变化',pct(b.delta5)],['PE-TTM 3年',pct(p.pe3)],['PE-TTM 5年',pct(p.pe5)],['PB 3年',pct(p.pb3)],['PB 5年',pct(p.pb5)],['成交额占比',pct(b.amountShare)],['等权减指数',pct(b.gap)],['换手率',pct(s.extra?.turnover)],['静态PE 代理',num(s.extra?.peProxy)],['PE-TTM 代理',num(s.extra?.pe_ttmProxy)],['PB 代理',num(s.extra?.pbProxy)],['远期PE 代理',num(e.forwardPEProxy)],['融资5日变化',pct(s.extra?.credit5)]])+'<p class="amber">'+r.reasons.join(' · ')+'</p><p>成分快照 '+date(s.weightAsOf)+' · '+s.members+' 家 · 共 '+s.weightDates+' 期 · 同机构预测匹配 '+e.count+' 家 · 融资数据 '+date(s.extra?.creditDate)+' · 基准趋势 '+(p.regime||'—')+'</p>');
 html('compare',table(['模型',...labels,'仓位'],['V1','V2'].map(k=>[k,...data.weights[k].map(v=>v+'%'),pct(s.models[k].position)]).concat([['维度得分',...Object.values(s.dimensions).map(v=>num(v)),'—']])));
 if(s.unavailable){html('chart',empty(s.unavailable));html('events',empty('缺开盘价，未计算窗口收益'));return}
 try{
  const x=await read('study-'+s.code);if(id!==nonce)return;
  if(x.tests.hold.curve.at(-1)[0]!==data.asof)throw Error('stale');
  study=x;el('test').value='P0.1';
  el('span').textContent=date(s.start)+' 至 '+date(s.end)+' · '+s.sessions+' 个交易日 · '+(s.full?'五年窗口':'较短样本')+' · 净值按五个交易日抽样，统计使用日频';
  const ev=[...x.anchors,...x.events],hs=[5,20,60,120,240];
  html('events',table(['日期','P0.1',...hs.map(h=>h+'日收益 / 回撤')],ev.map(a=>[date(a.date),a.signal?'触发':'未触发',...hs.map(h=>a.windows[h]?pct(a.windows[h].net)+' / '+pct(a.windows[h].drawdown):'未成熟')]))+'<p>次日开盘至第 N 日收盘，未扣成本。前两行为指定事件，其他行为间隔至少 20 个交易日的价格信号。</p>'+table(['P0.1 信号','入场','退出','净收益'],x.tests['P0.1'].signals.map(v=>[date(v.signal),date(v.entry),v.exit?date(v.exit):'持仓中',pct(v.net)])));
  html('fold','<p>连续行情起点 '+date(s.fromDate)+'，原始缺口 '+s.gaps+' 日，昨收断点 '+s.breaks+' 处。延长窗口从 '+date(x.historyTest.start)+' 开始，P0.1 累计 '+pct(x.historyTest.net)+'。</p><details><summary>滚动复算与成本敏感性</summary>'+table(['测试开始','测试结束','入场','P0.1 累计'],x.folds.map(f=>[date(f.begin),date(f.end),f.entries,pct(f.net)]))+table(['单边成本','持有日','累计','最大回撤'],x.sensitivity.map(a=>[num(a[0]*100,2)+'%',a[1],pct(a[2]),pct(a[3])]))+'</details>');
  draw()
 }catch{if(id===nonce)html('chart',empty('研究批次不一致或下载失败，请稍后刷新。'))}
}
async function init(){
 [data,ledger,review]=await Promise.all([read('radar'),read('radar-days'),read('radar-review').catch(()=>null)]);
 if(data.schema!==1||!ledger[data.asof])throw Error('schema');
 el('content').hidden=false;el('asof').textContent=date(data.asof);el('version').textContent=data.version;
 html('test',Object.entries(names).map(([v,k])=>'<option value="'+v+'">'+k+'</option>').join(''));
 el('test').onchange=draw;el('model').onchange=()=>{model=el('model').value;select(sector)};
 html('exp',Object.entries(data.experiments).map(([k,v])=>{const t=review?.asof===data.asof?review?.experiments?.[k]:null;return '<p>'+k+' · '+v+(t?'　'+t.status+' · '+t.samples+' 例':'')+'</p>'}).join(''));
 html('footer','数据来自 Tushare 中转 · 计算时间 '+data.generated.replace('T',' ')+' · 宽度缓存 '+data.marketDays+' 日<br>仅作模型研究，信号不代表收益概率。算力、计算机、通信使用主题代理指数。 <a href="https://github.com/Byutt/a-share-breadth/blob/main/radar/README.md">研究口径</a> · <a href="data/radar.json">聚合数据</a>');
 await select(data.sectors[0]);window.addEventListener('resize',draw)
}
init().catch(()=>el('notice').textContent='暂时无法核对聚合数据，请稍后刷新。未使用任何演示数据。')
