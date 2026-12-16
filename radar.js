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
const profitCache=new Map();
let profitRequest=0;
function exitFeed(code){
 if(!profitCache.has(code))profitCache.set(code,read('study-exits-'+code).then(x=>{
  if(x.code!==code||x.asof!==data.asof)throw Error('stale');
  return x
 }).catch(e=>{profitCache.delete(code);throw e}));
 return profitCache.get(code)
}
function band(entry,title){
 const p=entry,first=p.first,best=p.best;
 const ranges=p.ranges.map(([l,r,a,b])=>[l===r?'第 '+l+' 天':l+' 至 '+r+' 天',date(a),date(b),r-l+1]);
 const tag=first?'第 '+first.day+' 天首次盈利':p.complete?'未出现盈利':'尚未盈利';
 const bars=p.ranges.map(([l,r])=>'<i style="left:'+((l-1)*100/240)+'%;width:'+((r-l+1)*100/240)+'%"></i>').join('');
 return '<details><summary><div class="row"><b>'+title+' · '+date(p.entry)+' 买入</b><strong>'+tag+'</strong></div><div class="track"><i class="obs" style="width:'+p.observed*100/240+'%"></i>'+bars+'</div><div class="row"><small>盈利 '+p.positive+' / 已观察 '+p.observed+' 天</small><small>'+(best?'观察期最高 '+pct(best.net)+' · 第 '+best.day+' 天':'等待下一开盘')+'</small></div></summary><p>信号 '+date(p.signal)+'　首次盈利 '+date(first?.date)+'　最后一次盈利 '+date(p.last?.date)+'　观察期最高 '+date(best?.date)+'</p>'+
 table(['持有期',...['5','20','60','120','240'].map(h=>h+' 日')],[['净收益',...[5,20,60,120,240].map(h=>pct(p.fixed[h]))]])+
 (ranges.length?table(['盈利区间','首日','末日','天数'],ranges):empty('已观察区间内无正净收益'))+'</details>'
}
async function drawProfits(){
 const seq=++profitRequest,k=el('profitSource').value,all=el('profitScope').value==='all';
 const summary=review?.asof===data.asof?review.profitWindows?.[k]:null;
 const note={anchors:'两个指定日期按各板块分别模拟，独立于模型触发。',signals:'价格条件满足后间隔至少 20 个交易日取样，可能仍在原持仓期。','P0.1':'只取 P0.1 按持仓限制实际模拟的入场，含未平仓。',PE:'低估值策略仅覆盖估值历史达标的区间。'}[k];
 html('profitStats',summary?'<p>跨板块 · '+note+' '+summary.n+' 笔来自 '+summary.signals+' 个信号日，满 240 日有 '+summary.complete+' 笔。</p>'+
 table(['持有期','期内曾盈利','到期仍盈利','到期收益中位数','240 日完整组到期盈利'],Object.entries(summary.fixed).map(([h,v])=>[h+' 日',ratio(summary.firstBy[h].wins,v.n),ratio(v.wins,v.n),pct(v.median),ratio(summary.balanced[h].wins,summary.balanced[h].n)]))+
 '<p>各行仅纳入满该期限的样本，最后一列始终用同一批满 240 日的样本。未成熟不按亏损处理。</p>':empty('暂无对应汇总'));
 html('profitMap',empty('核对入场日期…'));
 try{
  const selected=all?data.sectors.filter(s=>!s.error&&!s.unavailable):[sector];
  const groups=await Promise.all(selected.map(async s=>{
   if(s.error||s.unavailable)return [];
   const x=await exitFeed(s.code);
   if(!x.profit)throw Error('no profit feed');
   return (x.profit[k]||[]).map(p=>[p,s.name])
  }));
  if(seq!==profitRequest)return;
  const entries=groups.flat().sort((a,b)=>b[0].entry.localeCompare(a[0].entry));
  html('profitMap',entries.length?'<p class="legend"><span>盈利</span><span>未盈利</span><span>尚未观察</span></p><div class="scale"><span>买入</span><span>60</span><span>120</span><span>180</span><span>240 天</span></div><div class="profitList">'+entries.map(([p,n])=>band(p,n)).join('')+'</div>':empty(sector.unavailable&&!all?'仅有收盘价，无开盘模拟。':'所选范围没有可核验的入场。'))
 }catch{if(seq===profitRequest)html('profitMap',empty('数据批次不完整，暂不显示逐笔结果。'))}
}

let exits=null;
const exitNames={'E008':'E008 回撤预警','P0.1':'P0.1 到期','MA60':'MA60 离场','PE':'低估值离场'};
const edge=x=>Number.isFinite(x)?'<span class="'+(x>0?'edgePos':'edgeNeg')+'">'+(x>0?'+':'')+num(x*100,2)+'</span>':'—';
const ratio=(n,d)=>d?n+' / '+d:'—';
function sellOverview(){
 const r=review?.asof===data.asof?review:null;
 if(!r?.sellAudit){html('sellAll',empty('跨板块复核尚未同步'));return}
 const a=r.sellChecks, b=a?.overlays,f=r.sellForward?.horizons?.[60];
 const hindsight=a?'<details><summary>事后最高点与预警覆盖</summary>'+table(['高点定义','次日卖出占优 / 样本','P0.1 命中','MA60 命中','E008 命中'],[['区间最高',a.highest],['逐年最高',a.years],['逐年最高 · 完整五年',a.fullYears],['阶段高点',a.peaks]].map(([n,m])=>[n,ratio(m.wins,m.n),m.hits['P0.1'],m.hits.MA60,m.hits.E008]))+'<p>次日卖出占优是假设预先知道高点的结果。右侧三列独立核对规则是否及时发出信号。相同日期的多个板块各计一次。</p></details>':'';
 const spans='<details><summary>卖出后 5 至 240 日的有效率</summary>'+table(['观察期',...Object.keys(r.sellAudit).map(k=>exitNames[k])],[5,20,60,120,240].map(h=>[h+' 日',...Object.values(r.sellAudit).map(t=>{const v=t.horizons[h];return pct(v.rate)+' · '+ratio(v.wins,v.n)})]))+'</details>';

 const head=a?grid([['可执行板块',b.n+' / 9'],['E008 命中阶段高点',ratio(a.peaks.hits.E008,a.peaks.n)],['E008 命中年度高点',ratio(a.years.hits.E008,a.years.n)],['E008 减小回撤',ratio(b.smallerDrawdown,b.n)],['E008 跑赢持有',ratio(b.outperform,b.n)],['提前退出改善',ratio(a.paired.improved,a.paired.n)] ]):'';
 html('sellAll',head+table(['规则','有效 / 成熟','有效率','平均优势¹','中位优势¹','未成熟','命中高点','去重后有效','完整五年有效'],Object.entries(r.sellAudit).map(([k,t])=>[
  exitNames[k],ratio(t.wins,t.n),pct(t.rate),edge(t.meanEdge),edge(t.medianEdge),t.pending,ratio(t.hits,t.eligible),ratio(t.clusterWins,t.clusters),ratio(t.fullWindow.wins,t.fullWindow.n)
 ]))+(f?'<p class="amber">E008 前瞻留档自 '+date(r.sellForward.firstEligible)+' 起 · 已成熟 '+f.n+' 次 · 未成熟 '+f.pending+' 次 · 有效率 '+pct(f.rate)+'。上表只列历史回测。</p>':'')+'<p>¹ 优势单位为百分点。完整五年只统计该规则有完整窗口的板块。去重按同日均值取样，之后跳过 59 个交易日。提前退出仅比较 P0.1 相同入场且遇到预警的交易。</p>'+hindsight+spans)
}
function widthDraw(){
 if(!exits)return;
 chart('widthPlot',[['#5ce0ca','MA20'],['#e8ae64','MA60']].map(([color,label],i)=>[exits.width.map(v=>[v[0],v[i+1]]),color,label+' 上方占比']),true)
}
function exitDraw(){
 const x=exits,k=el('sellRule').value;
 if(!x)return;
 const r=x.rules[k],z=r?.summary;
 function hit(p){
  if(!r||p.mature===false||p.date<r.start)return '—';
  const m=p.hits[k];return m?date(m.date)+' ('+(m.lag>0?'+':'')+m.lag+'日)':'未命中'
 }
 let out=grid([['区间起点',date(x.start)],['最高收盘日',date(x.high)],['距最高收盘',pct(x.sinceHigh)],['阶段高点',x.peaks.length],['规则命中',r?ratio(r.hits,r.peaks):'—'],['60 日有效',r?ratio(z.wins,z.n):'—']]);
 if(x.highMature&&r&&x.highest&&x.high>=r.start){
  out+='<p>区间最高点附近 · '+hit(x.highest)+'　随后 60 日最低跌幅 '+pct(x.highest.drop)+'　若次日退出，净优势 '+edge(x.highest.hindsight?.edge)+' 个百分点</p>'
 }
 if(!r)out+=empty('缺少开盘价，只复盘收盘高点。');
 if(r){
  out+='<p>'+exitNames[k]+' · '+date(r.start)+' 起。'+(k==='E008'?'距 60 日高点回撤至少 8%，连续两日收于 MA20 下方。条件首次成立才触发，60 日内去重。':'按原策略已模拟平仓的日期观察。')+'</p>';
  out+=table(['卖出后','有效 / 成熟','有效率','平均优势¹','中位优势¹','未成熟'],Object.entries(r.byHorizon).map(([h,m])=>[h+' 日',ratio(m.wins,m.n),pct(m.rate),edge(m.meanEdge),edge(m.medianEdge),m.pending]),'60 日');
  if(k==='E008')out+='<h3>暂离 60 日的代价</h3>'+table(['策略','累计收益','年化','最大回撤','夏普'],[['退出后买回',x.overlay],['持续持有',x.hold]].map(([n,v])=>[n,pct(v.total),pct(v.cagr),pct(v.drawdown),num(v.sharpe,2)]))+'<p>相同起点。预警次日开盘卖出，第 60 日收盘买回。每次交易计费。任意交易日卖出后 60 日占优的样本比例为 '+pct(x.always.rate)+'。</p>';
  out+='<h3>模拟退出明细</h3>'+(r.events.length?table(['信号日','卖出日','60 日结果','优势¹','持有收益','期间最低²','期间最高²','原交易净收益'],[...r.events].reverse().map(e=>{
   const w=e.windows[60];return [date(e.signal),e.exit?date(e.exit):'待开盘',w?(w.good?'有效':'持有更优或持平'):'未成熟',edge(w?.edge),pct(w?.hold),pct(e.worst),pct(e.best),pct(e.trade)]
  }))+ '<p>² 卖出后 60 日内最低、最高收盘相对卖出开盘的变化。独立预警不计算原交易收益。</p>':empty('本期没有模拟退出。'));
 }
 out+='<h3>逐年最高收盘日 · 事后核对</h3>'+table(['最高日','样本天数','规则退出','60 日内低点跌幅','假设次日退出优势¹'],x.years.map(p=>[date(p.date),p.sessions,hit(p),pct(p.drop),p.mature?edge(p.hindsight?.edge):'未成熟']));
 out+='<h3>跌幅至少 15% 的阶段高点</h3>'+table(['高点','随后低点','跌幅','规则退出','退出距高点','假设次日退出优势¹'],x.peaks.map(p=>[date(p.date),date(p.low),pct(p.drop),hit(p),pct(p.hits[k]?.gap),edge(p.hindsight?.edge)]));
 out+='<p>阶段高点创近 60 日收盘新高，此后 20 日未再触及，随后 60 日内至少跌 15%，间隔至少 60 日。高点前 5 日至后 10 日退出且不晚于低点算命中。年度只取有行情的部分。高点均需事后确认，无法预知。未持仓也可能错过高点。</p>';
 if(x.paired?.length)out+='<details><summary>相同买入日 · 提前退出与持满 120 日</summary>'+table(['入场','原退出日','试验退出日','原净收益','试验净收益','变化¹'],x.paired.map(p=>[date(p.entry),date(p.scheduled),date(p.actual),pct(p.baseline),pct(p.alternative),edge(p.delta)]))+'</details>';
 if(r&&review?.asof===data.asof){
  const stress=review.sellAudit?.[k]?.costSensitivity;
  if(stress)out+='<details><summary>成本敏感性 · 跨板块汇总</summary>'+table(['单边成本','有效 / 成熟','平均优势¹'],stress.map(t=>[num(t.fee*100,2)+'%',ratio(t.wins,t.n),edge(t.meanEdge)]))+'</details>';
 }
 html('sellDetail',out)
}
async function loadExits(s,id){
 exits=null;el('sellSector').value=s.code;el('sellName').textContent=s.name;
 const rule=el('sellRule'),saved=rule.value;
 rule.disabled=true;
 for(const k of ['widthPlot','anchorWidth','context','sellDetail'])html(k,'');
 if(s.error){html('sellDetail',empty(s.error));return}
 html('sellDetail',empty('核对卖点批次…'));
 try{
  const x=await exitFeed(s.code);
  if(id!==nonce)return;
  if(x.asof!==data.asof||x.code!==s.code)throw Error('stale');
  exits=x;
  html('sellRule',Object.keys(exitNames).filter(k=>x.rules[k]).map(k=>'<option value="'+k+'">'+exitNames[k]+'</option>').join('')||'<option>仅收盘</option>');
  rule.disabled=!x.available;rule.value=x.rules[saved]?saved:x.available?'E008':'仅收盘';
  exitDraw();widthDraw();
  const a=review?.asof===x.asof?review.diagnostics[s.code]?.anchors:null;
  if(a)html('anchorWidth',table(['MA20 上方占比','前 5 日','当日','后 5 日'],Object.entries(a).map(([d,v])=>[date(d),...v.map(pct)])));
  const c=s.context||{};
  html('context','<h3>辅助观测 · 不计入正式评分</h3>'+grid([['SHIBOR 20 日变化',num(c.changeBP,2)+(c.changeBP==null?'':' bp')],['近 30 日回购预案权重',pct(c.planShare)],['此前 30 日',pct(c.previousShare)],['流动性代理',num(c.macro)],['回购代理',num(c.catalyst)],['六维试算 V2',num(c.shadowV2)]])+'<p>利率取前一交易日 1 周和 3 个月期限均值。回购按已有预案的成分权重去重统计。六维试算要求输入齐全，仅供敏感性研究。</p>')
 }catch{if(id===nonce){exits=null;html('sellDetail',empty('卖点批次缺失或不一致，请稍后刷新。'))}}
}

async function select(s){
 sector=s;study=null;const id=++nonce;overview();loadExits(s,id);drawProfits();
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
async function showEntryLab(){
 try{
  const x=await read('study-lab');
  if(x.asof!==data.asof||x.version!==review?.entryLab?.version||x.asof!==review.asof)throw Error('batch');
  const n=code=>data.sectors.find(s=>s.code===code)?.name||code;
  const fixed=x.E009[20],y=x.E010,f=x.forward;
  const precision=v=>Number.isFinite(v)?num(v*100,2)+'%':'—';
  const vals=v=>['original','market','relative','delay','selected'].map(k=>precision(v[k]));
  const period=el('trialDays');
  function figure(w){
   const bars=[['原策略',w.original],['一律等五日',w.delay],['确认后入场',w.selected]];
   if(bars.some(([,v])=>!Number.isFinite(v)))return '';
   const max=Math.max(...bars.map(([,v])=>Math.abs(v)),.0001);
   return '<div class="returnBars" aria-label="按波次等权的收益比较">'+bars.map(([name,v])=>{
    const width=49*Math.abs(v)/max;
    return '<div><span>'+name+'</span><div><i style="background:var('+(v>=0?'--mint':'--gold')+');width:'+width+'%;left:'+(v<0?50-width:50)+'%"></i></div><b>'+precision(v)+'</b></div>'
   }).join('')+'</div>'
  }
  function paint(){
   const h=period.value,r=x.E009[h],w=r.wave;
   html('trialGrid',grid([['已到期入场',r.n],['信号日期',r.dates],['合并波次',w.n],['通过确认',r.passed],['避开亏损',r.avoided],['错过盈利',r.missed]])+
    figure(w)+'<p>各方案同日结算。确认方案比原策略平均变化 '+edge(w.gain)+' 个百分点，比一律等五日变化 '+edge(w.filterGain)+' 个百分点。两项按波次等权。</p>'+
    table(['信号期','笔数','原策略','沪深300','板块减基准','一律等五日','确认后入场'],
      [...r.groups.map(g=>[(g.last===g.first?date(g.first):date(g.first)+' 至 '+date(g.last)),g.n,...vals(g)]),['全部逐笔',r.n,...vals(r)],['按波次等权',r.n,...vals(w)]],'按波次等权')+
    '<p>以首个信号为起点，'+h+' 个交易日内的信号算一波。同一波先按笔平均，再对波次平均。板块与基准的收益差不能证明涨跌原因。</p>');
   html('omitWaves',w.omitWave?.length?table(['排除的波次起点','确认减原策略¹','确认减等待¹'],w.omitWave.map(a=>[date(a.first),edge(a.gain),edge(a.filterGain)]))+'<p>¹ 单位为百分点。每次完整去掉一波，再复算剩余波次的平均差。正负号翻转表示结论受单一波次影响。</p>':empty('波次数不足。'));
   html('trialTrades',table(['信号日','板块','五日确认','原策略','沪深300','涨跌差','等五日','确认方案','MA20 宽度 前5日 / 当日 / 后5日'],[...x.entries].reverse().map(a=>[date(a.signal),n(a.code),a.passed==null?'等待':a.passed?'通过':'跳过',...vals(a.windows[h]||{}),a.width.map(pct).join(' / ')])));
  }
  period.onchange=paint;paint();
  html('trialCohort',table(['20 日复盘','盈利 / 笔数','平均收益','沪深300','超额','波次'],[['2026 年前',x.cohorts.before2026],['2026 年起',x.cohorts.since2026]].map(([label,a])=>[label,ratio(a.wins,a.n),precision(a.original),precision(a.market),precision(a.relative),a.wave.n])));
  html('syncStats',table(['60 日复盘','盈利 / 样本','平均收益','收益中位数','平均超额','跑赢基准'],[['全部信号',y.summary],['剔除两窗口',y.outside],['所有时点',y.background]].map(([label,a])=>[label,ratio(a.wins,a.n),precision(a.net),precision(a.median),precision(a.excess),ratio(a.beat,a.n)]))+
   '<p>剔除 2024-09-24 与 2025-04-07 前后各 60 个交易日的信号。所有时点的持有区间重叠，仅用于比较市场背景。</p>'+
   table(['指定日期','首次满足','冷却后信号','滞后交易日','拦截它的上次信号','两信号相距'],Object.entries(y.anchors).map(([d,a])=>[date(d),date(a.firstRaw),date(a.signal),a.lag??'—',date(a.blockedBy),a.gap==null?'—':a.gap+'日']))+
   '<p>只查指定日期起 10 个交易日内的反应。晚于当日触发不能算作当天识别。</p>');
  html('syncTrades',table(['信号日','指数数','五日低点','当日比例','退出日','组合收益','同期超额'],[...y.events].reverse().map(a=>[date(a.signal),a.codes.length,pct(a.low),pct(a.level),date(a.result?.exit),precision(a.result?.net),precision(a.result?.excess)])));
  html('trialLive',grid([['开始留档',date(f.since)],['待五日确认',f.waiting],['缺确认记录',f.missingConfirm],['前瞻 E009 波次',f.E009.wave.n],['前瞻 E010 成熟',f.E010.n],['规则晋级','暂缓']])+
    '<p>历史结果单独展示。三项单侧符号检验校正后 p 值为 E009 对原策略 '+num(fixed.wave.vsOriginal.adjusted,3)+'、对等待组 '+num(fixed.wave.vsDelay.adjusted,3)+'、E010 对沪深300 '+num(y.summary.test.adjusted,3)+'。样本可能相关，历史已查看，不能据此认定有效。</p>');
 }catch{html('trialBody',empty('入场实验与行情批次不一致，暂不展示结果。'))}
}

async function showFactors(){
 try{
  const f=await read('study-factors');
  if(f.asof!==data.asof||review?.asof!==data.asof||review?.factorLab?.version!==f.version)throw Error('stale');
  const label={tail:'最差四分之一均值',excess:'相对沪深300',drawdown:'平均最大回撤'};
  const note={E001:'90 日盈利预测下修至少 10% 时跳过。',E002:'MA20 上方成分占比在 5 日内回升至少 15 个百分点时保留。',E003:'当日成分股等权表现落后指数至少 1 个百分点时跳过。',E004:'90 日价格下跌且盈利预期上调时保留。',E005:'预期盈利下调 20% 后，远期 PE 仍不超过同一组股票的 PE-TTM 时保留。'};
  const fmt=v=>Number.isFinite(v)?num(v*100,2)+'%':'—';
  const company=code=>data.sectors.find(s=>s.code===code)?.name||code;
  const rule=el('factorRule'),sample=el('factorSample');
  html('factorRule',Object.entries(f.tests).map(([id,t])=>'<option value="'+id+'">'+id+' '+t.name+'</option>').join(''));
  const all=Object.values(f.tests);
  html('factorCoverage',table(['实验','观察期','可比 / 入场','缺数据','未成熟','触发 / 未触发','波次','前瞻可比'],all.map(t=>[t.key+' '+t.name,t.h+' 日',t.comparable+' / '+t.total,t.missing,t.pending,t.yes.n+' / '+t.no.n,t.waves,f.forward.tests[t.key].comparable])));
  function drawFactor(){
   const k=rule.value,t=f.tests[k],ff=f.forward.tests[k],h=t.h;
   const warn=!t.contrast?'缺少可比较的触发组或未触发组。':Math.min(t.yes.n,t.no.n)<4?'至少一组少于四笔，仅作个例观察。':'已查看的历史样本，仍需独立验证。';
   html('factorOutcome','<p>'+note[k]+'观察期 '+h+' 个交易日，缺数剔除，跳过的资金按现金零收益计。</p>'+
    '<div class="factorCompare">'+[['条件触发',t.yes],['未触发',t.no]].map(([title,r])=>
    '<div><small>'+title+' · '+r.n+' 笔</small><b>'+fmt(r[t.metric])+'</b><small>'+label[t.metric]+'</small></div>').join('')+'</div>'+
    grid([['原策略均值',fmt(t.original)],['筛选后均值',fmt(t.screened)],['分波变化 · 百分点',edge(t.waveGain)],['分波样本',t.waves],['校正 p 值',num(t.test.adjusted,3)],['前瞻可比',ff.comparable]])+
    '<p class="amber">'+warn+'</p>');
   const subset=sample.value,rows=subset==='today'?Object.values(f.current):subset==='forward'?f.forward.entries:subset==='entries'?f.entries:f.anchors.filter(r=>r.signal===subset);
   const state=r=>r.flags[k]==null?'数据不足':r.flags[k]?'触发':'未触发';
   const detail=[...rows].sort((a,b)=>b.signal.localeCompare(a.signal)).map(r=>{
    const v=r.outcomes?.[h];
    return [company(r.code),date(r.signal),state(r),fmt(r.revision),pct(r.matchedWeight),r.pairs,edge(r.delta),edge(r.spread),pct(r.price90),num(r.trailing),num(r.forward),num(r.stress),pct(r.peWeight),v?fmt(v.net):'—',v?fmt(v.excess):'—',v?fmt(v.drawdown):'—']
   });
   html('factorRows',detail.length?table(['板块','信号日',k,'盈利修正','配对权重','股票数','宽度变化¹','等权差¹','90 日涨跌','PE-TTM','远期 PE','压力 PE','估值权重',h+' 日净收益','超额','最大回撤'],detail):empty('本组尚无可核验记录。'));
   el('sampleNote').textContent=({today:'最新截面仅展示因子状态，不能据此认定已发出买点。',entries:'只列原 P0.1 模拟入场，含未成熟项。',forward:'只列首次实时归档的记录。'}[subset]||'指定日期用于独立对照，未计入上方实验结果。')+' ¹ 单位为百分点。上方统计始终使用历史 P0.1 入场样本。';
  }
  rule.onchange=sample.onchange=drawFactor;drawFactor();
  html('factorChecks',table(['观察日','目标财年','日期缺口','最长无记录','日期检验'],Object.entries(f.checks).sort(([a],[b])=>b.localeCompare(a)).map(([d,s])=>[date(d),s.fiscal,s.missingDays+' 日',s.longestGap+' 日',s.ready?'通过':'不可用']))+
   '<p>统计过去 210 个自然日的请求完整性。报告日、更新时间均须早于截点。匹配次年净利润时要求每股至少两家同机构配对，至少 10 股、权重达到 70%。估值只用正盈利且数据齐全的相同成分，权重达到 80%。历史修订仍可能影响复算。</p>');
 }catch{html('factorBody',empty('因子数据缺失或与行情日期不匹配。暂不显示旧批次结果。'))}
}

let paintRevision=()=>{};
async function showRevisions(){
 try{
  const r=await read('study-revisions');
  if(data.asof!==r.asof||review?.revisionScan?.version!==r.version||review.asof!==r.asof)throw Error('stale');
  const name=code=>data.sectors.find(s=>s.code===code)?.name||code;
  const n=el('revisionCode'),w=el('revisionSpan');
  html('revisionCode',Object.keys(r.series).map(k=>'<option value="'+k+'">'+name(k)+'</option>').join(''));
  html('revisionSpan',r.spans.map((s,j)=>[s,j]).reverse().map(([s,j])=>'<option value="'+j+'">'+date(s.start)+' 至 '+date(s.end)+'</option>').join(''));
  paintRevision=()=>{
   const s=r.spans[Number(w.value)];
   if(!s){html('revisionChart',empty('连续预测历史不足'));return}
   const series=new Map(r.series[n.value]);
   const known=r.days;
   const dates=known.filter(t=>t>=s.start&&t<=s.end);
   const values=dates.map(t=>[t,series.has(t)?100*series.get(t):null]);
   const count=values.filter(v=>v[1]!=null).length;
   el('revisionCaption').textContent=name(n.value)+' · 达标 '+count+' / '+s.n+' 个交易日 · 只展示匹配覆盖达标数据。跨年切换到下一预测财年。';
   if(count<2){html('revisionChart',empty('本区间有效预测不足两期'));return}
   const lines=[[dates.map(t=>[t,-10]),'#d59969','下修 10%'],[dates.map(t=>[t,0]),'#8394b0','不变']];
   for(const year of new Set(dates.map(t=>t.slice(0,4)))){
    const segment=values.filter(([t])=>t.startsWith(year));
    if(segment.some(([,v])=>v!==null))lines.push([segment,lines.length===2?'#5ce0ca':'#98bcff','预测 '+(Number(year)+1)+' 年 · 修正（%）'])
   }
   chart('revisionChart',lines);
  };
  n.onchange=w.onchange=paintRevision;paintRevision();
  const rows=Object.entries(r.tests);
  const includesAnchor=e=>e.result?['20240924','20250407'].filter(t=>e.signal<t&&t<e.result.exit):[];
  const mature=r.tests.E004.events.filter(e=>e.result);
  const overlap=mature.filter(e=>includesAnchor(e).length);
  const revise=x=>Number.isFinite(x)?num(100*x,4)+'%':'—';
  el('eventOverlap').textContent=mature.length?'E004 已成熟 '+mature.length+' 笔，持有期跨过两个指定日期之一的有 '+overlap.length+' 笔。剔除这些案例后剩 '+(mature.length-overlap.length)+' 笔。盈利上调只要求大于零，微小修正也会触发。':'E004 尚无成熟案例。';
  html('revisionTable',table(['假设','盈利 / 成熟','波次','待观察','平均收益','平均超额','最差四分之一均值','同期可对照','减同期对照¹'],rows.map(([k,s])=>[k,ratio(s.wins,s.n),s.waves,s.pending,pct(s.net),pct(s.excess),pct(s.tail),s.matched,edge(s.difference)])));
  html('revisionEvents',table(['日期','板块','假设','盈利修正','120 日净收益','沪深300超额','同日对照组','最大回撤','持有期内指定日期'],rows.flatMap(([k,s])=>s.events.map(e=>[date(e.signal),name(e.code),k,revise(e.revision),e.result?pct(e.result.net):'未成熟或缺行情',pct(e.result?.excess),pct(e.control),pct(e.result?.drawdown),e.result?(includesAnchor(e).map(date).join('、')||'无'):'—'])).sort((a,b)=>b[0].localeCompare(a[0]))));
  const live=r.forward.tests;
  html('revisionLive','<p class="amber">实时留档 '+r.forward.observed+' 日 · E001 已成熟 '+live.E001.n+' 笔，待观察 '+live.E001.pending+' 笔 · E004 已成熟 '+live.E004.n+' 笔，待观察 '+live.E004.pending+' 笔。与上方历史扫描分开计算。</p>');
  el('revisionSummary').textContent='共 '+r.sessions+' 个具备连续预测窗口的交易日。E001 检查盈利下修至少 10% 后的风险，E004 检查股价下跌但盈利上调后的表现。以下为触发后持有 120 日的历史结果，独立于 P0.1。';
 }catch{html('revisionBody',empty('连续预测历史尚未同步。'))}
}

async function init(){
 [data,ledger,review]=await Promise.all([read('radar'),read('radar-days'),read('radar-review').catch(()=>null)]);
 if(data.schema!==1||!ledger[data.asof])throw Error('schema');
 el('content').hidden=false;el('asof').textContent=date(data.asof);el('version').textContent=data.version;
 html('test',Object.entries(names).map(([v,k])=>'<option value="'+v+'">'+k+'</option>').join(''));
 el('test').onchange=draw;el('model').onchange=()=>{model=el('model').value;select(sector)};
 html('exp',Object.entries(data.experiments).map(([k,v])=>{const t=review?.asof===data.asof?review?.experiments?.[k]:null;return '<p>'+k+' · '+v+(t?'　'+t.status+' · '+t.samples+' 例':'')+'</p>'}).join(''));
 html('footer','数据来自 Tushare 中转 · 计算时间 '+data.generated.replace('T',' ')+' · 宽度缓存 '+data.marketDays+' 日<br>仅作模型研究，信号不代表收益概率。算力、计算机、通信使用主题代理指数。 <a href="https://github.com/Byutt/a-share-breadth/blob/main/radar/README.md">研究口径</a> · <a href="data/radar.json">聚合数据</a>');
 html('sellSector',data.sectors.map(s=>'<option value="'+s.code+'">'+s.name+'</option>').join(''));
 el('sellSector').onchange=async()=>{const s=data.sectors.find(s=>s.code===el('sellSector').value);await select(s);if(s===sector)el('sell').scrollIntoView()};
 el('profitSource').onchange=drawProfits;el('profitScope').onchange=drawProfits;
 el('sellRule').onchange=exitDraw;sellOverview();
 await Promise.all([select(data.sectors[0]),showEntryLab(),showFactors(),showRevisions()]);window.addEventListener('resize',()=>{draw();widthDraw();paintRevision()});
 if(['#sell','#profit','#lab','#factors','#revisions'].includes(location.hash))el(location.hash.slice(1)).scrollIntoView()
}
init().catch(()=>el('notice').textContent='暂时无法核对聚合数据，请稍后刷新。未使用任何演示数据。')
