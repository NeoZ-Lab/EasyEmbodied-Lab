import {$,$$,ico,options} from "./ui.js";

const names={C:"保持原动作",H:"重新采样",B:"首个技能后交还",hold:"多闭爪 5 步",retry:"有条件就退抓",
 P3:"试探后问 P3",guard:"正反序不一致则交还",alarm:"只在 R 警报时问 P3",post:"强制试探后学习选择",
 state:"先判断价值 · 仅本体",jepa:"再加 JEPA",fusion:"再加 RUA 双顺序分数",fusion2:"误伤代价加倍"};
const signed=k=>(k>0?"+":"")+k;
const result=v=>v>0?'<b class="succ">+'+v+'</b>':v<0?'<b class="fail">'+v+'</b>':"0";
const rates={free:"不限总数",0:"禁止干预",10:"每百局 10",25:"每百局 25",50:"每百局 50",100:"每百局 100"};
const f=x=>Number(x).toFixed(1);
const titles={pilot:"先导组",extra:"后续组",clean:"无干扰",slip_short:"短滑脱",slip_long:"长滑脱",3:"饼干盒上",5:"小烤盅上",8:"盘子旁"};

function layout(info,data){
  const n=data.n,groups=info.groups;
  const sub=["pilot","extra","clean","slip_short","slip_long","3","5","8"].filter(k=>groups[k]?.modes.P3).map(k=>{
    const m=groups[k].modes;
    return '<tr><td>'+titles[k]+'</td><td>'+groups[k].n+'</td><td>'+m.C.ok+'</td><td>'+m.P0.ok+'</td><td>'+m.P2.ok+'</td><td>'+m.P3.ok+'</td><td>'+m.P3.wins+'</td><td>'+m.P3.losses+'</td></tr>';
  }).join("");
  return '<div class="panelHead"><h2>什么时候值得接管</h2><a href="/studydata/policies.json" class="linkBtn" download="grasp-replay-decisions.json">'+ico("export",14)+'下载账本</a></div>'+
    '<p>共 '+n+' 局。回放逐次决策，核算相对原动作的收益。每次留出整个取碗任务，用另外两个任务拟合接管与后续动作。'+
    (n===12?"这一小组每个任务只有四局。":"同一初态的三种干扰总在同一组。")+'以下是开发集分析，未用锁定验证集。</p>'+
    '<div class="costControls"><label>干预与请求上限 <select id="costRate">'+options(rates,"free")+'</select></label>'+
    '<label><input type="checkbox" id="costAll"> 请求数另含潜变量读取</label><span id="costText"></span></div>'+
    '<div class="tableWrap"><table id="costResults"></table></div><div class="costCase"><b id="costMethod"></b><span id="costOutput"></span><select id="costExample" aria-label="选择要复盘的回合"></select><button id="costWatch" class="linkBtn">看这次选择 '+ico("diagonal",13)+'</button></div>'+
    '<details><summary>决策顺序、计费和不确定性</summary>'+
    '<p>绿色为相对保持原动作的净增，红色为净减。第一次接管先执行 15 或 20 步，随后才能读试探结果。正反序不一致时选择立即交还，已经发生的接管仍然计费。只在 R 警报时问 P3 也必须有可用技能。</p>'+
    '<p>“先判断价值”的几种方法先从历史状态估计救回和误伤。只有预期净收益超过 0.02 才开始接管。后续选择器使用试探后的状态，逐项加入预测偏差与双顺序得分。训练第一步的目标来自对其他初态拟合的后续选择器。误伤代价加倍仅用于选择，展示仍按一局计一次。</p>'+
    '<p>按编号顺序分别限制干预回合和额外请求，每百局速率按总局数向下取整。复用原计费规则，重采样收 3 次，恢复先留 2 次再结算实际询问。勾选后还要为试探中的 4 次额外策略特征提取留出额度。原控制器的常规采样不在这两笔额外账内。无论总额，每局至多 40 个工具步、220 个仿真步。</p>'+
    '<p id="costNote"></p></details>'+
    '<details><summary>按任务、干扰及批次拆分</summary><div class="tableWrap"><table><thead><tr><th>组别</th><th>总数</th><th>C 成功</th><th>P0 成功</th><th>P2 成功</th><th>P3 成功</th><th>P3 救回</th><th>P3 误伤</th></tr></thead><tbody>'+sub+'</tbody></table></div><p>上述各行会互相重叠，不可相加。使用全部可选分支，不应用上方总预算。</p></details>'+
    '<div id="aliasPanel"></div>';
}

export function ledger(study,data){
  if(!study.alive||!data||data.n!==study.info.cases.length)return;
  const container=$("#costPanel");
  container.innerHTML=layout(study.info,data);
  container.hidden=false;
  const methods=Object.keys(names);
  let active="fusion";
  function change(){
    const rate=$("#costRate").value;
    const strict=$("#costAll").checked&&rate!=="free";
    $("#costAll").disabled=rate==="free";
    const cap=Math.floor(Number(rate)*data.n/100);
    $("#costText").textContent=rate==="free"?"单局最多 40 工具步":"最多 "+cap+" 局干预、"+cap+" 次额外请求";
    const value=k=>data.methods[k][strict?rate+"+":rate];
    $("#costResults").innerHTML='<thead><tr><th>选择器 · 点击看回合</th><th>成功</th><th>救回</th><th>误伤</th><th>净增</th><th>干净组误伤</th><th>接管</th><th>工具步</th><th>额外请求</th><th>特征读取</th></tr></thead><tbody>'+
      methods.map(k=>{
        const r=value(k);
        return '<tr data-cost="'+k+'" class="'+(k===active?"active":"")+'"><td><button>'+names[k]+'</button></td><td>'+r.ok+' / '+data.n+'</td><td>'+r.gain+'</td><td>'+r.harm+'</td><td>'+result(r.delta)+'</td><td>'+r.harm_clean+'</td><td>'+r.interventions+'</td><td>'+r.steps+'</td><td>'+r.calls+'</td><td>'+r.reads+'</td></tr>';
      }).join("")+'</tbody>';
    $$("[data-cost]").forEach(el=>el.onclick=()=>{active=el.dataset.cost;change()});
    const r=value(active),ordered=[...r.picks].sort((a,b)=>Math.abs(b.delta)-Math.abs(a.delta)||Number(b.accepted)-Number(a.accepted));
    $("#costMethod").textContent=names[active];
    $("#costOutput").textContent="净增 "+signed(f(r.pp))+" 个百分点 · 想接管 "+r.requested+" 局，实际 "+r.interventions+" 局";
    $("#costExample").innerHTML=ordered.map(p=>'<option value="'+p.key+'">'+p.key.toUpperCase()+' · '+(p.delta===1?"救回":p.delta===-1?"误伤":p.accepted?"持平":p.wanted?"额度不足":"未接管")+'</option>').join("");
    $("#costWatch").onclick=()=>{
      const item=ordered.find(v=>v.key===$("#costExample").value);
      const query=new URLSearchParams({case:item.key,a:"C",b:item.plan});
      study.choose(item.key,query);
      window.scrollTo(0,0);
    };
    const v=data.methods[active].free,shuffle=data.shuffles[active];
    const keys=Object.keys(shuffle).map(Number);
    $("#costNote").textContent="当前方法 "+names[active]+" 在每百局 10 次、单列特征读取时，另用 128 种顺序重新结算，净增从 "+Math.min(...keys)+" 到 "+Math.max(...keys)+" 局。"+
      (v.interval?"不限总额时按任务、初态分层抽样 4096 次，净增的描述性 95% 区间为 ["+f(v.interval[0])+", "+f(v.interval[1])+"] 个百分点。只覆盖三个任务。":"这一批不足以计算完整的分组区间。");
  }
  $("#costRate").onchange=change;
  $("#costAll").onchange=change;
  change();
  if(data.aliases.length){
    const pairs=data.aliases.filter(a=>a.same);
    const changed=pairs.filter(a=>a.base_flip).length;
    $("#aliasPanel").innerHTML='<h3>第一次看到的状态能区分滑脱长短吗</h3><p>'+data.aliases.length+' 对相同任务、相同初态的短滑脱和长滑脱里，有 '+pairs.length+' 对到首次决定时的物理和图像序列、控制器摘要和输入特征完全相同。其中 '+changed+' 对保持原动作会得到不同成败。后续能否区分，还取决于闭爪试探。</p>';
  }
}
