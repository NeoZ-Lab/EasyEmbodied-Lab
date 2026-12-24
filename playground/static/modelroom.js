/* The same renderer powers the connected studio and the self-contained local file.
   Method selections come from the sensor-only Python logic. Playback never chooses a winner. */
const mlText=s=>String(s??"").replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
const mlAction={lift:"直接抬手",hold:"再夹紧 0.72 秒",align:"重新定位再夹",reuse:"沿用旧杯位",inspect:"复测杯位"};
const mlShort={lift:"抬手",hold:"等夹紧",align:"重抓",reuse:"沿用",inspect:"复测"};
const mlOption=(k,text,on=false)=>'<option value="'+mlText(k)+'"'+(on?" selected":"")+'>'+mlText(text)+'</option>';
const mlTime=(n,hz=25)=>(n/hz).toFixed(2)+" s";
const mlPercent=n=>(100*n).toFixed(1)+"%";
const mlPad=n=>String(n).padStart(2,"0");
const mlOrder=["正序","倒序"];
const mlNames={
  base:"不纠错",jepa:"仅用 JEPA",no_jepa:"关掉 JEPA",mask:"只屏蔽传给 RUA 的误差",mixed:"JEPA + Fast-RUA",
  geometry:"只看几何",raw:"只按 RUA 正序建议",reverse:"只按 RUA 倒序建议",blind:"无误差的 RUA 正序",always:"每次都复测"
};
const mlExplain={
  base:"照原计划做，这次不复查。",
  jepa:"不问 Fast-RUA。JEPA 超限时直接复测，否则继续。",
  no_jepa:"不给 Fast-RUA 预测误差，也不使用 JEPA 触发或回退。保留双序检查。",
  mask:"Fast-RUA 看不到预测误差。控制器仍用它判断是否报警，以及两次回答不同时怎么办。",
  mixed:"执行本次联动策略。两个窗口会选中同一路径。",
  geometry:"只看夹爪张开多宽、杯子在俯视图里的位置。",
  raw:"给模型看误差，直接执行原顺序里得分最高的动作，不再检查。",
  reverse:"给模型看误差，把选项倒过来，直接执行得分最高的动作，不再检查。",
  blind:"不给模型看误差，按原顺序选择得分最高的动作。",
  always:"每次都再测一次杯子的位置。"
};
const mlPaths=c=>c.hand?["lift","hold","align"]:["reuse","inspect"];
const mlMetric=c=>c.hand?c.evidence.ratio:c.evidence.peak;
function mlMethod(c,k){
  if(k==="always"&&c.hand)return "每次都重抓";
  if(k==="base")return c.hand?"直接抬手":"沿用旧杯位";
  return mlNames[k];
}
function mlWhy(c,k){
  const d=c.methods[k],e=c.evidence;
  if(!["mixed","mask","no_jepa"].includes(k))return mlExplain[k];
  if(d.reason==="fallback")return "换个顺序，模型的答案也变了。控制器一查，"+(e.peak>1?"JEPA 误差超过了阈值，于是重新测量。":"JEPA 误差没有超标，于是沿用旧位置。");
  if(d.reason==="veto")return (e.offset==null?"看不清杯子。":Math.abs(e.offset)>42?"杯子偏离夹指 "+Math.abs(e.offset).toFixed(1)+" mm，超过 42 mm。":"夹爪现在张开的宽度不适合这个动作。")+"控制器改选"+mlAction[d.action]+"。";
  if(d.reason==="disagree")return "两次答案不同。根据夹爪间距和杯子的位置，控制器选择"+mlAction[d.action]+"。";
  if(d.reason==="quiet")return "最后一帧的误差没有超过阈值，机器人照原计划做。下方的 RUA 分数没有参与这次决定。";
  if(d.reason==="abstain")return "换个顺序问，答案就变了。机器人按原计划做。";
  if(d.reason==="agreed")return c.hand?"两次建议相同，夹爪间距和杯子的位置也允许这样做。":"Fast-RUA 两次都选了这个动作，控制器接受了建议。";
  return "";
}
function mlRoute(c,k){
  const d=c.methods[k];
  if(k==="jepa")return "JEPA 阈值";
  if(k==="base")return "原动作";
  if(k==="geometry")return "本地测距";
  if(k==="always")return "固定规则";
  if(k==="raw"||k==="blind"||k==="reverse")return k==="reverse"?"RUA 倒序":"RUA 正序";
  return {fallback:"JEPA 回退",veto:"几何否决",disagree:"几何回退",quiet:"未触发接管",abstain:"保留原动作",agreed:"采纳 RUA"}[d.reason]||"控制器";
}
function mlInput(c){
  const n=mlMetric(c).toFixed(3);
  return c.hand?"闭爪末偏差 "+n+"×":"19 帧峰值 "+n+"×";
}
function mlGuide(c,k){
  const a=c.methods[k],b=c.methods.mixed;
  const hand=c.hand,hot=mlMetric(c)>1;
  if(k==="mixed")return "两边现在用的是同一套策略。关掉 A 的一个模型，看看它会不会改选。";
  if(k==="no_jepa"&&!hand&&b.reason==="fallback"&&a.reason==="agreed")return "A 问了两遍，答案相同。B 多给了一个 JEPA 误差峰值。这时调换选项顺序，模型就改了答案，最后由阈值规则决定。";
  if(k==="jepa")return hand?"JEPA 一报警，A 就重新抓。B 还会问 Fast-RUA 能不能先不松手。":"A 只看预测误差有没有超过阈值。B 还会问 Fast-RUA，如果两次答案相同，就按它的建议做。";
  if(k==="no_jepa"||k==="mask")return k==="mask"?mlExplain.mask:
    (hand?"A 每次都问模型，但不告诉它预测误差，之后还会检查夹爪和杯子的位置。B 只在最后一帧误差超标时才考虑模型建议。":"A 只给模型看两张旧照片和上次测到的位置。B 还会告诉它 JEPA 的最大误差。要是调换选项后答案变了，B 就按阈值做决定。");
  if(k==="raw"&&b.reason==="veto")return "两边都拿到了相同的建议。B 还会检查杯子是不是夹在两指之间，再决定要不要继续夹。";
  if(k==="base")return "A 跳过纠错。B "+(hand&&!hot?"本次也不接管。":"在同一帧读取证据，再决定要不要干预。");
  return mlExplain[k];
}
function mlSummary(c,k,identicalMotion=false){
  const a=c.methods[k],b=c.methods.mixed;
  const l=c.paths[a.action],r=c.paths[b.action];
  if(identicalMotion&&a.action!==b.action)return "复测没有修正瞄准点。两路的机器人姿态和结局相同，复测一侧多读了一次传感器。";
  if(a.action===b.action)return "两路都执行「"+mlAction[b.action]+"」，动作和结果相同。";
  if(l.ok&&r.ok){
    const dt=(l.end-r.end)/c.hz;
    return "两路都完成。"+(dt===0?"仿真用时相同。":(dt>0?"B":"A")+" 少用 "+Math.abs(dt).toFixed(2)+" 秒仿真时间。");
  }
  return (r.ok?"B 完成，A 未完成。":l.ok?"A 完成，B 未完成。这是联动失误。":"本局两路都未完成。")+"A "+l.headline+"，B "+r.headline+"。";
}
function mlTrend(c){
  const latent=c.check?.computed||c.latent;
  const series=(c.hand?latent:latent.slice(-19)).filter(r=>r.ratio!=null);
  const ceiling=Math.max(1.4,Math.max(...series.map(d=>d.ratio))*1.09);
  const x=i=>4+Number(i)*281/(series.length-1);
  const y=v=>50-44*v/ceiling;
  const pts=series.map((d,i)=>x(i)+","+y(d.ratio)).join(" ");
  return '<svg class="mlPlot" viewBox="0 0 324 54" role="img" aria-label="JEPA 偏差曲线，虚线为校准阈值 1 倍">'+
    '<polygon points="4,50 '+pts+' 285,50" fill="#e7f4ef"/><path d="M3 '+y(1)+'H291" stroke="#bd7748" stroke-dasharray="4 3"/>'+
    '<text fill="#a56234" x="298" y="'+Math.max(12,y(1)+4)+'" font-size="11">1×</text>'+
    '<polyline fill="none" stroke="#19856a" stroke-width="1.8" stroke-linejoin="round" points="'+pts+'"/>'+
    series.map((d,i)=>d.ratio>1?'<circle r="2" cx="'+x(i)+'" cy="'+y(d.ratio)+'" fill="#d46a31"/>':"").join("")+
    '<circle cx="285" cy="'+y(series.at(-1).ratio)+'" r="3.6" stroke="#fff" stroke-width="1.2" fill="'+(mlMetric(c)>1?"#d46a31":"#19856a")+'"/></svg>';
}
function mlPicture(e,hand,i){
  if(hand)return "data:image/png;base64,"+e.views[i];
  const n=e.wrist_size,cv=document.createElement("canvas"),ctx=cv.getContext("2d");
  cv.width=cv.height=n;
  const im=ctx.createImageData(n,n);
  const stored=atob(e.views[i]);
  for(let j=0;j<stored.length;j++){
    const v=stored.charCodeAt(j);
    im.data.set([Math.floor((v>>5)*255/7),Math.floor(((v>>2)&7)*255/7),(v&3)*85,255],4*j);
  }
  ctx.putImageData(im,0,0);
  return cv.toDataURL("image/png");
}
function mlImages(c){
  return c.evidence.views.map((_,i)=>'<figure><img alt="'+(c.hand?"俯视分割":"腕部搜索图")+(i+1)+'" src="'+mlPicture(c.evidence,c.hand,i)+'"><figcaption>'+
    (c.hand?(i?"闭爪后":"闭爪前"):c.evidence.image_ages[i]*40+" ms 前")+'</figcaption></figure>').join("");
}
function mlTie(r){return r.ties.length>1?'<small class="mlTie" title="最高分相同，按列表顺序选第一个">同分</small>':""}
function mlVoteRows(c){
  const table=c.ballots;
  return '<div class="mlVotes"><div><small>动作顺序</small><small>隐藏误差</small><small>提供误差</small></div>'+
    mlOrder.map((name,i)=>{
      const a=table.without[i],b=table.with[i];
      return '<div><span>'+name+'</span><span>'+mlShort[a.choice]+mlTie(a)+'</span><b class="'+(a.choice!==b.choice?"mlChanged":"")+'">'+mlShort[b.choice]+mlTie(b)+'</b></div>';
    }).join("")+'</div>';
}
function mlVotesDetail(c){
  const acts=mlPaths(c);
  const tie=[...c.ballots.without,...c.ballots.with].some(v=>v.ties.length>1);
  return '<div class="mlScoreWrap"><table class="mlTable"><thead><tr><th>误差</th><th>菜单</th>'+acts.map(x=>'<th>'+mlShort[x]+'</th>').join("")+'<th>选择</th></tr></thead><tbody>'+
    ["without","with"].map(which=>c.ballots[which].map((r,i)=>'<tr><td>'+(which==="with"?"提供":"隐藏")+'</td><td>'+mlOrder[i]+'</td>'+
      acts.map(k=>'<td class="'+(k===r.choice?"mlTop":"")+'"><div class="mlBar"><i style="width:'+r.scores[k]*100+'%"></i><b>'+String.fromCharCode(65+r.order.indexOf(k))+' · '+mlPercent(r.scores[k])+'</b></div></td>').join("")+
      '<td>'+mlShort[r.choice]+mlTie(r)+'</td></tr>').join("")).join("")+
    '</tbody></table></div><p class="mlFine">字母表示动作在列表里排第几。分数经过归一化，只反映模型偏向哪个选项，不能拿来估计成功率。'+(tie?'最高分并列时，选排在前面的那个。':'')+'调换顺序后再问，是想看看模型会不会偏爱排在某个位置的动作。</p>';
}
function mlEvidence(c){
  const e=c.evidence;
  const hand=c.hand,hot=mlMetric(c)>1;
  const quiet=hand&&!hot;
  const current=c.methods.mixed;
  const limit=hand?"4 帧平均":"19 帧峰值";
  return '<div class="mlFlowTop"><strong>B 的决策过程</strong><span>第 '+c.frame+' 帧</span></div>'+
    '<div class="mlStep"><div class="mlLabel"><b>V4.1 Flash</b><span>离线选预案</span></div>'+
    '<p>'+(hand?"复用取杯预案，夹爪动作由本地技能执行。":"取杯、放好、关门，出现问题时优先保住已完成的步骤。")+'</p></div>'+
    '<div class="mlStep"><div class="mlLabel"><b>'+(hand?"手指":"状态")+' JEPA</b><strong class="'+(hot?"mlWarm":"")+'">'+mlMetric(c).toFixed(3)+'× '+(hot?"超限":"正常")+'</strong></div>'+
    mlTrend(c)+'<p>预测 120 ms 后的状态表示。'+limit+'，以 1× 为界。'+(hand?"只用闭爪末帧判断。":"原始峰值 "+Math.max(...c.latent.slice(-19).map(x=>x.ratio)).toFixed(2)+"×，传入上限 6×。")+'</p></div>'+
    '<div class="mlStep"><div class="mlLabel"><b>Fast-RUA</b><span>'+(quiet?"本局跳过 · 仅对照":"4B · 已存推理")+'</span></div>'+
    '<div class="mlInput"><div class="mlPhotos">'+mlImages(c)+'</div>'+mlVoteRows(c)+'</div>'+
    '<p>'+(hand?"两张俯视图和指间距 "+e.gap.toFixed(1)+" mm。橙色是杯子，蓝色是两指。":"两次拍到的腕部相机画面和上次测到的杯子位置。显示误差时，模型还会看到最大误差和阈值的含义。")+'</p></div>'+
    '<div class="mlStep mlFinal"><div class="mlLabel"><b>'+mlRoute(c,"mixed")+'</b><strong>'+mlAction[current.action]+'</strong></div><p>'+mlWhy(c,"mixed")+'</p></div>';
}
function mlVector(row){
  const width=620,height=106;
  const limit=Math.max(...row.observed.map(Math.abs),...row.predicted.map(Math.abs),.001);
  const line=(a,color)=>'<polyline fill="none" stroke="'+color+'" stroke-width="1.7" points="'+a.map((v,i)=>(5+(width-10)*i/(a.length-1)).toFixed(2)+","+(height/2-v/limit*47).toFixed(2)).join(" ")+'"/>';
  return '<svg class="mlVector" viewBox="0 0 620 106" aria-label="预测与实际编码的逐维对照"><path d="M5 53H615" stroke="#d4dedb"/>'+line(row.predicted,"#4373bc")+line(row.observed,"#e47939")+'</svg>';
}
function mlCharts(c,index){
  const row=(c.check?.computed||c.latent)[index];
  return '<div class="mlCompareLatent"><small>第 '+row.issued+' 帧预测</small><small>第 '+row.f+' 帧实测编码</small><span>'+row.observed.length+' 维</span></div>'+mlVector(row)+
    '<div class="mlFour">'+[["单帧 RMSE",row.rmse],[(c.hand?"四帧平均":"单帧误差"),row.score],["标定阈值",row.threshold],["本帧比值",row.ratio]].map(([s,v])=>'<div><span>'+s+'</span><b>'+(v==null?"—":Number(v).toFixed(5))+'</b></div>').join("")+'</div>';
}

function mlSensorRows(c,i){
  const t=c.latent[i].issued;
  const row=f=>c.samples.find(s=>s.f===f);
  const format=xs=>xs.map(v=>Number(v.toFixed(5))).join(", ");
  const seq=[t-2,t-1,t].map(f=>'<div><b>x['+f+']</b><code>'+format(row(f).x)+'</code></div>').join("");
  return '<div class="mlX">'+seq+'<div><b>u['+t+']</b><code>'+format(row(t+1).u)+'</code></div><div><b>x['+(t+3)+']</b><code>'+format(row(t+3).x)+'</code></div></div>';
}
function mlProof(c){
  if(!c.check)return "";
  return '<div class="mlVerified"><b>已在本机复算</b><span>'+c.latent.length+' 帧 · 与服务端最大差值 '+c.check.delta.toExponential(2)+'</span></div>'+
    '<details class="mlInner"><summary>检查这次预测的传感器输入</summary><p>'+
    (c.hand?"每行 x 依次为双指位置和速度，u 是双指闭合目标。":
    "每行 x 依次为末端位置、夹爪开度、双指速度，以及门把手、杯子和托盘的可见点均值与数量。u 是末端目标和开度命令。")+
    '前三行输入历史观测，第四行给出下一步命令。最后一行只用来核对预测。数值显示至多五位小数。</p>'+
    '<div id="mlSensors">'+mlSensorRows(c,c.latent.length-1)+'</div></details>';
}
function mlPromptPane(c){
  if(!c.ballots.with[0].text)return "";
  return '<details class="mlInner mlPrompts"><summary>展开 Fast-RUA 实际输入</summary>'+
    '<p>选择一行，核对模型收到的英文原文和菜单。图片标记对应上方两张图。提示内容按原样保留。</p>'+
    '<label>输入版本<select id="mlPromptPick">'+["with","without"].map(v=>mlOrder.map((tag,i)=>mlOption(v+"-"+i,(v==="with"?"提供误差":"隐藏误差")+" · "+tag)).join("")).join("")+
    '</select></label><div id="mlPromptInfo"></div><pre id="mlPrompt" lang="en" translate="no" tabindex="0"></pre></details>';
}
function mlShowPrompt(c,q){
  const [v,i]=q("#mlPromptPick").value.split("-");
  const r=c.ballots[v][i];
  q("#mlPrompt").textContent=r.text;
  q("#mlPromptInfo").innerHTML='<p>输入 '+r.tokens+' tokens · 候选字母总概率 '+mlPercent(r.mass)+'</p>'+
    '<p>'+(c.hand?'文本与图像摘要':'文本摘要')+' <code>'+mlText(r.prompt.slice(0,24))+'…</code></p>';
}

function mlDetail(c,config){
  const e=c.evidence;
  const hand=c.hand,plan=config.flash;
  const fld=hand?"夹指位置、速度和闭爪目标":"末端状态、夹爪、分割深度地标和控制目标";
  const idx=c.latent.length-1;
  const family=c.id.split("-")[0];
  const group=config.stats[family];
  const lines=[["base","原动作"],["jepa","仅用 JEPA"],["no_jepa","关掉 JEPA"],["mask","仅移除提示中的误差"],["raw","RUA 正序"],...(hand?[["geometry","仅用几何检查"]]:[]),["mixed","联动策略"]];
  return '<div class="mlMoreHead"><h2>模型依据什么做决定？</h2><button id="mlExport" class="btn sm">导出这局记录</button></div>'+
    '<div class="mlMoreGrid"><section class="panel mlDetailPanel"><h3>JEPA 的预测与实测</h3><p>输入为最近三帧的'+fld+'。横轴是编码维度，两条线的距离决定这一帧的误差。</p>'+
    '<div id="mlChart">'+mlCharts(c,idx)+'</div><label class="mlSlider">回看最后 '+c.latent.length+' 帧<input id="mlEarlier" aria-label="查看决策前不同帧的预测误差" type="range" min="0" max="'+idx+'" value="'+idx+'"></label>'+
    mlProof(c)+'<p class="mlFine">'+(hand?'夹爪合拢时，先把最后 4 帧的均方根误差（RMSE）取平均，再除以用正常抓取记录校准的阈值。模型看到的比值保留三位小数。':'每帧误差除以当时的阈值，超过 6 倍就记成 6。控制器看最近 19 帧中最大的比值。JEPA 的输入包含俯视传感器的测量值。主画面和两张腕部照片都没有直接传给它。')+'</p></section>'+
    '<section class="panel mlDetailPanel"><h3>Fast-RUA 的四次选择</h3><p>四次都用同样的图和测量值。先把 JEPA 误差藏起来，按原顺序和倒序各问一次。再给模型看误差，重复这两次提问。</p>'+
    mlVotesDetail(c)+'<div class="mlRawEvidence"><div class="mlPhotos">'+mlImages(c)+'</div><p>'+
    (hand?'间距 '+e.gap.toFixed(2)+' mm，杯宽约 68 mm。单独的几何检查还会读纵向偏差 '+(e.offset==null?'不可见':e.offset.toFixed(2)+' mm')+'。这个偏差没有直接写进提示。':
     '历史杯位 ['+mlText(e.estimated_xyz_mm.join(", "))+'] mm。相机上一次读取在 '+e.image_ages[1]*40+' ms 前，复测时才会拿到新图。')+
     '</p></div>'+mlPromptPane(c)+'</section></div>'+
    '<details class="panel mlMeta"><summary>V4.1 Flash 如何指定任务，以及哪些事由程序决定</summary><div>'+
    '<p>同一项家务，候选为「只做一次」与「保护进度」。V4.1 Flash 在准备阶段交换顺序各选一次，两次均为 <code>'+mlText(plan.plan.id)+'</code>。'+
    (hand?'本局 G1 沿用 Panda 家务的目标，未为人形单独询问 Flash。':'本次复查位于取杯预案的下爪前。')+'Flash 和本地默认方案选得一样。程序负责检查夹爪和杯子的位置，设定阈值和可选动作，最后控制关节。</p>'+
    '<div class="mlPlan"><p><b>模型标识</b> '+mlText(plan.model)+'</p><p><b>预案内容</b> '+mlText(plan.plan.probe)+'，'+mlText(plan.plan.recover)+'</p>'+
    plan.runs.map(r=>'<p><b>'+(r.order==="normal"?"正序":"倒序")+'</b> '+mlText(r.choice)+' · '+(r.elapsed_ms/1000).toFixed(2)+' s · 请求摘要 <code>'+r.prompt_sha.slice(0,16)+'</code></p>').join("")+'</div></div></details>'+
    '<details class="panel mlMeta" id="mlStats"><summary>换一批初态，还能提高成功率吗？查看'+(hand?' 60 次 G1 夹持':family==="shift"?' 24 次杯位滑动':' 24 次杯位稳定')+'的原始对照</summary><div>'+
    '<p>'+(hand?'联动与几何规则在这批数据中选择相同。单用 JEPA 也全部成功，但更常重新定位。':'杯位滑动时，联动完成 23/24，单用 JEPA 完成 24/24。稳定组均完成 24/24。')+'上面选了几个方便观察的例子。下表列出这组的全部结果。平均用时只算成功的回合，计入仿真时间，不计模型加载和推理时间。</p>'+
    '<table class="mlTable"><thead><tr><th>决策方式</th><th>成功 / 总数</th><th>完成用时</th></tr></thead><tbody>'+
    lines.map(([k,t])=>'<tr><td>'+t+'</td><td>'+group[k].ok+' / '+group[k].n+'</td><td>'+group[k].mean.toFixed(2)+' s</td></tr>').join("")+'</tbody></table></div></details>'+
    '<div class="mlCredit"><span>同一快照 <code>'+c.start.slice(0,12)+'</code> · 观测 <code>'+c.digest.slice(0,12)+'</code></span><span>MuJoCo · 25 帧 / 秒 · 仅仿真</span></div>';
}

const mlLane=key=>'<section class="panel mlLane" id="mlLane'+key+'">'+
  '<div class="mlLaneHead"><b>'+key+'</b><strong></strong><span></span></div>'+
  '<div class="mlPort"><div class="mlHost"></div><span class="mlBanner"></span><span class="mlClock"></span></div>'+
  '<div class="mlLaneFoot"><b></b><span></span></div></section>';

function mlFrame(cfg,online,compact){
  const chapters=cfg.featured.slice(0,4);
  return '<div class="mlTopTitle"><div><h1>JEPA <i>×</i> Fast-RUA</h1><span class="mlOrigin"></span></div>'+
    '<div class="mlLinks">'+(online?'<a class="btn sm mlVideoLink" href="#/films?show=models"><span aria-hidden="true">▶</span> 看演示 · 82 秒</a>':'')+(compact?'<a class="btn green" id="mlFull" href="#/models">看模型输入与分数 ↗</a>':online?'<a id="mlPractice" class="btn sm">我来选动作 ↗</a><a download class="btn sm" href="/showcase/models/EasyEmbodied-Lab.html">下载离线版</a>':'<button id="mlHelp" class="btn sm">关于离线版</button>')+
    '</div></div>'+
    '<div class="mlChoose"><div class="mlChapters">'+chapters.map((k,i)=>'<button data-ml-chapter="'+k+'"><b>'+mlPad(i+1)+'</b>'+mlText(cfg.cases[k].topic)+'</button>').join("")+'</div>'+
    '<label>切换回合<select id="mlCases" aria-label="切换回合">'+[["shift","Panda · 杯位滑动"],["normal","Panda · 杯位稳定"],["g1","G1 · 抬手前"]].map(([id,label])=>{
      const cases=Object.keys(cfg.cases).filter(k=>k.startsWith(id+"-"));
      return cases.length?'<optgroup label="'+label+'">'+cases.map(k=>mlOption(k,label+" · "+k.split("-")[1])).join("")+'</optgroup>':"";
    }).join("")+'</select></label></div>'+
    '<div class="mlNotice" id="mlNotice" role="status" hidden></div>'+
    '<div id="mlBusy"><i class="spinner"></i><span>正在读取模型当时看到的画面和机器人走过的轨迹</span></div>'+
    '<div id="mlDeck" hidden><div class="mlMain"><div class="mlViewer">'+
    '<div class="mlQuestion"><div><h2></h2><span></span></div><div id="mlCamera" class="segment">'+
    [["close","近景"],["wide","全景"],["top","俯视"],["lite","二维"]].map(([k,s])=>'<button data-ml-camera="'+k+'">'+s+'</button>').join("")+
    '</div></div><div class="mlLanes">'+mlLane("A")+mlLane("B")+'</div>'+
    '<section class="panel mlControl">'+
    '<div class="mlSeek"><time id="mlTime"></time><div><input id="mlSeek" type="range" aria-label="两路仿真时间线" min="0" max="1" step="1"><i></i></div><time id="mlEnd"></time></div>'+
    '<div class="mlButtons"><button class="btn green" id="mlPlay">播放对照</button><button class="btn sm" id="mlBefore">看触发前</button><button class="btn sm" id="mlReset">回到决定</button><button class="btn sm" id="mlDiff">看分歧</button><button class="btn sm tinted" id="mlFinish">跳到结局</button>'+
    '<select id="mlRate" aria-label="速度"><option value=".5">0.5×</option><option value="1">1×</option><option value="2" selected>2×</option><option value="4">4×</option></select></div></section>'+
    '<section class="panel mlToggle"><div class="mlToggleRow"><strong>改变 A 路</strong><button id="mlJepa" role="switch" aria-checked="true">JEPA <i></i></button><button id="mlRua" role="switch" aria-checked="true">Fast-RUA <i></i></button>'+
    '<select id="mlCompare" aria-label="A 路对照策略"></select></div><p id="mlHint"></p></section>'+
    '<section id="mlVerdict" class="mlVerdict" aria-live="polite"></section></div>'+
    '<div class="mlSide"><aside class="panel mlFlow" id="mlFlow"></aside><aside id="mlCohort" class="panel mlCohort" hidden></aside></div></div>'+
    '<div class="mlDetails" id="mlDetails"></div></div>';
}

const mlClamp=v=>Math.max(0,Math.min(1,v));
const mlEase=v=>mlClamp(v)**2*(3-2*mlClamp(v));
const mlMix=(a,b,t)=>a.map((n,i)=>n+(b[i]-n)*t);
function mlPose(hand,f){
  if(hand){
    const wide=mlEase((f-657)/124);
    const start=[1.98,-.16,.92],goal=[1.77,-.115,.92];
    const aim=mlMix(start,goal,wide);
    const offset=mlMix([-.4,-.385,.18],[-1.10,-1.44,.49],wide);
    const exit=mlEase((f-948)/158);
    return [mlMix(aim.map((a,i)=>a+offset[i]),[-.31,-2.32,1.39],exit),mlMix(aim,[1.46,-.10,.86],exit)];
  }
  const open=mlEase((f-127)/78);
  const aim=mlMix([.56,.21,.132],[.427,.08,.141],open);
  const offset=mlMix([-.46,-.37,.434],[-.872,-.742,.76],open);
  return [aim.map((a,i)=>a+offset[i]),aim];
}

// The camera follows the chapter clock rather than each arm, so a change in
// action does not cause a different framing. A manual orbit always has priority.
function mlClose(v,hand,f){
  if(!v?.custom||v.user)return;
  const [eye,look]=mlPose(hand,f);
  const padding=Math.max(1,Math.min(1.45,1.33/v.camera.aspect));
  v.custom(mlMix(look,eye,padding),look);
}

class ModelRoom {
  constructor(opts){
    this.opts=opts;
    this.node=opts.root;
    this.conf=opts.config;
    this.q=id=>this.node.querySelector(id);
    this.qa=id=>Array.from(this.node.querySelectorAll(id));
    this.node.innerHTML=mlFrame(this.conf,opts.online,!!opts.compact);
    this.node.className=opts.compact?"modelsRoom mlHome":"frame modelsRoom";
    this.players=[];
    this.revision=0;
    this.lite=!!opts.lite;
    this.epoch=0;
    this.events=new AbortController();
    this.sizer=new ResizeObserver(()=>{
      if(this.ready&&this.angle==="close")this.players.forEach((v,i)=>mlClose(v,this.data.hand,Math.min(this.at,this.paths[i].end)));
    });
    this.lanes=["A","B"].map(k=>{
      const o=this.q("#mlLane"+k);
      return {host:o.querySelector(".mlHost"),title:o.querySelector("strong"),action:o.querySelector(".mlLaneFoot b"),
        side:o.querySelector(".mlLaneHead span"),clock:o.querySelector(".mlClock"),tag:o.querySelector(".mlBanner"),note:o.querySelector(".mlLaneFoot span")};
    });
    this.sizer.observe(this.lanes[0].host);
    this.bind();
    this.loaded=this.go(Object.hasOwn(this.conf.cases,opts.chapter)?opts.chapter:this.conf.featured[0],opts.compare);
  }
  bind(){
    const q=this.q;
    for(const b of this.qa("[data-ml-chapter]"))b.onclick=()=>this.go(b.dataset.mlChapter);
    q("#mlCases").onchange=e=>{this.go(e.target.value);e.target.blur()};
    q("#mlPlay").onclick=()=>this.toggle();
    q("#mlReset").onclick=()=>this.seek(this.data.frame);
    q("#mlFinish").onclick=()=>this.seek(this.last);
    q("#mlBefore").onclick=()=>{this.seek(this.first);this.play(this.data.frame)};
    q("#mlDiff").onclick=()=>this.jump();
    q("#mlCompare").onchange=e=>{this.setMethod(e.target.value);e.target.blur()};
    q("#mlJepa").onclick=()=>this.flip("jepa");
    q("#mlRua").onclick=()=>this.flip("rua");
    q("#mlSeek").oninput=e=>this.seek(Number(e.target.value));
    q("#mlSeek").onchange=e=>e.target.blur();
    q("#mlRate").onchange=e=>e.target.blur();
    for(const b of this.qa("[data-ml-camera]"))b.onclick=()=>this.view(b.dataset.mlCamera);
    if(q("#mlHelp"))q("#mlHelp").onclick=()=>{this.pause();this.opts.help()};
    document.addEventListener("visibilitychange",()=>{if(document.hidden)this.pause()},{signal:this.events.signal});
  }
  key(e,down){
    if(!this.ready||!down)return false;
    if(e.key===" "&&!e.repeat)this.toggle();
    else if(e.key==="ArrowLeft")this.seek(this.at-1);
    else if(e.key==="ArrowRight")this.seek(this.at+1);
    else if(e.key.toLowerCase()==="r")this.seek(this.data.frame);
    else if(e.key.toLowerCase()==="j"&&!e.repeat)this.flip("jepa");
    else if(e.key.toLowerCase()==="f"&&!e.repeat)this.flip("rua");
    else return false;
    return true;
  }
  note(s,warn=false){
    const el=this.q("#mlNotice");
    if(this.stale||!el)return;
    el.hidden=!s;el.textContent=s;el.classList.toggle("mlWarn",warn);
  }
  source(s){
    const x=this.q(".mlOrigin");x.textContent=s;x.classList.toggle("mlFresh",!!this.data?.check);
  }
  async go(k,compare){
    if(this.stale)return;
    const stamp=++this.revision;
    this.pause();this.ready=false;this.data=null;
    this.loader?.abort();this.loader=new AbortController();
    const q=this.q;
    this.note("");
    q("#mlCases").value=k;
    q("#mlDeck").hidden=true;q("#mlBusy").hidden=false;
    q("#mlBusy span").textContent="正在读取模型当时看到的画面和机器人走过的轨迹";
    for(const b of this.qa("[data-ml-chapter]")){
      b.classList.toggle("active",b.dataset.mlChapter===k);
      b.setAttribute("aria-pressed",b.dataset.mlChapter===k);
    }
    this.source("读取中");
    this.release();
    try{
      const c=await this.opts.read(k,this.loader.signal);
      if(stamp!==this.revision)return;
      if(c.samples&&this.opts.predict&&this.conf.weights){
        c.check=await this.opts.predict(c,this.loader.signal);
        if(stamp!==this.revision)return;
      }
      this.data=c;
      this.source(c.check?"浏览器计算 JEPA · RUA 实录":"模型实录 · 可切换策略");
      if(!this.opts.compact)document.title="JEPA × Fast-RUA · "+c.topic+" · EasyEmbodied Lab";
      const hand=c.hand;
      const query='seed='+c.info.seed+'&at=choice';
      if(q("#mlPractice"))q("#mlPractice").href=hand?'#/g1?task=kitchen-watch&mode=coach&'+query:'#/home?mode=coach&task='+k.split("-")[0]+'&'+query;
      q(".mlQuestion h2").textContent=c.question;
      q(".mlQuestion span").textContent=(hand?"Unitree G1":"Franka Panda")+" · 第 "+c.frame+" 帧";
      q("#mlCompare").innerHTML=Object.keys(c.methods).map(id=>mlOption(id,mlMethod(c,id))).join("");
      q("#mlFlow").innerHTML=mlEvidence(c);
      if(!this.opts.compact){
        q("#mlDetails").innerHTML=mlDetail(c,this.conf);
        q("#mlEarlier").oninput=ev=>{
          const i=Number(ev.target.value);
          q("#mlChart").innerHTML=mlCharts(c,i);
          if(q("#mlSensors"))q("#mlSensors").innerHTML=mlSensorRows(c,i);
          ev.target.style.setProperty("--val",i/ev.target.max*100+"%");
        };
        if(q("#mlPromptPick")){
          mlShowPrompt(c,q);
          q("#mlPromptPick").onchange=()=>mlShowPrompt(c,q);
        }
        q("#mlEarlier").style.setProperty("--val","100%");
        q("#mlExport").onclick=()=>this.export();
      }
      this.angle="close";
      this.first=c.prefix[0].f;
      q("#mlDeck").hidden=false;q("#mlDeck").inert=true;q("#mlBusy").hidden=true;
      this.setMethod(Object.hasOwn(c.methods,compare)?compare:c.compare);
      await this.build(stamp);
      if(stamp!==this.revision)return;
      this.ready=true;
      q("#mlDeck").inert=false;
      this.paint(c.frame,true);
    }catch(e){
      if(stamp!==this.revision)return;
      this.note("未能打开这组回合。"+e.message,true);q("#mlBusy").hidden=true;q("#mlDeck").hidden=true;
      this.source("加载中断");
    }
  }
  async build(stamp){
    this.release();
    const epoch=++this.epoch,c=this.data;
    try{
      for(const lane of this.lanes){
        if(this.lite)this.players.push(new this.opts.Sketch(lane.host,c.info,{comparison:true}));
        else this.players.push(new this.opts.Stage(lane.host,{view:this.angle,packReader:this.opts.packReader}));
      }
      const geo=c.hand?"kitchen":"home";
      if(!this.lite)await Promise.all(this.players.map(x=>x.open(c.info,this.opts.mesh(geo))));
    }catch(e){
      if(this.epoch!==epoch||stamp!==this.revision)return;
      if(!this.lite){
        this.note("这里无法显示三维画面，已经切换到同一段动作的二维视图。");
        this.lite=true;return this.build(stamp);
      }
      throw e;
    }
    if(this.epoch!==epoch||stamp!==this.revision)return;
    if(!this.lite)this.note("");
    this.mark();
  }
  mark(){
    const angle=this.lite?"lite":this.angle;
    for(const b of this.qa("[data-ml-camera]"))b.classList.toggle("active",b.dataset.mlCamera===angle);
  }
  async view(next){
    if(!this.ready)return;
    const lite=next==="lite";
    if(!lite)this.angle=next;
    if(lite===this.lite){
      this.players.forEach((v,i)=>{
        if(this.angle==="close"){
          v.user=false;
          mlClose(v,this.data.hand,Math.min(this.at,this.paths[i].end));
        }else v.view(this.angle);
      });
      this.mark();return;
    }
    this.pause();this.ready=false;this.lite=lite;
    const stamp=this.revision;
    try{
      await this.build(stamp);
      if(stamp!==this.revision)return;
      this.ready=true;this.paint(this.at,true);
    }catch(e){this.note(e.message,true)}
  }
  flip(which){
    const use={jepa:this.useJepa,rua:this.useRua};use[which]=!use[which];
    this.setMethod(use.jepa?(use.rua?"mixed":"jepa"):(use.rua?"no_jepa":"base"));
  }
  setMethod(k){
    this.pause();
    this.compare=k;
    const c=this.data,q=this.q;
    this.useJepa=["jepa","mixed","raw","reverse","mask"].includes(k);
    this.useRua=["blind","raw","reverse","mask","mixed","no_jepa"].includes(k);
    q("#mlJepa").setAttribute("aria-checked",this.useJepa);
    q("#mlRua").setAttribute("aria-checked",this.useRua);
    q("#mlCompare").value=k;
    q("#mlHint").textContent=mlGuide(c,k);
    this.cohort(c,k);
    const ids=[k,"mixed"];
    this.paths=ids.map(m=>c.paths[c.methods[m].action]);
    this.last=Math.max(...this.paths.map(p=>p.end));
    this.at=c.frame;
    this.revealed=false;
    const slider=q("#mlSeek");slider.min=this.first;slider.max=this.last;
    q(".mlSeek i").style.left=100*(c.frame-this.first)/(this.last-this.first)+"%";
    q("#mlEnd").textContent=mlTime(this.last,c.hz);
    this.lanes.forEach((l,i)=>{
      const m=ids[i];
      l.title.textContent=mlMethod(c,m);
      l.side.textContent=mlRoute(c,m);
      l.action.textContent=mlAction[c.methods[m].action];
    });
    this.diverge=null;
    if(this.paths[0]!==this.paths[1]){
      const n=Math.min(...this.paths.map(p=>p.tail.length));
      for(let j=0;j<n;j++){
        const left=this.paths[0].tail[j].pose,right=this.paths[1].tail[j].pose;
        if(left.some((v,i)=>Math.abs(v-right[i])>.0002)){this.diverge=c.frame+j+1;break}
      }
    }
    this.identicalMotion=this.paths[0]!==this.paths[1]&&!this.diverge&&this.paths[0].end===this.paths[1].end&&
      this.paths[0].tail.every((s,i)=>s.pose.every((v,j)=>v===this.paths[1].tail[i].pose[j]));
    q("#mlDiff").disabled=!this.diverge&&!this.identicalMotion;
    q("#mlDiff").textContent=this.identicalMotion?"看复测":"看分歧";
    if(this.ready)this.paint(this.at,true);
    this.opts.url?.(c.id,k);
  }
  cohort(c,k){
    const family=c.id.split("-")[0],s=this.conf.paired?.[family]?.[k];
    const el=this.q("#mlCohort");
    el.hidden=!s;
    if(!s)return;
    const options=[["changed","动作不同"],["helped","仅 B 成功"],["harmed","仅 A 成功"]];
    el.innerHTML='<div><b>相同初态的配对结果</b><small>'+({shift:"杯位滑动",normal:"杯位稳定",g1:"G1 夹杯"}[family])+' · '+s.n+' 局</small></div>'+
      '<div class="mlCounts">'+options.map(([field,label])=>{
        const keys=s[field].filter(key=>Object.hasOwn(this.conf.cases,key)&&key!==c.id);
        const active=keys.length>0;
        const tag=active?"button":"div";
        return '<'+tag+(active?' data-ml-sample="'+field+'" title="切到这一类的另一局"':'')+'><span>'+label+(active?" ↗":"")+'</span><b>'+s[field].length+'</b></'+tag+'>';
      }).join("")+'</div>';
    for(const b of this.qa("[data-ml-sample]"))b.onclick=()=>{
      const keys=s[b.dataset.mlSample].filter(key=>Object.hasOwn(this.conf.cases,key));
      const next=keys[(keys.indexOf(c.id)+1)%keys.length];
      this.go(next,k);
    };
  }
  jump(){
    if(this.identicalMotion)this.seek(this.data.frame+1);
    else if(this.diverge)this.seek(Math.min(this.last,this.diverge+(this.data.hand?37:28)));
  }
  status(){
    const c=this.data;
    this.q("#mlPlay").textContent=this.playing?"暂停":this.at===c.frame?"播放对照":this.at===this.last?"重播":"继续";
  }
  verdict(end){
    const c=this.data,l=this.q("#mlVerdict");
    const same=c.methods[this.compare].action===c.methods.mixed.action;
    if(end){
      l.className="mlVerdict "+(this.paths[1].ok?"mlGood":"mlBad");
      l.innerHTML='<b>本局结果</b><span>'+mlText(mlSummary(c,this.compare,this.identicalMotion))+'</span><button class="linkBtn" id="mlOverview">看总体结果 ↓</button>';
      this.q("#mlOverview").onclick=()=>{
        if(this.opts.compact){location.hash=this.q("#mlFull").hash+"&view=stats";return}
        const e=this.q("#mlStats");e.open=true;e.scrollIntoView({block:"center",behavior:"smooth"});
      };
    }else{
      l.className="mlVerdict";
      if(this.identicalMotion){
        l.innerHTML='<b>轨迹重合</b><span>又测了一次，杯子的位置没变。两边选的动作不同，机器人接下来的每一帧却都一样。</span>';
        return;
      }
      l.innerHTML='<b>'+(same?"动作相同":"同步对照")+'</b><span>'+(same?"A 和 B 选了同一个动作。换一条 A 的规则再试，或往下看模型给每个动作的分数。":this.lite?"做决定前，A 和 B 看到的情况完全一样。拖动时间线，或点「看分歧」比较动作。":"做决定前，A 和 B 的情况完全一样。拖动画面换个角度，或点「看分歧」比较动作。")+'</span>';
    }
  }
  paint(t,reset=false){
    if(!this.ready)return;
    const c=this.data,q=this.q;
    this.at=Math.min(this.last,Math.max(this.first,t));
    const end=this.at===this.last;
    if(this.revealed!==end||reset){this.revealed=end;this.verdict(end)}
    this.paths.forEach((path,i)=>{
      const n=Math.min(path.end,this.at);
      const s=n<=c.frame?c.prefix[n-this.first]:path.tail[n-c.frame-1];
      const player=this.players[i],l=this.lanes[i];
      player.draw(s,reset);
      if(this.angle==="close")mlClose(player,c.hand,n);
      else if(reset&&!player.user)player.view(this.angle,false);
      l.clock.textContent=mlTime(s.f,c.hz);
      l.tag.textContent=s.result?(path.ok?"✓ 任务完成":"未完成"):(n===c.frame?"决定时刻":s.label);
      l.tag.className="mlBanner"+(s.result?path.ok?" mlPass":" mlFail":"");
      l.note.textContent=s.result?path.headline:(n<c.frame?"共同历史":n===c.frame?"待执行":c.hand?"指距 "+(1000*s.gap).toFixed(1)+" mm":s.aim?"已修正瞄准点":s.probe?"已复测":"沿原轨迹");
    });
    q("#mlTime").textContent=mlTime(this.at,c.hz);
    q("#mlSeek").value=this.at;
    q("#mlSeek").style.setProperty("--val",(this.at-this.first)*100/(this.last-this.first)+"%");
    this.status();
  }
  seek(t){
    if(!this.ready)return;
    this.pause();this.paint(t,true);
  }
  toggle(){
    if(this.playing)this.pause();else this.play(this.last);
  }
  play(limit){
    if(!this.ready)return;
    if(this.at>=limit)this.seek(this.data.frame);
    this.playing=true;this.status();
    let clock=performance.now(),rem=0;
    const tick=time=>{
      if(!this.playing||!this.ready)return;
      rem+=Math.max(0,Math.min(180,time-clock))*this.data.hz*Number(this.q("#mlRate").value)/1000;
      clock=time;const d=Math.floor(rem);rem-=d;
      if(d>0)this.paint(Math.min(limit,this.at+d));
      if(this.at>=limit){this.pause();return}
      this.anim=requestAnimationFrame(tick);
    };
    this.anim=requestAnimationFrame(tick);
  }
  pause(){
    if(!this.playing)return;
    this.playing=false;cancelAnimationFrame(this.anim);
    if(this.data&&this.ready)this.status();
  }
  release(){
    this.epoch++;
    for(const v of this.players)v.dispose();
    this.players=[];
  }
  export(){
    const d=this.data;
    const packet={schema:1,project:"EasyEmbodied Lab",author:"ZZH",case:d.id,source:d.source,frame:d.frame,snapshot:d.start,observation:d.digest,
      flash:this.conf.flash,samples:d.samples,check:d.check,model:this.conf.rua,modelSha:this.conf.models[d.scene],
      evidence:d.evidence,latent:d.latent,ballots:d.ballots,methods:d.methods,selected:[this.compare,"mixed"],
      paired:this.conf.paired?.[d.id.split("-")[0]]?.[this.compare],
      paths:Object.fromEntries(Object.entries(d.paths).map(([k,{tail,...meta}])=>[k,meta]))};
    const b=new Blob([JSON.stringify(packet,null,2)],{type:"application/json"});
    const a=document.createElement("a");a.download="EasyEmbodied-Lab-"+d.id+"-"+d.source+".json";a.href=URL.createObjectURL(b);
    a.click();setTimeout(()=>URL.revokeObjectURL(a.href),1500);
  }
  dispose(){
    this.stale=true;this.revision+=1;
    this.pause();this.loader?.abort();this.events.abort();this.sizer.disconnect();this.release();
  }
}
export {ModelRoom,mlPose,mlImages,mlVoteRows,mlWhy,mlAction,mlMethod,mlInput,mlShort,mlRoute};
