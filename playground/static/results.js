import {$,$$,app,inventory,ico,safe} from "./ui.js";

const num=(x,n=2)=>x==null?"—":Number(x).toFixed(n);
const pct=x=>num(x*100,2)+"%";
const tasks={
  arm:{normal:"原布局",layout:"家具换位置",jam:"抽屉回弹"},
  home:{normal:"连续取放",routine:"双重扰动",closed:"先开门",shift:"托盘滑动",jam:"柜门回弹",regress:"关门后重开"},
  go2:{normal:"途中封路",clear:"空场",bump:"途中推力"},
  g1:{normal:"封路再按键",station:"近处按键",clear:"直达面板",bump:"途中推力",offset:"面板偏移",resist:"开关卡住"},
  piano:{normal:"远岸",pulse:"跳格",slow:"留白",clean:"远岸 · 无延迟"}
};
const defaultCase={arm:"layout",home:"shift",go2:"normal",g1:"normal",piano:"normal"};
const description={
  arm:"按实际接触、行程与最终状态判定。三项阈值为 126、173、13 mm。“空触”按每次撤手统计，指有过接触却没有达到行程。换位时会随机平移三件设备，固定底座可能直接挡住抽屉。",
  home:"从第一次测距到最后撤手均在同一物理世界。比较按预测误差复查杯位、固定复查杯位和不复查且无重试。复查次数只统计下降前的额外腕部测量，五个预测器都照常运行。省去测量不等于缩短仿真时间。",
  go2:"同一条 5.58 m 路线。中路和一侧在靠近时封闭，初态偶数封左，奇数封右。两种转向都用 37 帧，只有反馈方案根据左侧窄视野测距改道。到站需要停稳。",
  g1:"使用与 Go2 完全相同的选路函数，无跨本体微调。G1 改用自己的步态网络和上肢控制。到站后必须以右手实际压入 9 mm，撤手并保持站立。到站数和按键数分开计。",
  piano:"十指各一个固定白键。用仿真琴键行程越过阈值的时刻匹配同音高起音，容差 ±80 ms。汇总 F1 按整批起音计。时差为已匹配音的平均绝对误差，重入为最后一次错音后到下一次命中的间隔。相同故障音位置只计一次。"
};
const policyName=(k,p)=>p==="flash"?"Flash 离线方案":p==="direct"?({go2:"直接绕行",g1:"直接绕行",piano:"直接跳过"}[k]||"仅跑一遍"):
   p==="reach"?"不修站位":p==="fixed"?"等时转向":p==="retry"?"总是补弹":k==="piano"?"仅按节拍补音":"固定复查";
const table=(columns,rows)=>'<div class="tableWrap"><table><thead><tr>'+columns.map(x=>'<th>'+x+'</th>').join("")+'</tr></thead><tbody>'+
  rows.map(row=>'<tr>'+row.map(x=>'<td>'+x+'</td>').join("")+'</tr>').join("")+'</tbody></table></div>';

const verdict=(k,r)=>{
  const frac=k==="piano"?r.micro_f1:r.ok/r.n;
  return '<span class="outcome"><i><i style="width:'+100*frac+'%"></i></i><b>'+(k==="piano"?pct(frac):r.ok+" / "+r.n)+'</b></span>';
};
const tryLink=(scene,challenge,policy,seed,label)=>{
  if(challenge==="bump")return '<span class="muted">脚本施力</span>';
  return '<a href="#/'+scene+'?seed='+seed+'&task='+challenge+'&mode='+policy+'">'+label+' '+seed+ico("diagonal",11)+'</a>';
};
function metricSet(id){
  if(id==="arm")return [["空触","premature"],["重复操作","repeats"],["视觉误收","false_accept"],["视觉漏收","false_reject"],["目标回退","regressions"]];
  if(id==="home")return [["复查","checked"],["重新瞄准","reaimed"],["重复操作","repeats"],["放稳","placed"],["目标回退","regressions"]];
  if(id==="piano")return [["命中","tp"],["多弹","fp"],["漏音","fn"],["时差 ms","timing",1],["重入 ms","reentry",0],["最高倾角 °","max_tilt",1]];
  return [["碰撞","hits"],["跌倒","falls"],["到站","arrived"],...(id==="g1"?[["按下","contacted"],["伸手","presses"],["重站","realigns"],["补按","hand_retries"]]:[]),["最高倾角 °","max_tilt",1]];
}
function display(id,sub,results){
  const metrics=metricSet(id);
  const h=["策略",id==="piano"?"音符 F1":"整局成功",...metrics.map(m=>m[0])];
  if(id!=="piano")h.push("成功用时 s");
  h.push("打开一局");
  const cells=Object.entries(results).map(([k,r])=>{
    const v=[policyName(id,k),verdict(id,r),...metrics.map(([,key,n])=>n==null?r[key]??"—":num(r[key],n))];
    if(id!=="piano")v.push(num(r.passed_time));
    v.push(tryLink(id,sub,k,r.examples[0]??r.example,r.examples.length?"失败例":"试用"));
    return v;
  });
  const notes=[];
  const ref=results.flash;
  if(id==="home"){
    notes.push("默认策略在 "+ref.n+" 局中省去 "+ref.skipped+" 次复查，实际重新瞄准 "+ref.reaimed+" 次。");
  }
  if(ref.examples.length){
    notes.push("默认策略的未完成原因包括"+Object.entries(ref.failures).map(([name,n])=>"“"+safe(name)+"” "+n+" 局").join("、")+"。");
  }
  if(sub==="offset")notes.push("面板沿纵向后移 13.9 到 19.8 cm，并有少量左右偏移。测距确认后才改变脚下目标。");
  if(sub==="resist")notes.push("第一次伸手物理锁住按钮弹簧，撤手后解除。控制器看接触与按压行程，无权读取锁定参数。");
  if(sub==="bump")notes.push("在第 162 帧施加 120 ms 侧向力，Go2 为 36 N，G1 为 76 N。");
  if(results.auto&&results.auto.gain===0&&results.auto.harm===0)
    notes.push("启用预测门控与固定反馈的"+(id==="piano"?"音符 F1":"成功与否")+"逐局一致。");
  if(results.direct)notes.push("相对"+policyName(id,"direct")+"，默认策略在 "+ref.n+" 对中改善 "+results.direct.gain+" 对、变差 "+results.direct.harm+" 对。");
  return table(h,cells)+'<p class="explain">'+notes.map(note=>'<span>'+note+'</span>').join(" ")+'</p>';
}
function group(id,g){
  const available=Object.keys(tasks[id]).filter(k=>k in g);
  const t=inventory[id],first=defaultCase[id];
  return '<section class="panel group" id="experiment-'+id+'"><header><h2>'+safe(t.name)+' <span class="ver">'+t.v+'</span></h2>'+
    '<div class="segment">'+available.map(k=>'<button data-case="'+k+'" class="'+(k===first?"active":"")+'" aria-pressed="'+(k===first)+'">'+tasks[id][k]+'</button>').join("")+
    '</div></header><p>'+description[id]+'</p><div class="sheet">'+display(id,first,g[first])+'</div></section>';
}
function replay(rows,extra){
  if(!rows?.length)return "";
  const direct=r=>r.variants.direct.success;
  const stats=(tag,pick,note)=>{
    let n=0,gain=0,harm=0;
    rows.forEach(r=>{
      const b=!!r.variants[pick(r)].success;
      n+=Number(b);
      gain+=Number(b&&!direct(r));harm+=Number(!b&&direct(r));
    });
    return [tag,verdict("fork",{ok:n,n:rows.length}),gain,harm,note];
  };
  const data=[stats("立即交还",()=>"direct","第 80 步交还"),stats("固定预选",()=>"hold","闭爪 5 步后交还"),
    stats("动态菜单",r=>r.real_rua,"按开度改变可用动作")];
  const meta=["试探前状态与图像","加新本体状态","加新图像","加五步预测偏差","替换为其他初态的偏差","颠倒候选顺序"];
  const matched=rows.every(r=>extra?.[r.seed]?.votes);
  if(matched)["P0","P1","P2","P3","swap","reverse"].forEach((k,i)=>{
    data.push(stats((["P0","P1","P2","P3","错配","反序"])[i],r=>extra[r.seed].votes[k].path,meta[i]));
  });
  return '<section class="panel group"><header><h2>抓取分叉 <span class="ver">V0.6</span></h2><a href="#/fork?seed=37&frame=60">播放三路实录 '+ico("diagonal",14)+'</a></header>'+
     '<p>LIBERO-Spatial 任务 5。在八个已知回抓案例中，每例从同一份快照分叉，按整局结局计数。救回与反向损失都以立即交还为参照。样本经过选择，独立于实时评测。</p>'+
     table(["策略","整局成功","救回","反向损失","证据或动作"],data)+
     (matched?'<p class="explain">固定菜单下 P0 到 P3 的逐例选择一致。这组案例没有测出新增预测偏差的独立收益。<a href="#/fork?seed=40&compare=matched">对照第 40 号初态</a>　<a href="#/fork?seed=37&compare=signal&frame=85">只加 e5 · P2 / P3</a></p>':"")+'</section>';
}
function predictions(conf,data){
  const models=Object.entries(data.models);
  const count=models.reduce((n,[,m])=>n+m.episodes.train,0);
  const failed=models.reduce((n,[,m])=>n+m.excluded.length,0);
  const metric=table(["场景","训练回合","测试回合","预测跨度","预测 RMSE","保持当前","打乱指令"],models.map(([key,m])=>[
    inventory[key].name,m.episodes.train,m.episodes.test,m.horizon*40+" ms",num(m.holdout.rmse,4),
    num(m.holdout.persist,4),num(m.holdout.permuted,4)]));
  return '<section class="panel group"><h2>模型分别做了什么</h2>'+
   '<p>V4.1 Flash 在六类任务的候选方案中离线选择，顺序与反序共获得 '+conf.flash.valid+' / '+conf.flash.attempts+' 个有效回复。实时页面读取已冻结的选择。抓取实录使用 Fast-RUA 选受限动作，五个实时场景执行本地技能，另有 48 个杯位决策点可加载 Fast-RUA 选择。服务器上的收杯练习也可单次请求本地模型。</p>'+
   '<h3>状态预测器的留出测试</h3><p>使用 '+count+' 个合格回合及手动片段训练五个小型 State-JEPA。另有 '+failed+' 个不合格回合或片段在构建各数据分组时被剔除，存在幸存者偏差。下表是留出回合上的潜变量误差，数值越小越好。保持当前和打乱指令为两种对照，只在同一行内比较。</p>'+
   metric+'<p class="explain">使用最近三帧状态与控制指令。家务和钢琴的离线方案使用偏差门控，其余场景只记录预测。位姿、合成分割、深度及琴键行程来自仿真。这个预测任务不衡量真实机器人性能。</p></section>';
}
export function show(conf){
  let closed=false;
  const stopper=new AbortController();
  document.title="实验结果 · EasyEmbodied Lab";
  app.className="frame reading report";
  const read=async path=>{
    const resp=await fetch(path,{signal:stopper.signal,cache:"no-store"});
    return resp.ok?resp.json():null;
  };
  const start=async()=>{
    const [stats,rows,meta,probe,cup,checks,dock,hall,meals,keysStudy,traffic,fingers,fix,turn]=await Promise.all([read("/api/review"),read("/forkdata/index.json"),read("/forkdata/measures.json"),conf.transfer?read("/api/transfer"):null,conf.cup_advice?read("/api/cup-choices"):null,conf.strokes?read("/api/strokes"):null,conf.cart_study?read("/api/cart-study"):null,conf.hall_study?read("/api/hall-study"):null,conf.kitchen_study?read("/api/kitchen-study"):null,conf.recital_study?read("/api/recital-study"):null,conf.relay_study?read("/api/relay-study"):null,conf.finger_study?read("/api/finger-study"):null,conf.restore_study?read("/api/restore-study"):null,conf.upright_study?read("/api/upright-study"):null]);
    if(closed)return;
    if(!stats){
      app.innerHTML='<div class="intro"><h1>实验结果</h1></div>'+replay(rows,meta)+'<section class="panel"><p>实时评测结果尚未载入。可返回<a href="#/tasks">任务库</a>。</p></section>';
      return;
    }
    const ids=["go2","g1","arm","home","piano"];
    app.innerHTML='<div class="intro"><div><h1>实验结果</h1><p>'+stats.count+' 个基础仿真回合　·　'+(rows?.length||0)+' 个回抓快照　·　MuJoCo '+safe(stats.mj)+'</p></div>'+
      '<div class="exportRow">'+(conf.audit?'<a class="btn" href="/evidence">干预预算试算</a><a class="btn" href="/download/evidence" download>'+ico("export",15)+'复核包</a>':'')+'<a class="btn" href="/api/review" download="embodied-summary.json">'+ico("export",15)+'摘要</a><a class="btn" href="/api/records" download>'+ico("export",15)+'逐局数据</a></div></div>'+
      '<section class="panel protocol"><h3>怎样读这组结果</h3><p>初态 '+stats.start+'–'+(stats.start+stats.n-1)+'。同一场景内，各策略从相同初态出发，使用同一干扰。钢琴对重复的故障组合去重。各指标按列累计，用时、时差和重入取平均。选择情境切换数据，点击示例可以重新模拟。</p>'+
      '<p>这些都是受控演示。相同的低层策略和传感器也提供给对照组。分数差包含技能、反馈规则和任务设定的影响，不能单独归因于语言模型。</p></section>'+
      (conf.development?'<a class="studyOpen" href="#/study">'+ico("fork",16)+'抓取开发集 · 看同一初态的不同决定、分叉实录和模型选择'+ico("arrow",16)+'</a>':"")+
      ids.map(id=>group(id,stats.summary[id])+(id==="g1"?transfer(probe)+docking(dock)+hallTrials(hall)+relayResults(traffic):id==="home"?cupResults(cup)+mealsResults(meals)+restoreResults(fix)+uprightResults(turn)+fingerResults(fingers):id==="arm"?strokeStudy(checks):id==="piano"?concert(keysStudy):"")).join("")+replay(rows,meta)+predictions(conf,stats)+
      '<div class="colophon"><span>本次评测结束于 '+safe(stats.created.slice(0,19).replace("T"," "))+' UTC</span><a href="#/tasks">返回任务库</a></div>';
    if(checks)for(const button of $$("[data-stroke]"))button.onclick=()=>{
      for(const x of $$("[data-stroke]")){
        x.classList.toggle("active",x===button);
        x.setAttribute("aria-pressed",String(x===button));
      }
      $("#strokeTable").innerHTML=strokeTable(button.dataset.stroke,checks);
    };
    for(const id of ids){
      const container=$("#experiment-"+id);
      const buttons=$$("[data-case]",container);
      buttons.forEach(btn=>btn.onclick=()=>{
        buttons.forEach(other=>{other.classList.toggle("active",other===btn);other.setAttribute("aria-pressed",String(other===btn))});
        $(".sheet",container).innerHTML=display(id,btn.dataset.case,stats.summary[id][btn.dataset.case]);
      });
    }
  };
  start().catch(e=>{if(!closed)app.innerHTML='<div class="opening">无法读取评测数据。'+safe(e.message)+'</div>'});
  return {dispose(){closed=true;stopper.abort()}};
}

function concert(source){
  if(!source)return "";
  const names={anchor:"锁定手臂",direct:"漏音跳过",retry:"迟到也补",flash:"按拍换位"};
  const titles={spectrum:"四个八度",crossfade:"折光",nocturne:"夜航"};
  const rows=Object.entries(source.counts).map(([key,r])=>{
    const [song,policy]=key.split("/");
    return [titles[song],names[policy],r.n,r.tp+" / "+r.total,r.fp,r.black,r.changes,(100*r.f1).toFixed(2)+"%",num(r.timing),r.reentry??"—",num(r.tilt),r.falls];
  });
  return '<section class="panel group" id="extendedKeys"><header><h2>双手换位能覆盖多少个音</h2><a href="/api/recital-study" download="extended-keys.json">下载 '+source.rows.length+' 局 '+ico("export",14)+'</a></header>'+
    '<p>《四个八度》覆盖 E2–E6，《夜航》包含双手和弦。《折光》的两处阻塞各有 4 个可能位置，16 种组合分别测试。两个固定手位对照沿用相同指法计划，双臂保持在初始键区。</p>'+
    table(["曲目","动作","次数","命中","多按","黑键","换位","F1","时差 ms","重入 ms","最大倾角 °","跌倒"],rows)+
    '<p class="explain">统计 88 个实体琴键越过行程阈值的实际起音。按音高和 ±80 ms 一一匹配。表中重入用最后一次漏音到下一次匹配的时长，F1 与计数取回合均值。身体失稳会提前结束。未评估力度、延音踏板或音色。</p>'+
    '<p><a href="#/piano?task=nocturne">听《夜航》</a>　<a href="#/piano?task=spectrum&mode=manual">自由换手位</a>　<a href="#/pair?case=tempo">比较补弹策略</a></p></section>';
}

function mealsResults(data){
  if(!data)return "";
  const cases={kitchen:"常规","kitchen-shift":"杯子换位","kitchen-slip":"夹具卡住","kitchen-return":"柜门回弹","kitchen-closed":"关门起步","kitchen-full":"关门起步＋双故障"};
  const controls={direct:"沿用杯位",once:"测量后只做一次",flash:"家务预案 · 复查"};
  const rows=Object.entries(data.counts).map(([k,r])=>{
    const [ch,mode]=k.split("/");
    return [cases[ch],controls[mode],r.ok+" / "+r.n,r.opened||"—",r.placed,r.closed,r.pickup,r.door,r.falls,r.lost,num(r.error),num(r.time)];
  });
  return '<section class="panel group" id="meals"><header><h2>G1 走到柜前，放杯后退回过道</h2><a href="/api/kitchen-study" download="kitchen.json">下载 '+data.rows.length+' 局 '+ico("export",14)+'</a></header>'+
    '<p>初态 9100–9139 改变杯子位置。杯子换位、夹具卡住、柜门回弹和双故障都将杯子额外横移 44 mm。后两类任务需要先拨开滑门再定位杯子。夹具故障持续 1.8 秒，回弹试验沿滑轨施加 240 ms 的力。每组从同一物理状态连续执行，途中不重置。</p>'+
    table(["情境","策略","全部完成","开柜","放稳","关好","重夹","再关","跌倒","放稳后丢失","杯位偏差 mm","时长 s"],rows)+
    '<p class="explain">最后两列是中位数，其余是回合或事件计数。全部完成要求双指夹住、杯子抬升超过 30 mm、放杯误差小于 41 mm、门行程至少 260 mm、接触推门并后退至少 435 mm。G1 使用定制双指夹具、模拟分割测距和固定工位。Flash 复用此前的家务选择。故障注入是有意的，未测试任意厨房。</p>'+
    '<p><a href="#/g1?task=kitchen-full">开柜到离场</a>　<a href="#/pair?case=supper">双故障对照</a>　<a href="#/g1?task=kitchen-return">接管右手</a>　<a href="#/pair?case=cups">杯位换了</a>　<a href="#/pair?case=pinch">夹空一次</a>　<a href="#/pair?case=latch">只补关门</a></p></section>';
}

function hallTrials(data){
  if(!data)return "";
  const fields={fixed:"临时加箱 · 固定地图",auto:"临时加箱 · 测距更新",search:"找指定色标"};
  const lines=["go2","g1"].flatMap(id=>Object.keys(fields).map(name=>{
    const row=data.counts[id+"_"+name];
    return [id==="go2"?"Go2":"G1",fields[name],row.ok+" / "+row.n,num(row.distance),num(row.duration),row.hits,row.falls,name==="search"?num(row.seen):"—"];
  }));
  return '<section class="panel group" id="hallResults"><header><h2>同一张地图，换个身体走</h2><a href="/api/hall-study" download="hall.json">下载 '+data.rows.length+' 局 '+ico("export",14)+'</a></header>'+
    '<p>用初态 9000–9039 各生成一张 7 × 5 布局。临时加箱时，出发后直线通道一定会被挡住。固定地图会直接遇阻。另一项独立任务从三个候选位置寻找指定颜色的标记，位置已知，颜色需要在视野内测量。</p>'+
    table(["本体","任务","到站","平均米数","平均秒数","碰撞","跌倒","平均辨认数"],lines)+
    '<p class="explain">定位来自仿真位姿，障碍和标记由射线测量，颜色由命中几何体的分割编号给出。结果不涵盖任意编辑地图、极窄通道或真实 RGB 检测。'+
    '<a href="#/pair?case=ware">对照两种选路</a>　<a href="#/go2?task=search">寻找色标</a>　<a href="#/g1?task=studio">自己摆货箱</a></p></section>';
}

function docking(d){
  if(!d)return "";
  const set=["direct","scaled","auto"],desc={direct:"沿用标称时间",scaled:"按指令速度计时",auto:"看车速停车"};
  const lines=set.map(m=>{
    const trials=["cart","cart-fast","cart-drag"].map(c=>d.counts[c][m]);
    const bad=trials[2];
    return [desc[m],...trials.map(v=>v.ok+" / "+v.n),num(bad.error),bad.wins,bad.harm,bad.falls];
  });
  return '<section class="panel group" id="docking"><header><h2>G1 推车，什么时候松手</h2><a href="/api/cart-study" download="docking.json">下载 '+d.rows.length+' 局 '+ico("export",14)+'</a></header>'+
    '<p>双手都要接触横杆，松手后车台四角都进绿色库位，机器人要站稳。初态 8100–8139 改变车的位置和指令速度。在快速推车的第 4 秒额外施加 0.88 秒阻力。每个初态的三种方式使用相同的起始物理状态。</p>'+
    table(["策略","正常","快速","快速加阻力","偏差 cm","挽回","变差","跌倒"],lines)+
    '<p class="explain">后四列只统计加阻力情境。偏差为纵向绝对误差中位数，挽回和变差相对按指令速度计时。看车速方案使用车道测距估计滑行距离。这是直线停车试验。<a href="#/pair?case=dock">打开推车对照</a> 或 '+tryLink("g1","cart-drag","auto",8100,"直接推车")+'。</p></section>';
}

function transfer(d){
  if(!d)return "";
  const names={take:"转向后立即选路",always:"每次再看",guard:"固定规则",source:"Go2 学习 · 冻结",target:"G1 从头学习"};
  const trials=d.experiments.test;
  const example=d.examples[0];
  const visible=["take","always","guard","source","target"].map(k=>{
    const m=trials[k];
    const threshold=k==="take"||k==="always"?"—":m.threshold>37?"仅缺失":m.threshold*40+" ms";
    return [names[k],threshold,verdict("g1",m),m.extra,m.hits,m.falls,num(m.time),num(m.mean_reward)];
  });
  const rows=d.curves.map(row=>{
    const m=row.results;
    return [row.n,num(m.scratch.mean_reward),num(m.frozen.mean_reward),num(m.adapt.mean_reward),
      num(m.joint.mean_reward),num(m.pool.mean_reward),m.frozen.negative+" / "+d.sessions];
  });
  return '<section class="panel group" id="transfer"><header><h2>岔路上，值得再看一次吗</h2>'+
    '<a href="/api/transfer/records" download>'+d.pairs.toLocaleString("zh-CN")+' 对分叉原始数据 '+ico("export",14)+'</a></header>'+
    '<p>测距暂时中断时，路障可能换侧。每个初态在转向后保存快照，比较用现有证据选路和额外等 0.84 秒。学习器只取最后一次有效读数的年龄。下表是 G1 在 '+trials.source.n+' 个未参与训练的新布局上的表现，Go2 的阈值冻结后直接使用。</p>'+
    table(["策略","复查阈值","成功","额外复查","碰撞","跌倒","平均秒数","均分"],visible)+
    '<p class="explain">得分为成功加 100，碰撞扣 15，跌倒扣 60，每秒扣 2。表中时间包括失败回合。新布局的路障纵向位置在训练区间之外。'+
    (example!=null?'打开初态 '+example+'，比较'+tryLink("g1","far","flash",example,"只转向")+' 与 '+tryLink("g1","far","source",example,"冻结策略")+'。':"")+'</p>'+
    '<details><summary>查看少样本迁移对照</summary><p>Go2 和 G1 各 256 个训练初态。每个标注量抽取 20 组，比较在同一 G1 测试集上的均分。“从头”只用 G1，“校准”用冻结阈值作先验，“等量联合”各取一半，“合并”使用全部 Go2 标注外加指定数量的 G1。末列是冻结策略低于 G1 从头训练的组数。</p>'+
    table(["标注对数","从头","冻结","校准","等量联合","合并","负迁移"],rows)+
    '<p class="explain">这项试验只检验复查阈值的迁移。两种身体各自保留原步态控制器。共享同一条走廊和仿真传感器，测距丢帧为合成扰动。上表的 G1 从头学习使用按编号排序的前 128 对标注。</p></details></section>';
}

function cupResults(info){
  if(!info)return "";
  const n=info.n,fields=["normal","shift"];
  const labels={reuse:"仅沿用旧杯位",inspect:"固定复测",rule:"预测误差门控",blind_normal:"RUA · 旧图",
      jepa_normal:"加误差 · 正序",jepa_reverse:"加误差 · 反序",permuted:"错配误差 · 正序",consensus:"两序一致才采用"};
  const items=Object.entries(labels).map(([k,name])=>{
    const a=info.summary.normal[k],b=info.summary.shift[k];
    return [name,verdict("home",a),a.probes,verdict("home",b),b.probes,b.repeated,b.falls];
  });
  const trouble=info.records.find(r=>r.scenario==="shift"&&r.applied==="reuse"&&!r.results.reuse.ok);
  return '<section class="panel group" id="cupStudy"><header><h2>复查杯位时，模型看到了什么</h2>'+
    '<a href="/api/cup-choices" download="cup-choices.json">逐项选择与分数 '+ico("export",14)+'</a></header>'+
    '<p>Flash 选择保留已完成目标的方案。每对初态共用两张抓取前的旧腕部图，分别模拟托盘不动和托盘滑动。Fast-RUA 在沿用旧杯位和重新测量之间选择。“加误差”额外提供了 State-JEPA 最近 19 帧的峰值。两种后续动作从同一物理状态各跑一次，其余恢复规则一致。</p>'+
    table(["首次决策","未移动成功","复测","移动后成功","复测","额外抓取","倾倒"],items)+
    '<p class="explain">加入误差时，颠倒候选后只在 '+info.agreement.jepa+' / '+n+' 个分支起点上选择相同。两序不一致时退回本地 1 倍阈值。这个组合在移杯时没有超过简单阈值，网页默认保留误差门控。</p>'+
    '<p class="explain">A800 上共 '+info.calls+' 次本地推理，中位耗时 '+num(info.median_ms/1000,2)+' 秒。相同输入共享一次推理。该对照策略只查预计算的观测签名，覆盖初态 0–7 和 440–455，其他输入自动回退。'+
    tryLink("home","shift","rua",0,"试用组合")+
    (trouble?'　'+tryLink("home","shift","rua",trouble.seed,"查看一致但选错的初态"):"")+'</p></section>';
}

function strokeStudy(d){
  if(!d)return "";
  const labels={switch:"按钮",door:"关门",drawer:"抽屉"};
  return '<section class="panel group" id="strokeStudy"><header><h2>抽屉上学到的判断，换到按钮还管用吗</h2>'+
    '<div class="segment">'+Object.entries(labels).map(([k,t])=>'<button data-stroke="'+k+'" class="'+(k==="switch"?"active":"")+'" aria-pressed="'+(k==="switch")+'">'+t+'</button>').join("")+'</div></header>'+
    '<p>只在 '+d.results.source.n+' 个抽屉布局上训练，之后冻结。把首次观测除以机构全行程时，学到的阈值为 '+num(d.coefficients.relative)+'。除以任务要求行程时，学到 '+num(d.coefficients.stroke)+'，恰好与手写规则相同。下表只含未参与训练的初态。</p>'+
    '<div id="strokeTable">'+strokeTable("switch",d)+'</div>'+
    '<details><summary>怎样判断补做、漏做和误伤</summary><p>每次换位后先做一次。滑轨在撤手时受反力，按钮在第一次下探时有高度误差。读合成深度和接触标记后，允许原地补做一次。发生固定遮挡时，所有策略都触发保护。'+d.n+' 个决策点里，'+d.pairs+' 个允许分叉。用同一快照分别实跑交还与补做，然后按每项策略的选择计分。</p>'+
    '<p>“多做”表示直接撤手本可成功却做了第二次。“漏做”表示补做可挽回却放弃。“变差”表示补做导致原本成功的回合失败。“误碰”只统计其他机构发生超过 5 mm 的行程变化。时间含失败回合。'+
    '<a href="/api/strokes/records" download>下载决策与物理分叉 '+ico("export",14)+'</a></p></details></section>';
}

function strokeTable(part,d){
  const g=d.results[part];
  const names={contact:"碰到就交还",repeat:"总是补做",engineering:"手写目标行程",relative:"抽屉迁移 · 按全程",stroke:"抽屉迁移 · 按目标"};
  const rows=Object.entries(names).map(([name,title])=>{
    const v=g.policies[name];
    return [title,verdict("arm",v),v.repeats,v.redundant,v.lost,v.gains,v.harm,v.collateral,num(v.mean_time)];
  });
  let examples="";
  if(part==="switch")examples='<a href="#/pair?case=keycap&seed=5603">对照多按一次</a>　<a href="#/pair?case=keycap&seed=5637">对照临界误判</a>';
  else if(part==="door")examples='<a href="#/pair?case=stroke&seed=4603">对照碰到却没关好</a>';
  else examples=tryLink("arm","gate-drawer","stroke",g.examples.locked[0],"查看受阻布局");
  return table(["策略","成功","补做","多做","漏做","挽回","变差","误碰","平均秒数"],rows)+
    '<p class="explain">初态 '+d.groups[part][1]+'–'+(d.groups[part][1]+g.n-1)+' 有 '+g.early+' 次接触时未达标，'+g.interlocks+' 次被固定底座挡住。'+examples+'</p>';
}

function relayResults(data){
  if(!data)return "";
  const cases={relay:"正常","relay-slip":"中途离板","relay-lock":"按键受阻","relay-lag":"通信延迟"};
  const settings={rush:"开门就走",auto:"等到按键",sync:"信号到就走",source:"检查信号时间"};
  const rows=Object.entries(data.counts).map(([key,r])=>{
    const [task,mode]=key.split("/");
    return [cases[task],settings[mode],r.ok+" / "+r.n,r.collisions,r.falls,r.retry,r.wait,r.mean??"—",
      tryLink("g1",task,mode,r.failed[0]??9600,r.failed.length?"看失败":"重跑")];
  });
  return '<section class="panel group" id="signalStudy"><header><h2>Go2 和 G1 如何接力通过同一道闸门</h2><a href="/api/relay-study" download="relay.json">下载 '+data.rows.length+' 局记录</a></header>'+
    '<p>Go2 压住踏板，G1 进入闸口时广播消息。松板后，如果闸口没人，门会落下。G1 走到另一侧按下开关，门才会保持开启。成功要求双方都站稳，没有碰闸或跌倒。碰闸、跌倒、补按与拒绝过期消息均按回合计。</p>'+
    table(["情境","Go2 何时离板","整局成功","碰闸","跌倒","补按","拒绝","成功均时 s","打开一局"],rows)+
    '<p>初态 9600–9639。前三项消息延迟为 0–120 ms，最后一项覆盖 20 档延迟，每档只有两局。时效规则沿用 Go2 导航学到的 '+(data.threshold*40)+' ms 阈值。保守选择是等按键，检查信号时间的主要好处是正常时更快。这里用几何位置模拟光幕，没有测量真实网络。</p>'+
    '<p><a href="#/g1?task=relay-slip&mode=source">切换驾驶</a>　<a href="#/pair?case=dash">过早离开</a>　<a href="#/pair?case=signal">消息迟到两秒</a>　<a href="#/pair?case=handover">重新踩板</a></p></section>';
}

function fingerResults(data){
  if(!data)return "";
  const methods={lift:"直接抬起",hold:"多等 0.72 秒",align:"总是重抓",gap:"只看指间距",geometry:"间距与俯视测距",jepa:"预测超限就重抓",blind:"RUA 不给预测值",raw:"RUA 提供预测值",reverse:"RUA 反序",fusion:"双序不一致则抬手",six:"六种顺序平均",flash:"预案、预测与受限 RUA",best:"事后选最快成功分支"};
  const c=data.counts;
  const rows=Object.entries(methods).map(([tag,name])=>{
    const r=c.methods[tag],a=r.actions;
    return [name,r.ok+" / "+r.n,r.falls,a.lift,a.hold,a.align,r.delay_s.toFixed(3),r.success_s?.toFixed(2)??"—"];
  });
  return '<section class="panel group" id="fingerStudy"><header><h2>G1 夹杯后，该立即抬手吗</h2><a href="/api/finger-study" download="finger.json">下载分支与决策</a></header>'+
    '<p>12 个物理初态各设 5 种夹取条件。第 546 帧停止，记录两张合成俯视图、指间距、相对位置和手指 JEPA 预测误差。在同一状态分别执行三种动作，直至离场或失败。下表用这 180 个结局回算每项决策的收益。额外时间按所选动作计，不含模型推理。</p>'+
    table(["选择方法","整局成功","跌倒","抬起","等待","重抓","平均额外 s","成功均时 s"],rows)+
    '<p>Fast-RUA 在去重后的 '+data.calls+' 个输入上本地推理。提供预测值后，常规顺序有 '+c.jepa_changes+' 次改选。反转候选顺序有 '+c.order_changes+' 次改选。组合方案将已发现的明显错位交给重新定位，并在意见冲突时使用几何判断。这批回合中，组合选择与两项几何量的简单规则打平，尚不能证明模型带来增益。</p>'+
    '<p><a href="#/g1?task=kitchen-watch&mode=coach&seed=0">试一局</a>　<a href="#/g1?task=kitchen-watch&mode=coach&seed=3">相同指间距，不同杯位</a>　<a href="#/g1?task=kitchen-watch&mode=flash&seed=2">正常闭爪</a></p></section>';
}

function restoreResults(study){
  if(!study)return "";
  const labels={once:"完成一次就走",door:"只补关柜门",always:"可执行的都重做",aim:"只在夹回前定位",flash:"分别检查与补救"};
  const counts=study.counts;
  const methods=study.policies.map(k=>{
    const r=counts.all[k];
    return [labels[k],r.ok+" / "+r.n,r.cup,r.door,r.unneeded,r.falls,r.mean_seconds.toFixed(2)];
  });
  const tests=Object.entries(study.cases).map(([k,name],i)=>{
    const g=counts[k];
    return [name,g.door.ok,g.always.ok,g.aim.ok,g.flash.ok,g.flash.error,
      tryLink("g1","kitchen-restore","coach",i,"做决定")];
  });
  return '<section class="panel group" id="restoreStudy"><header><h2>已经做对了，什么情况下需要重做？</h2><a href="/api/restore-study" download="restore.json">下载 '+study.rows.length+' 条分支</a></header>'+
    '<p>40 个初态分别完成开柜、取杯、放杯和关门。第 932 帧分出六种外力，第 949 帧再比较五个选择器。杯子和柜门各限补救一次。只要重做了一项本来合格的动作，该局就计一次多余操作。</p>'+
    table(["策略","整局成功","重夹","补关","多余操作","跌倒","平均秒数"],methods)+
    '<p>每格是 40 局中的成功数。杯心偏差是按需补救后的中位数，夹回前后两次测量都用顶视分割深度。外力动到杯底时，杯子可能滑开，碰到较高的杯身后，偏离又翻倒的杯子会被拒抓并计作失败。</p>'+
    table(["情境","只关门","都重做","定位一次","按需修复","偏差 mm","亲自试"],tests)+
    '<p>这是相同物理起点上的分支，40 个初态是独立分组。人工控制器复用先前选定的 Flash 预案，模型没有为这些读数重新做决定。<a href="#/pair?case=restore">看双路对照</a>　<a href="#/g1?task=kitchen-restore&mode=coach&seed=5">看旧技能的失败</a></p></section>';
}

function uprightResults(study){
  if(!study)return "";
  const groups={previous:"原来失败的 40 局",new:"新 40 局"};
  const methods={leave:"放弃扶杯",direct:"不动门，直接转腕",blind:"让路，固定抓点",clearance:"让路，测量抓点"};
  const rows=Object.entries(study.counts).flatMap(([g,results])=>Object.entries(results).map(([m,r])=>
    [groups[g],methods[m],r.ok+" / "+r.n,r.hit,r.fall,r.median,r.error,
      tryLink("g1","kitchen-right",m,g==="previous"?9700:9800,"重跑")]));
  return '<section class="panel group" id="uprightStudy"><header><h2>新动作 · 先挪开把手，再转腕扶杯</h2><a href="/api/upright-study" download="upright.json">下载 '+study.rows.length+' 条分支</a></header>'+
    '<p>上一个实验有 40 次杯子完全倾倒。保留那张表，在同一批第 949 帧的状态上追加侧夹、抬起和转腕。再在初态 9800–9839 用 5.0 到 5.6 N 范围内的不同外力重新测试。原有 40 局不计为新样本。掌根碰到柜门立即停止。</p>'+
    table(["分组","动作","成功","掌根碰门","摔倒","总时长中位 s","偏差中位 mm","打开"],rows)+
    '<p>只支持杯口朝外且在可达区内的侧倒姿态。这批实验中，固定抓点和用测距调整抓点的成功数相同。关键是给转腕让出空间。离场时仍然要求关好门、放稳杯子、双脚站稳。<a href="#/g1?task=kitchen-right&mode=coach&seed=0">亲自选择</a>　<a href="#/pair?case=right">两路对照</a>　<a href="#/films?show=upright">完整录像</a></p></section>';
}
