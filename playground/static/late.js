import {$,ico,modal} from "./ui.js";

export const variants={normal:"正序投票",reverse:"逆序投票",consensus:"正反序一致才行动"};
export const filters={all:"全部触发",flip:"成败会变",win:"晚重采样挽回",loss:"晚重采样误伤",mismatch:"顺序改变决定"};
export function explainLate(){
  modal("能不能晚一点再介入",'<h3>从头读夹爪轨迹</h3><p>每 5 步复查一次。之前指距小于 15 mm，连续请求闭爪，但实际指距在这 5 步增大至少 10 mm，就开始计时。等原策略再走 30 步，只有最近 10 步都请求张开且实测指距大于 67 mm，才考虑接管。指距大并不证明任务失败。</p>'+
    '<h3>与早期复查的区别</h3><p>无需已知干扰时刻。这里让原策略继续运动，之前的试验会插入闭爪动作。两次试验的起点不同，请只在同一起点内逐帧对照。点击下方回合编号能打开早期分叉。</p>'+
    '<h3>四条路径</h3><p>继续 C 保留未执行的动作。晚重采样丢弃剩余动作，按新的图像规划。另两条先请求上抬 25 或 65 mm，继续保持张开，再规划。Fast-RUA 比较的是继续和可用的上抬动作，两种顺序不一致时保留 C。晚重采样是单独的对照。</p>'+
    '<h3>如何复现</h3><p>在“从快照接管”打开独立物理环境，选好动作带按空格。可以在回放途中打断，也可以直接尝试现场重规划。</p>');
}

export function lateSummary(report,conditions){
  const c=report.counts;
  const names={C:"继续原候选",redraw:"晚重采样",inspect:"微抬后重规划",back:"上撤后重规划",...variants};
  const labels=Object.keys(names).filter(k=>c.modes[k]);
  const lines=labels.map(k=>{
    const s=c.modes[k];
    return '<tr><td>'+names[k]+'</td><td>'+s.active+'</td><td>'+s.ok+' / '+c.n+'</td><td>'+s.paired+' / '+c.compared+'</td><td>'+s.wins+'</td><td>'+s.losses+'</td></tr>';
  });
  const reasons={no_loss:"未见滑脱信号",ended:"观察期内结束",no_persistent_open:"已不满足条件"};
  const rows=report.ledger.map(r=>{
    const ck=r.check;
    return '<tr'+(r.key?' data-study-row="'+r.key+'"':'')+'><td>'+(r.key?'<button class="linkBtn">'+r.key.toUpperCase()+'</button>':r.source.toUpperCase())+'</td><td>'+r.task+' / '+r.seed+'</td><td>'+conditions[r.condition]+'</td>'+
      '<td>'+(ck.loss??"—")+'</td><td>'+(ck.trigger?"第 "+ck.at+" 步":reasons[ck.reason])+'</td>'+
      labels.map(k=>k!=="C"&&r.tracks[k]==="C"?'<td class="muted">沿用</td>':'<td class="'+(r.outcomes[k]?"succ":"fail")+'">'+(r.outcomes[k]?"成功":"失败")+'</td>').join("")+'</tr>';
  });
  $("#studyStats").innerHTML='<h2>等原策略多走 30 步，会减少误伤吗</h2>'+
    '<p>'+c.n+' 个原回合中，'+c.signal+' 次测到疑似滑脱，'+c.tested+' 次到达复查时刻。只有 '+c.compared+' 次仍持续张开，其他 '+(c.n-c.compared)+' 次保留原动作。计入所有回合，限时仍是 220 步。</p>'+
    '<div class="tableWrap"><table><thead><tr><th>选择</th><th>改动作</th><th>全部成功</th><th>触发后成功</th><th>较 C 挽回</th><th>较 C 变差</th></tr></thead><tbody>'+lines.join("")+'</tbody></table></div>'+
    (c.votes?'<p>Fast-RUA 在相同图像、夹爪历史和 JEPA 预测误差下表决 '+c.votes+' 次。候选顺序变化导致 '+c.disagreements+' 次分歧。一致策略遇到分歧保留 C。晚重采样单独评估，未进入模型菜单。</p>':"")+
    '<p>看过部分开发录像后设计的探索实验。测试时信号只取自夹爪指令和实测指距，不用已知的滑脱时间和任务标签。观察相同初态的不同干扰有助于理解效果，这些记录不能代表独立验证集。</p>';
  $("#studyTable").innerHTML='<div class="panelHead"><h2>哪些回合触发了复查</h2><a href="/studydata/late.json" class="linkBtn" download="late-checks.json">'+ico("export",15)+'实验记录</a></div>'+
    '<p>L 编号可打开这一局的晚复查实录，数字与早期实验的 D 编号相同。保留原动作的列直接沿用 C 的成败。</p>'+
    '<div class="tableWrap"><table><thead><tr><th>回合</th><th>任务 / 初态</th><th>干扰</th><th>信号步</th><th>触发</th>'+labels.map(k=>'<th>'+names[k]+'</th>').join("")+'</tr></thead><tbody>'+rows.join("")+'</tbody></table></div>';
}

export function lateFilter(r,set){
  if(set==="flip")return new Set(Object.values(r.paths).map(x=>x.success)).size>1;
  if(set==="win"||set==="loss")return r.paths.C.success!==r.paths.redraw.success&&r.paths.C.success===(set==="loss");
  if(set==="mismatch")return !!r.selections.consensus?.fallback;
  return true;
}

export function lateExplain(r,same){
  const s=r.check;
  const pair=r.selections.consensus;
  const label=pair?(pair.fallback?"正反序投票不一致，保留原动作。":"正反序投票一致。"):"";
  return '<div class="panelHead"><h3>为什么到这一步</h3><span class="ver">任务 '+r.task+' · 初态 '+r.seed+'</span></div>'+
    '<p>第 '+s.loss+' 步夹爪仍在请求闭合，实测指距却明显增大。继续走到第 '+s.at+' 步，最近 10 步都请求张开，指距 '+s.gap.toFixed(1)+' mm。</p>'+
    '<p>JEPA 五步预测误差 '+r.e5.toFixed(3)+'。'+label+(same?"两侧实际选择了同一段动作。":"")+'</p>'+
    '<a class="linkBtn" href="#/study?case='+r.source+'">看同一局的早期分叉 '+r.source.toUpperCase()+ico("arrow",14)+'</a>';
}
