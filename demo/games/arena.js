/* Broadcast controls, replay inspection and optional same-origin live races. */
"use strict";
(() => {
  const $=s=>document.getElementById(s), {t,short,action}=Words;
  const esc=v=>String(v).replaceAll("&","&amp;").replaceAll("<","&lt;").replaceAll(">","&gt;").replaceAll('"',"&quot;");
  const put=(id,html)=>{ if($(id)._last!==html){$(id).innerHTML=html;$(id)._last=html;} };
  const button=(name,i,active)=>'<button data-value="'+i+'" class="'+(active?'on':'')+'" aria-pressed="'+active+'">'+name+'</button>';
  const opt=(key,name)=>'<option value="'+esc(key)+'">'+esc(name)+'</option>';
  const modes=["tv","chase","hand","map"],groups=["all","duel","touch","line"];
  const viewer=new Stadium.Viewer($("world"),$("ink"));
  viewer.redraw=()=>{if(r)draw();};
  const mediaReduced=window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  const series={hard:[],league:[],featured:[],mine:[]};
  const cups=new Map();
  let section="featured",records=[],r,idx=-1,ms=0,playing=false,lastTime=0,countdown=0,mode="tv",focus=0,group="all";
  let config=null,socket=null,turn=null,notice="",counted=false,raf=0,detailKey="",boardAt=0,markersAt=0;
  const live=()=>!!socket;
  const duration=()=>live()?r.limit:r.tick;
  const secs=ms=>(ms/1000).toFixed(3);
  const title=c=>Words.en?c.en:c.zh;
  const isApi=name=>!(["pilot","rival","scout","surfer","human"].includes(name));
  const eventText=e=>esc(Words.event(e,r));
  const laneColor=i=>Number.isInteger(i)?Robots.hex(i):"#778e9f";
  const publicEvents=()=>r.events.filter(e=>e.kind!=="clear");
  function localized(){
    document.documentElement.lang=Words.en?"en":"zh-CN";
    document.title=t("title")+" · EasyEmbodied Lab";
    document.querySelectorAll("[data-t]").forEach(el=>el.textContent=t(el.dataset.t));
    $("lang").textContent=Words.en?"中文":"EN";
    $("full").title=Words.en?"Fullscreen":"全屏";
    $("restart").title=Words.en?"Restart":"从头开始";
    for (const id of ["full","restart"]) $(id).setAttribute("aria-label",$(id).title);
    if(!r)return;
    trackButtons();
    cameras();
    $("driver").innerHTML=r.names.map((n,i)=>opt(i,(i+1)+" · "+short(n))).join("");
    $("driver").value=focus;
    $("board").classList.toggle("dense",r.names.length>5);
    $("compareCups").hidden=!(series.hard.length&&series.league.length);
    $("season").textContent=r.course.stages.some(CourseWorks.active)?"02":"01";
    $("finishReview").hidden=live()||!r.line?.length;
    $("world").title=t("mapNote");
    $("distance").textContent=r.course.length+" m · "+r.names.length+" "+t("lanes");
    $("engine").textContent=r.engine+" · "+r.robot.toUpperCase()+" · "+r.step_ms+" ms · "+t("seed")+" "+r.seed;
    $("badge").textContent=(live()?t("live"):t("saved"))+" · "+(r.names.some(isApi)?"API":"CPU")+" · "+r.robot.toUpperCase();
    $("badge").classList.toggle("live",live());
    $("setup").textContent=live()?t("stop"):t("setup");
    $("download").disabled=live();
    $("load").disabled=live();
    $("rankLabel").textContent=t("ranking");
    detailKey="";markersAt=-1;
    entries();cup();showTurn();icon();draw(true);
  }
  function trackButtons(){
    const available=Object.keys(series).filter(k=>series[k].length);
    $("series").hidden=available.length<2;
    $("series").innerHTML=available.map(k=>opt(k,cups.has(k)?t("tour")+" "+cups.get(k).id:t(k))).join("");
    $("series").value=section;$("series").disabled=live();
    const byCourse=new Map();
    records.forEach((h,i)=>{
      const key=h.course.key;
      if(!byCourse.has(key))byCourse.set(key,[]);
      byCourse.get(key).push(i);
    });
    const heats=byCourse.get(r.course.key)||[];
    $("heat").hidden=heats.length<2||live();
    $("heat").innerHTML=heats.map((u,k)=>opt(u,(Words.en?"Heat "+(k+1):"第 "+(k+1)+" 场")+" · "+records[u].robot.toUpperCase())).join("");
    $("heat").value=idx;
    $("tracks").innerHTML=Array.from(byCourse,([key,indices],n)=>{
      const i=indices.includes(idx)?idx:indices[0], h=records[i];
      const extra=h.names.length+" "+t(h.names.every(isApi)?"models":"lanes");
      const selected=key===r.course.key;
      return '<button class="tab '+(selected?'on':'')+'" aria-pressed="'+selected+'" data-index="'+i+'"><span class="n">'+String(n+1).padStart(2,"0")+'</span><span><b>'+esc(title(h.course))+'</b><small>'+esc(h.robot.toUpperCase())+" · "+extra+" · "+Number(h.course.length)+' m</small></span></button>';
    }).join("");
    $("tracks").hidden=byCourse.size<=1 && idx>=0;
    const tab=$("tracks").querySelector(".on");
    if(tab)$("tracks").scrollLeft=tab.offsetLeft-$("tracks").offsetLeft-30;
  }
  function cameras(){
    viewer.reset();
    $("cameras").innerHTML=modes.map(m=>button(t(m),m,m===mode)).join("");
    $("cameras").hidden=!viewer.g.gl;
  }
  function focusOn(i,follow){
    focus=i;$("driver").value=i;
    if(follow)mode=r.robot==="g1"?"hand":"chase";
    cameras();detailKey="";draw(true);
  }
  function updateBoard(frame){
    const rows=r.results.map(({lane,tick,rank})=>({
      i:lane, rank, finish:tick!==null&&tick<=ms, tick, x:Math.max(0,frame[lane+2][0])
    }));
    rows.sort((a,b)=>a.finish&&b.finish?a.tick-b.tick:a.finish?-1:b.finish?1:b.x-a.x);
    const over=!live()&&ms>=r.tick;
    put("board",rows.map(({i,x,tick,rank,finish},position)=>{
      const boost=r.events.find(e=>e.kind==="boost"&&e.lane===i&&e.tick<=ms);
      const duration=boost?Math.max(0,boost.tick+4000-ms):0;
      const row=r.decisions.findLast(d=>d.lane===i&&d.tick<=ms);
      const skill=finish?"#"+rank+" · "+t("end"):over?t("unavailable"):row?action(row.command):t("notyet");
      const distance=finish?secs(tick)+" s":Math.min(x,r.course.length).toFixed(2)+" m";
      const place=finish?"#"+rank:over?t("unavailable"):"";
      const energy=duration>0?t("boost")+" "+(duration/1000).toFixed(1)+"s":boost?t("spent"):t("boost");
      return '<button class="racer '+(focus===i?'selected':'')+'" style="--paint:'+laneColor(i)+'" data-lane="'+i+'" title="'+esc(r.names[i])+'">'+
        '<span class="row1"><span class="rank">'+(i+1)+'</span><b>'+esc(short(r.names[i]))+'</b><small class="place">'+esc(place)+'</small><strong>'+distance+'</strong></span>'+
        '<span class="meter" style="display:block"><i style="width:'+Math.min(100,x/r.course.length*100)+'%"></i></span>'+
        '<span class="row2"><span>'+(finish||over?'':'#'+(position+1)+' · ')+esc(skill)+'</span><span class="energy '+(duration?'active':boost?'used':'')+'">ϟ '+energy+'</span></span></button>';
    }).join(""));
    const steps=r.course.stages;
    const passed=r.events.filter(e=>e.kind==="clear"&&e.lane===focus&&e.tick<=ms).length;
    const lead=Math.max(0,Math.min(rows[0].x,r.course.length)-Math.min(rows[1].x,r.course.length));
    $("courseStrip").hidden=over||rows.length>4||!steps[passed];
    if(!$("courseStrip").hidden){
      put("courseStrip",'<div class="key"><b>'+t("following")+' '+(focus+1)+'</b><span>'+t("lead")+' '+lead.toFixed(2)+' m</span></div>'+
        '<div class="dots">'+steps.map((s,j)=>'<i class="'+(j<passed?'past':j===passed?'here':'')+'"></i>').join("")+'</div>'+
        '<div class="key"><strong>'+(passed+1)+' / '+steps.length+' · '+esc(t(steps[passed].kind))+'</strong><span>'+t("hint")+'</span></div>');
    }
    const last=r.events.findLast(e=>e.tick<=ms&&e.kind!=="clear"&&e.kind!=="start"&&e.tick>0);
    const info=last?'<b>'+secs(last.tick)+' s</b>'+eventText(last):'<b>'+esc(title(r.course))+'</b>'+t("course_"+r.course.key);
    put("lastEvent",info);
    $("rankLabel").textContent=over?t("result"):t("ranking");
    $("victory").hidden=!over;
    const next=cups.get(section)?.heats[records.length];
    $("nextRace").hidden=!over||!next||idx!==records.length-1;
    if(next)$("nextRace").textContent=t("nextRace")+" · "+title(config.courses.find(c=>c.key===next.course))+" →";
    if(over){
      const first=rows.filter(p=>p.rank===1), names=first.map(p=>short(r.names[p.i])).join(" / ");
      const gap=first.length===1&&rows[1]?.finish?" · "+t("gap")+" "+secs(rows[1].tick-first[0].tick)+" s":"";
      put("victory",first.length?'<strong>'+esc(names)+'</strong>'+(first.length>1?t("together"):t("first"))+" · "+secs(first[0].tick)+" s"+gap:t("unavailable"));
    }
  }
  function entries(){
    const events=publicEvents();
    if(markersAt!==events.length){
      $("markers").innerHTML=events.filter(e=>e.tick&&e.kind!=="miss").map(e=>'<i style="left:'+100*e.tick/duration()+'%"></i>').join("");
      markersAt=events.length;
    }
    $("chapters").innerHTML=groups.map(k=>button(t(k),k,group===k)).join("");
    const visible=events.filter(e=>group==="all"||({duel:["pass","boost"],touch:["open","press","unlock","hand","contact","reset","grip","dock","wrong"],line:["finish","dnf"]}[group].includes(e.kind)));
    $("log").innerHTML=visible.map(e=>'<button data-tick="'+Number(e.tick)+'" data-kind="'+esc(e.kind)+'" data-lane="'+esc(e.lane??"")+'"><time>'+secs(e.tick)+' s</time><i style="--paint:'+laneColor(e.lane)+'"></i><span>'+eventText(e)+'</span><b>↗</b></button>').join("")||'<p class="dim">'+t("noEvents")+'</p>';
  }
  function detail(){
    const rows=r.decisions.filter(d=>d.lane===focus);
    const i=rows.findLastIndex(d=>d.tick<=ms),key=focus+"/"+i+"/"+rows.length;
    if(detailKey===key)return;
    detailKey=key;
    if(i<0){$("detail").textContent=t("notyet");return;}
    const row=rows[i],v=row.view;
    const wasOpen=$("detail").querySelector("details")?.open;
    const metric=(name,num,unit)=>'<span>'+t(name)+'<b>'+Number(num).toFixed(2)+' '+unit+'</b></span>';
    const status=row.status==="ok"?action(row.command):t("miss");
    const data=row;
    const timing=row.ms?Math.round(row.ms)+" ms":t("local");
    $("detail").innerHTML='<div class="head"><button data-seek="'+Number(rows[i-1]?.tick??0)+'" aria-label="'+t("previous")+'" '+(i?"":"disabled")+'>‹</button><strong>'+secs(row.tick)+' s</strong><button data-seek="'+Number(rows[i+1]?.tick??ms)+'" aria-label="'+t("next")+'" '+(i+1<rows.length?"":"disabled")+'>›</button><small>'+esc(timing)+'</small></div>'+
      '<div class="facts">'+metric("remain",v.remaining,"m")+metric("speed",v.vx,"m/s")+metric("dx",row.dx,"m")+'</div>'+
      '<p><b>'+esc(t(v.stage))+'</b> → '+esc(status)+'</p><p class="dim">'+esc(row.version||short(r.names[focus]))+" · "+esc(row.status)+'</p>'+
      '<details '+(wasOpen?"open":"")+'><summary>'+t("inputs")+'</summary><pre>'+esc(JSON.stringify(data,null,2))+'</pre></details>';
  }
  function standings(heats){
    return heats[0].names.map(name=>{
      let points=0,wins=0,finishes=0;
      for(const heat of heats){
        const row=heat.results[heat.names.indexOf(name)];
        if(row.rank===null)continue;
        wins+=Number(row.rank===1); finishes++;
        for(const o of heat.results)if(row.lane!==o.lane)points+=o.tick===row.tick?.5:Number(o.tick===null||o.tick>row.tick);
      }
      return {name,points,wins,finishes};
    }).sort((a,b)=>b.points-a.points||b.finishes-a.finishes||b.wins-a.wins);
  }
  function cup(){
    const same=!live()&&records.length>1&&records.every(h=>[...h.names].sort().join() === [...records[0].names].sort().join());
    $("cup").hidden=!same;
    if(!same)return;
    const table=standings(records);
    const columns=["entrant","points","wins","end","count"].map(k=>'<th>'+t(k)+'</th>').join("")+
      records.map((h,i)=>'<th>'+(i+1)+' · '+esc(title(h.course))+'</th>').join("");
    const body=table.map(x=>{
      const main=[short(x.name),x.points,x.wins,x.finishes,records.length].map(v=>'<td>'+esc(v)+'</td>').join("");
      const times=records.map((h,i)=>{
        const lane=h.names.indexOf(x.name), result=h.results[lane];
        const label=result.tick===null?"DNF":secs(result.tick)+" s";
        return '<td><button class="timeCell '+(result.rank===1?'best':'')+'" data-match="'+i+'" data-lane="'+lane+'">'+label+'</button></td>';
      }).join("");
      return '<tr>'+main+times+'</tr>';
    }).join("");
    $("cup").innerHTML='<h2>'+t("score")+'</h2><p class="dim">'+t("scoreRule")+" "+t("photo")+'</p><table><tr>'+columns+'</tr>'+body+'</table>';
  }
  function icon(){
    $("play").innerHTML='<svg viewBox="0 0 20 20" fill="currentColor"><path d="'+(playing?'M4 3h4v14H4zM12 3h4v14h-4z':'M5 2l13 8-13 8z')+'"/></svg>';
    $("play").setAttribute("aria-label",t(playing?"pause":"play"));
    $("play").title=t(playing?"pause":"play");
  }
  function setNotice(text,end=false){
    $("notice").hidden=!text;
    $("notice").classList.toggle("end",end);
    $("notice").textContent=text;
  }
  function draw(force=false){
    if(!r)return;
    const frame=Stadium.frameAt(r,ms);
    viewer.show(frame,ms,mode,focus,short);
    $("stopwatch").innerHTML=secs(ms)+'<small> s</small>';
    $("scrub").max=duration();
    $("scrub").value=Math.round(ms);
    $("scrub").style.setProperty("--progress",(100*ms/duration())+"%");
    $("time").textContent=(ms/1000).toFixed(1)+" / "+(duration()/1000).toFixed(1)+" s";
    const end=ms>=r.tick&&!live();
    const lead=r.results.filter(row=>row.rank===1);
    if(notice)setNotice(t(notice));
    else if(end)setNotice(lead.length?(lead.length===1?t("first"):t("together"))+" · "+lead.map(x=>short(r.names[x.lane])).join(" / "):t("unavailable"),true);
    else if(live()&&ms>=r.tick&&!turn&&!countdown)setNotice(t("wait"));
    else setNotice("");
    $("flag").hidden=!countdown;
    $("flag").textContent=countdown>350?Math.ceil((countdown-350)/680):"GO!";
    if(force||end||Math.abs(ms-boardAt)>90){
      boardAt=ms;updateBoard(frame);detail();
      const logs=$("log").children;
      let highlight=-1;
      for(let j=0;j<logs.length;j++)if(Number(logs[j].dataset.tick)<=ms)highlight=j;
      for(let j=0;j<logs.length;j++)logs[j].classList.toggle("on",j===highlight);
    }
  }
  function stop(){
    cancelAnimationFrame(raf);raf=0;playing=false;icon();
  }
  function loop(now) {
    raf=0;
    if(!playing)return;
    const dt=Math.max(0,Math.min(250,now-lastTime));lastTime=now;
    if(countdown)countdown=Math.max(0,countdown-dt);
    else ms=Math.min(r.tick,ms+dt*parseFloat($("speed").value));
    if(ms>=r.tick&&!countdown){
      if(turn){stop();showTurn();}
      else if(!live())stop();
      draw(true);return;
    }
    draw();raf=requestAnimationFrame(loop);
  }
  function start(){
    if(!r)return;
    if(ms>=r.tick&&!live()){ms=0;counted=false;}
    if(!counted&&!ms&&!mediaReduced)countdown=2390;
    counted=true;playing=true;icon();lastTime=performance.now();
    if(!raf)raf=requestAnimationFrame(loop);
  }
  function seek(value){
    stop();countdown=0;counted=value>0;
    ms=Math.max(0,Math.min(value,r.tick));draw(true);showTurn();
  }
  function load(heat,index){
    stop();r=heat;idx=index;ms=0;countdown=0;counted=false;focus=0;mode="tv";group="all";notice="";turn=null;
    $("log").scrollTop=0;$("board").scrollTop=0;
    viewer.load(r);localized();
  }
  function addMine(heat,key="mine"){
    section=key;records=series[key];
    records.push(heat);idx=records.length-1;
  }
  function abandon(){
    if(!socket)return true;
    if(!confirm(t("confirm")))return false;
    const old=socket;socket=null;old.close();turn=null;stop();
    return true;
  }
  function rules(){
    openDialog('<h2>'+t("guide")+'</h2><p>'+t("rule1")+'</p><h3>'+t("toolkit")+'</h3><p>'+t("rule2")+'</p><p>'+t("rule3")+'</p><h3>'+t("judging")+'</h3><p>'+t("rule4")+'</p><div class="modalActions"><button class="outline" id="pickFile">'+t("load")+'</button></div>');
    $("pickFile").onclick=()=>{$("modal").close();$("file").click();};
  }
  function comparison(){
    stop();
    const classic=standings(series.league), advanced=standings(series.hard);
    const card=(heats,key)=>{
      const finish=heats.flatMap(h=>h.results).filter(x=>x.rank).length;
      const resets=heats.flatMap(h=>h.events).filter(e=>e.kind==="reset").length;
      return '<div><b>'+t(key)+'</b><strong>'+finish+' / 50</strong>'+t("finished")+' · '+t("resetCount")+' '+resets+'</div>';
    };
    const rows=advanced.map((now,i)=>{
      const before=classic.find(x=>x.name===now.name),delta=now.points-before.points;
      return '<tr><th>'+esc(short(now.name))+'</th><td>'+before.points+'</td><td><b>'+now.points+'</b></td>'+
        '<td class="'+(delta>0?'gain':'drop')+'">'+(delta>0?'+':'')+delta+'</td><td>'+before.finishes+' → '+now.finishes+'</td></tr>';
    }).join("");
    openDialog('<h2>'+t("compareCups")+'</h2><p>'+t("cupIntro")+'</p><div class="compareCards">'+
      card(series.league,"classic")+card(series.hard,"expert")+'</div><div class="tableWrap"><table><tr>'+
      ["entrant","classic","expert","cupDelta","finished"].map(k=>'<th>'+t(k)+'</th>').join("")+'</tr>'+
      rows+'</table></div><p>'+t("scoreRule")+'</p>',true);
  }
  function finishReview(){
    stop();
    const first=r.results.filter(x=>x.tick!=null).sort((a,b)=>a.tick-b.tick);
    if(!first.length||!r.line?.length)return;
    const center=r.line.findIndex(f=>f[0]===first[0].tick);
    if(center<0)return;
    let a=center,z=center;
    while(a>0&&center-a<25&&r.line[a][0]-r.line[a-1][0]===r.step_ms)a--;
    while(z<r.line.length-1&&z-center<35&&r.line[z+1][0]-r.line[z][0]===r.step_ms)z++;
    const gap=first[1]?first[1].tick-first[0].tick:null;
    const span=gap!==null&&gap<=r.step_ms?2.5:40;
    const summary=gap===null?"":gap===0?t("photoTie"):t("photoDiff")+" "+gap+" ms";
    let checks="";
    if(r.lane_checks&&first.length>1){
      const pair=first.slice(0,2);
      const sets={direct:{ticks:r.results.map(x=>x.tick)},...r.lane_checks};
      const cells=["direct","pair","reverse"].map(k=>{
        const data=sets[k];
        const scores=data?.ticks?pair.map(x=>{
          const value=data.ticks[x.lane];
          return "<td>"+(value==null?"DNF":secs(value)+" s")+"</td>";
        }).join(""):'<td colspan="2">'+t("different")+'</td>';
        return '<tr><td>'+t(k)+'</td>'+scores+'</tr>';
      }).join("");
      checks='<h3>'+t("checkLanes")+'</h3><div class="tableWrap"><table><tr><th></th>'+
        pair.map(x=>'<th>'+esc(short(r.names[x.lane]))+'</th>').join("")+'</tr>'+cells+'</table></div><p>'+t("replayOnly")+'</p>';
    }
    openDialog('<h2>'+t("photoFinish")+' · '+esc(title(r.course))+'</h2><p>'+t("photoExplain")+'</p>'+
      '<div class="judge"><div><b id="lineTime"></b><span>'+summary+'</span></div><section id="lineRows"></section>'+
      '<small>'+t("scale")+' ±'+span+' mm · '+t("clamped")+'</small></div>'+
      '<input id="photoRange" aria-label="'+t("at")+'" type="range" value="'+center+'" min="'+a+'" max="'+z+'" step="1">'+
      '<div class="modalActions"><button class="outline" id="early">'+t("earlier")+'</button><button class="solid" id="cross">'+t("finish")+
      '</button><button class="outline" id="late">'+t("later")+'</button></div><p>'+t("photoTick")+" "+Number(r.step_ms)+" ms. "+
      (r.line_source==="resimulated"?t("photoSource"):"")+'</p>'+checks,true);
    const range=$("photoRange");
    const show=index=>{
      range.value=Math.max(a,Math.min(z,index));
      const step=r.line[+range.value];
      $("lineTime").textContent=secs(step[0])+" s";
      $("early").disabled=+range.value===a;$("late").disabled=+range.value===z;
      $("lineRows").innerHTML=first.slice(0,4).map(row=>{
        const mm=step[row.lane+1],pct=Math.min(98,Math.max(2,50+48*mm/span));
        return '<div class="ruling" style="--paint:'+laneColor(row.lane)+'"><span>'+esc(short(r.names[row.lane]))+
          '</span><i><em style="left:'+pct+'%"></em></i><strong>'+(mm>0?'+':'')+mm.toFixed(Math.abs(mm)<10?3:1)+' mm</strong><small class="'+
          (mm>=0?'across':'')+'">'+t(mm>=0?"crossed":"approach")+'</small></div>';
      }).join("");
    };
    range.oninput=()=>show(+range.value);
    $("early").onclick=()=>show(+range.value-1);$("late").onclick=()=>show(+range.value+1);
    $("cross").onclick=()=>show(center);show(center);
  }
  function openDialog(html,wide=false){
    $("inner").oninput=null;
    $("modal").classList.toggle("wide",wide);
    $("inner").innerHTML=html;
    if(!$("modal").open)$("modal").showModal();
  }
  function setup(){
    if(socket){if(abandon())load(records[0],0);return;}
    if(!config){
      openDialog('<h2>'+t("setup")+'</h2><p>'+t("offline")+'</p><code>./studio games serve</code><code>./studio games serve --online</code><p>'+t("cost")+'</p><div class="modalActions"><button class="outline" id="pickFile">'+t("load")+'</button><a class="solid" href="http://127.0.0.1:7880/games/">'+t("openlocal")+'</a></div>');
      $("pickFile").onclick=()=>{$("modal").close();$("file").click();};return;
    }
    const picks=(set,checked)=>'<div class="picks">'+set.map(n=>'<label title="'+esc(n)+'"><input type="checkbox" value="'+esc(n)+'" '+(checked.includes(n)?"checked":"")+'><span>'+esc(short(n))+'</span></label>').join("")+'</div>';
    const defaults=config.models.length?config.models.slice(0,Math.min(3,config.models.length)):["human","pilot","scout"];
    openDialog('<h2>'+t("setup")+'</h2><div class="fields"><label>'+t("track")+'<select id="course">'+config.courses.map(c=>opt(c.key,title(c))).join("")+'</select></label><label>'+t("robot")+'<select id="robot"></select></label><label>'+t("seed")+'<input id="seed" type="number" min="0" max="999999" value="'+(Math.floor(Math.random()*900)+1)+'"></label></div><p id="intro"></p>'+
      '<fieldset><legend>'+t("local")+'</legend>'+picks(["human",...config.bots],defaults)+'</fieldset>'+
      (config.models.length?'<fieldset><legend>API · '+t("models")+' <button class="link" id="allModels">'+t("all")+'</button></legend>'+picks(config.models,defaults)+'</fieldset><p>'+t("cost")+'</p>':'<p>'+t("off")+'</p>')+
      '<div class="modalActions"><span id="statusText"></span><button class="solid" id="go">'+t("begin")+'</button></div>');
    const field=()=>Array.from($("inner").querySelectorAll("input[type=checkbox]:checked"),el=>el.value);
    function valid(){
      const n=field().length;
      $("statusText").textContent=t("choose")+" · "+n;
      $("go").disabled=n<2||n>config.max_lanes||!$("seed").checkValidity()||!$("seed").value;
    }
    $("course").insertAdjacentHTML("beforeend",opt("classic",t("classic"))+opt("hard",t("expert"))+opt("all",t("decathlon")));
    $("course").value=r.course.key;
    $("course").onchange=()=>{
      if(config.series[$("course").value]){
        $("robot").innerHTML=opt("auto","Go2 + G1");
        $("intro").textContent=t("tourRules");
        return;
      }
      const c=config.courses.find(c=>c.key===$("course").value)||config.courses[0];
      $("robot").innerHTML=c.robots.map(n=>opt(n,n.toUpperCase())).join("");
      $("intro").textContent=t("course_"+c.key);
    };
    $("course").onchange();
    if(r.course.robots.includes(r.robot))$("robot").value=r.robot;
    $("inner").oninput=valid;
    if($("allModels"))$("allModels").onclick=()=>{
      $("inner").querySelectorAll('input[type=checkbox]').forEach(el=>el.checked=config.models.includes(el.value));valid();
    };
    valid();
    $("go").onclick=()=>{
      $("modal").close();
      const names=field(),seed=Number($("seed").value);
      if(config.series[$("course").value]){
        const id=cups.size+1,key="cup"+id;
        const heats=config.courses.filter(c=>config.series[$("course").value].includes(c.key))
          .map(c=>({names,course:c.key,robot:c.robots[0],seed}));
        series[key]=[];cups.set(key,{id,heats});
        connect(heats[0],key);
      }else connect({names,course:$("course").value,robot:$("robot").value,seed});
    };
  }
  function showTurn(){
    $("turn").hidden=!turn||ms<turn.tick||!!countdown;
    if($("turn").hidden)return;
    const v=turn.view;
    const detail=v.stage==="code"&&!v.unlocked?t("order")+" · "+t(v.order==="LR"?"left_first":"right_first"):
      v.stage==="cargo"?t("cargo")+" · "+v.cart_m+" / "+v.goal_m+" m":
      v.stage==="bridge"?t("moving")+" · "+t(v.moving)+" · "+t("wind")+" "+v.wind_N+" N":
      v.tip_y!==undefined?t(v.stage)+" Y "+v.tip_y+" m · "+v.tip_v+" m/s · "+v.period+" s":
      v.stage==="wave"?"Y "+v.bar_y+" m · "+(Words.en?"Lateral":"横移")+" "+v.bar_v+" m/s · "+(Words.en?"Period ":"周期 ")+v.period+" s":
      v.stage==="fork"?t("left")+" "+v.left_width+" m · "+t("right")+" "+v.right_width+" m":
      v.stage==="gate"?(v.open?t("openTime")+" "+v.open_s+" s":t("still")):
      v.unlocked?t("noMotion"):t("course_"+r.course.key);
    $("turn").innerHTML='<h3>'+t("turn")+' · '+t(v.stage)+' · '+t("remain")+" "+v.remaining+' m</h3><p>'+esc(detail)+'</p><div class="turnOptions">'+turn.choices.map((a,i)=>'<button data-pick="'+i+'" class="'+(a.includes("+")?"burst":"")+'">'+esc(action(a))+'</button>').join("")+'</div>';
  }
  function connect(spec,key="mine"){
    stop();notice="pending";draw(true);
    const url=(location.protocol==="https:"?"wss://":"ws://")+location.host+"/games/race";
    const ws=socket=new WebSocket(url);
    ws.onopen=()=>ws.send(JSON.stringify(spec));
    ws.onmessage=e=>{
      if(ws!==socket)return;
      const m=JSON.parse(e.data);
      if(m.type==="start"){
        load(m.race,-1);focus=Math.max(0,r.names.indexOf("human"));start();
      }else if(m.type==="turn"){
        turn=m;if(ms>=m.tick&&!countdown){stop();showTurn();draw(true);}
      }else if(m.type==="round"){
        for(const key of ["frames","events","decisions","line"])r[key].push(...m[key]);
        r.tick=m.tick;r.results=m.results;detailKey="";
        if(m.done){
          socket=null;addMine(r,key);localized();
        }else entries();
        if(playing&&!raf)start();
        draw(true);
      }else if(m.type==="error"){notice="error";draw(true);}
    };
    ws.onclose=()=>{
      if(ws!==socket)return;
      socket=null;turn=null;stop();notice=notice==="error"?"error":"disconnected";localized();
    };
  }
  async function unpack(data){
    const bytes=Uint8Array.from(atob(data),c=>c.charCodeAt(0));
    const stream=new Blob([bytes]).stream().pipeThrough(new DecompressionStream("gzip"));
    return JSON.parse(await new Response(stream).text());
  }
  $("play").onclick=()=>playing?stop():start();
  $("restart").onclick=()=>{seek(0);start();};
  $("scrub").oninput=()=>seek(Number($("scrub").value));
  $("speed").onchange=()=>{if(!playing&&ms<r.tick)start();};
  $("jump").onclick=()=>seek(publicEvents().find(e=>e.tick>ms+1)?.tick??r.tick);
  $("lang").onclick=()=>{Words.toggle();localized();};
  $("setup").onclick=setup;$("guide").onclick=rules;
  $("compareCups").onclick=comparison;$("finishReview").onclick=finishReview;
  $("nextRace").onclick=()=>{
    const next=cups.get(section)?.heats[records.length];
    if(next&&!live())connect(next,section);
  };
  $("series").onchange=()=>{
    const key=$("series").value;
    if(!series[key]?.length||!abandon())return;
    section=key;records=series[key];
    const selected=Math.max(0,records.findIndex(h=>h.course.key===r.course.key));
    load(records[selected],selected);
  };
  $("heat").onchange=()=>{const i=+$("heat").value;load(records[i],i);};
  $("tracks").onclick=e=>{const b=e.target.closest("[data-index]");if(b&&abandon())load(records[+b.dataset.index],+b.dataset.index);};
  $("cameras").onclick=e=>{const b=e.target.closest("button");if(b){mode=b.dataset.value;cameras();draw(true);}};
  $("board").onclick=e=>{const b=e.target.closest("[data-lane]");if(b)focusOn(+b.dataset.lane,true);};
  $("cup").onclick=e=>{
    const b=e.target.closest("[data-match]");if(!b)return;
    const index=+b.dataset.match, lane=+b.dataset.lane;
    load(records[index],index);
    focusOn(lane,true);
    seek((r.results[lane].tick??r.tick)-2000);
    $("stage").scrollIntoView({block:"center"});
    start();
  };
  $("driver").onchange=()=>focusOn(+$("driver").value,false);
  $("chapters").onclick=e=>{const b=e.target.closest("button");if(b){group=b.dataset.value;entries();draw(true);}};
  $("log").onclick=e=>{
    const b=e.target.closest("[data-tick]");if(!b)return;
    if(b.dataset.lane!==""){focus=+b.dataset.lane;$("driver").value=focus;}
    mode=["hand","grip","dock","wrong"].includes(b.dataset.kind)?"hand":"tv";cameras();seek(+b.dataset.tick);
  };
  $("detail").onclick=e=>{const b=e.target.closest("[data-seek]");if(b)seek(+b.dataset.seek);};
  $("turn").onclick=e=>{
    const b=e.target.closest("[data-pick]");
    if(!b||!socket||!turn)return;
    socket.send(JSON.stringify({pick:+b.dataset.pick}));turn=null;showTurn();start();draw(true);
  };
  $("full").onclick=()=>document.fullscreenElement?document.exitFullscreen():document.querySelector(".theater").requestFullscreen?.();
  $("download").onclick=()=>{
    const link=document.createElement("a");
    link.href=URL.createObjectURL(new Blob([JSON.stringify(r)],{type:"application/json"}));
    link.download="model-rush-"+r.course.key+"-"+r.seed+".json";link.click();setTimeout(()=>URL.revokeObjectURL(link.href),1500);
  };
  $("load").onclick=()=>$("file").click();
  $("file").onchange=async e=>{
    const file=e.target.files[0];if(!file)return;
    try{
      const h=JSON.parse(await file.text());
      if(h.format!=="easyembodied.race.v1"||!h.frames?.length||!h.rig?.length||!h.names?.length||
          h.names.length<2||!h.names.every(n=>typeof n==="string")||!["go2","g1"].includes(h.robot)||
          h.step_ms!==(h.robot==="go2"?5:2)||
          !h.events.every(e=>Number.isInteger(e.tick)&&typeof e.kind==="string")||
          !h.decisions.every(d=>Number.isInteger(d.tick)&&typeof d.command==="string"&&d.view)||
          !h.frames.every(f=>f.length===h.names.length+2&&Number.isInteger(f[0]))||
          !t("course_"+h.course.key)||t("course_"+h.course.key)==="course_"+h.course.key||
          h.names.length>12||h.results.length!==h.names.length||!h.tick)throw Error();
      if(abandon()){addMine(h);load(h,idx);}
    }catch{openDialog('<p>'+t("invalid")+'</p>');}
    e.target.value="";
  };
  window.addEventListener("keydown",e=>{
    if(!r||$("modal").open||/INPUT|SELECT|TEXTAREA/.test(e.target.tagName)||e.metaKey||e.ctrlKey||e.altKey)return;
    if(e.code==="Space"&&e.target.tagName!=="BUTTON")$("play").click();
    else if(e.key==="ArrowRight"||e.key==="ArrowLeft")seek(ms+(e.key==="ArrowLeft"?-2000:2000));
    else if(/^[1-4]$/.test(e.key)){mode=modes[+e.key-1];cameras();draw(true);}
    else return;
    e.preventDefault();
  });
  new ResizeObserver(()=>{
    if(!r)return;
    const tab=$("tracks").querySelector(".on");
    if(tab)$("tracks").scrollLeft=tab.offsetLeft-$("tracks").offsetLeft-30;
    draw(true);
  }).observe($("stage"));
  async function boot(){
    localized();
    if(/^https?:$/.test(location.protocol)){
      fetch("/games/config").then(res=>res.ok?res.json():null).then(v=>{if(v?.courses)config=v;}).catch(()=>{});
    }
    await Robots.ready;
    [series.featured,series.league,series.hard]=await Promise.all([window.RACE_CLIPS,window.RACE_LEAGUE||[],window.RACE_HARD||[]].map(list=>Promise.all(list.map(unpack))));
    const preferred=new URLSearchParams(location.search).get("series");
    if(preferred&&Object.hasOwn(series,preferred)&&series[preferred].length)section=preferred;
    else if(series.hard.length)section="hard";
    records=series[section];
    const requested=new URLSearchParams(location.search).get("course");
    let index=records.findIndex(h=>h.course.key===(requested||(section==="hard"?"summit":"final")));
    if(index<0)index=0;
    load(records[index],index);
  }
  boot().catch(e=>{console.error(e);setNotice(t("invalid"));});
})();
