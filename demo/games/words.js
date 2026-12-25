/* Bilingual broadcast text and public action names. */
"use strict";
const Words = (() => {
  let en=new URLSearchParams(location.search).get("lang")==="en";
  const labels={
    games:["游戏","Games"],title:["男模女模向前冲","Model Rush"],guide:["比赛规则","Rules"],
    credit:["作者 ZZH","By ZZH"],setup:["新建比赛","New race"],load:["导入回放","Load replay"],
    jump:["下一事件","Next event"],ranking:["赛道排名","Track positions"],recap:["关键时刻","Race highlights"],
    choice:["指令回看","Robot decisions"],download:["保存回放","Save replay"],tv:["转播","Race"],
    chase:["跟随","Follow"],hand:["近景","Close"],map:["全场","Map"],play:["播放","Play"],
    pause:["暂停","Pause"],end:["完赛","Finished"],start:["同帧发车","Synchronized start"],
    saved:["仿真实录","Recorded"],live:["现场仿真","Live"],models:["个模型","models"],lanes:["名选手","racers"],
    featured:["精选对局","Featured"],league:["经典十模联赛","Classic cup"],mine:["我的比赛","My races"],
    hard:["进阶十模联赛","Expert cup"],classic:["经典五场","Classic five"],expert:["进阶五场","Expert five"],decathlon:["十场全能赛","All ten"],
    rotor:["旋转扫杆","Rotor"],pendulum:["摆锤","Pendulum"],bridge:["风桥","Crossing"],
    cargo:["推车入坞","Freight"],code:["顺序双键","Button order"],
    grip:["触到推杆","Bar contact"],dock:["双手推车到位","Cart docked"],wrong:["按键顺序错误","Wrong order"],
    rush_left:["抢左侧","Rush left"],rush_right:["抢右侧","Rush right"],
    left_first:["先左后右","Left then right"],right_first:["先右后左","Right then left"],
    haul_left:["推车后左绕","Push, exit left"],haul_right:["推车后右绕","Push, exit right"],
    order:["指示灯顺序","Lamp order"],moving:["横移桥","Sliding board"],wind:["横风","Wind"],
    compareCups:["联赛对比","Compare cups"],photoFinish:["终点判读","Finish judge"],
    cupIntro:["同一批模型，种子 102。每组五场，每台限时 60 秒。","Same entrants, seed 102, five heats per cup. Each race has a 60-second limit."],
    cupDelta:["分差","Change"],finished:["完赛数","Finishes"],resetCount:["复位","Resets"],
    photoExplain:["以躯干根节点为准。负数表示还差多远，正数表示已越过终点。","Signed distance of the torso root. Negative means short of the line, positive means across."],
    photoSource:["用原始指令复算，已核对全部回放帧和裁判记录。","Re-simulated with the original commands and checked against every replay frame and finish tick."],
    scale:["显示范围","Range"],clamped:["超出范围的标记贴边显示","Markers beyond this range stay at the edge"],
    photoTick:["物理步长","Physics step"],photoTie:["同一步过线","Same physics step"],photoDiff:["前两名相差","Winning margin"],
    earlier:["上一物理步","Previous tick"],later:["下一物理步","Next tick"],crossed:["已过线","Across"],approach:["未过线","Approaching"],
    checkLanes:["换道复核","Lane check"],direct:["正式成绩","Official"],pair:["互换前两名","Swap top two"],reverse:["全部逆排","Reverse lanes"],
    replayOnly:["保持每个模型原先选择的动作，只换赛道。复算不计分，模型没有重新作答。","The same commands run in different lanes. These offline checks use no new decisions and do not count for points."],
    different:["指令不再适用","Command no longer available"],
    intro:["看起跑","Grid"],modelTags:["选手名牌","Racer names"],gapModel:["落后","Behind"],
    tour:["联赛","Cup"],nextRace:["下一场","Next race"],
    tourRules:["每组前两场 Go2，后三场 G1。每场结束后点「下一场」，沿用同一批选手。","Each set has two Go2 heats and three G1 heats. Choose Next race after a finish to keep the field together."],
    following:["关注选手","Tracking"],lead:["领先距离","Lead"],mapNote:["拖动旋转视角，双击复位","Drag to orbit, double-click to reset"],
    sideInfo:["赛道信息","Course info"],openTime:["放行剩余","Open for"],still:["等待开门","Closed"],
    hint:["点选手切换到近景","Select a racer for a close-up"],noMotion:["闸门已解锁","Unlocked"],
    scoreRule:["每超过一名对手得 1 分，同步过线各得 0.5 分，未完赛得 0 分。","One point per opponent beaten, half for a tie. Non-finishers get zero."],
    photo:["点成绩回看最后两秒。","Select a time to replay the last two seconds."],
    local:["本地策略","Local policies"],human:["我来指挥","You"],pilot:["领航员","Pilot"],scout:["侦察员","Scout"],
    rival:["追击手","Rival"],surfer:["冲浪手","Surfer"],boost:["冲刺","Boost"],spent:["已用","Spent"],
    left:["走左侧","Left gap"],right:["走右侧","Right gap"],push_left:["左手按键","Left button"],
    push_right:["右手按键","Right button"],tip_left:["推左拨杆","Left lever"],tip_right:["推右拨杆","Right lever"],
    both:["双手同按","Both hands"],sequence:["先左后右","Left then right"],press:["绕行踩板","Step on pad"],
    draft:["直行借门","Use gate"],finish:["冲线","Run through"],hold:["等待","Wait"],
    gate:["联动闸门","Shared gate"],wave:["横移挡板","Sweeper"],button:["触灯开门","Button gate"],
    fork:["岔路岛","Split path"],lever:["旋转拨杆","Lever lock"],dual:["双手解锁","Two-hand lock"],
    wait:["等待同轮指令，仿真已暂停","Waiting for decisions · clock paused"],pending:["正在组装赛道…","Setting up the track…"],
    error:["比赛启动失败，请检查仿真环境。","Race setup failed. Check the simulation environment."],
    invalid:["无法识别这份比赛记录。","This file is not a race recording."],
    disconnected:["连接中断，已保留当前进度。","Connection closed. Recorded progress is available."],
    all:["全部","All"],duel:["超越与冲刺","Overtakes & boost"],touch:["机关","Mechanisms"],line:["终点","Finish"],
    at:["赛时","Race time"],dx:["本轮推进","Progress"],remain:["距终点","To finish"],speed:["前进速度","Velocity"],
    inputs:["观测、可选工具和执行结果","Sensors, tools and execution"],track:["赛道","Course"],robot:["机型","Robot"],
    seed:["种子","Seed"],pick:["选择选手","Racers"],begin:["发车","Start race"],stop:["结束本局","End heat"],
    again:["重播","Replay"],turn:["轮到你了","Your turn"],result:["最终名次","Final results"],
    score:["积分榜","Cup standings"],count:["出发","Races"],points:["积分","Points"],wins:["第一","Wins"],entrant:["选手","Racer"],
    recorded:["看实录","Watch a recording"],together:["并列","Tie"],unavailable:["未完赛","DNF"],first:["率先冲线","Wins"],
    reset:["落水复位","Reset"],open:["联动门开启","Shared gate open"],unlock:["闸门升起","Shutter lifts"],
    contact:["撞到障碍","Contact"],miss:["本轮指令失效，停一轮","Missed decision · hold"],dnf:["限时内未完赛","Did not finish"],
    handLeft:["左手","Left hand"],handRight:["右手","Right hand"],shift:["进入下一关","Checkpoint"],
    previous:["上次决策","Previous decision"],next:["下次决策","Next decision"],notyet:["等待首轮指令","Waiting for the first decision"],
    course_surf:["观察横移挡板的节奏。末关任一台踩实踏板，所有道的门都会开。","Time the moving barriers. At the last gate, one racer can open every lane by stepping on a pad."],
    course_canyon:["连续三次选路。窄道离你更近时，多走一段宽道还值得吗？","Three split paths. Is the wider opening worth crossing the deck?"],
    course_signal:["用对应的手按下左键或右键。穿过横移挡板后，还要再开一道门。","Press the left or right button with the matching hand. Dodge a sweeper before the next button."],
    course_locks:["绕过岔路岛，伸手推转拨杆。最后自己踩踏板，还是等对手开门？","Pick a gap and tip a lever. At the shared gate, step on a pad or count on another racer."],
    course_final:["横移挡板、岔路、双手按键、联动闸门。双手可以同时按，也可以先左后右。","Dodge, pick a gap, press both buttons, then clear the shared gate. Use both hands together or in sequence."],
    course_skyway:["三段悬空桥。青色宽桥固定，橙色窄桥横移。看风向选路，窄桥失足会掉进水里。","Cross three real gaps. The narrow orange plank moves, the wider blue one stays still. Watch the crosswind."],
    course_vortex:["两根反向扫杆夹着重摆。等空档更稳，抢过更快。末关开门只保持 3.4 秒。","Two counter-rotating arms flank a pendulum. Wait for a gap or rush past. The shared gate holds for 3.4 seconds."],
    course_cipher:["按灯条数量排序，一条先按、两条后按。中间躲摆锤，门与门的顺序不同。","Press the one-bar lamp before the two-bar lamp. Dodge the pendulum and read the second lock again."],
    course_freight:["双手把轨道车推行 1.30 米，选一侧绕出。躲开旋杆，拨动开关，抢最后一扇门。","Push the trolley 1.30 m with both hands, pick an exit, clear the rotor, tip a lever and catch the shared gate."],
    course_summit:["22 米决战。躲摆锤、过断桥、按序解锁、推车出坞，再抢联动闸门。全程仍限 60 秒。","22 m in 60 seconds. Dodge, cross the gap, enter the button sequence, push the trolley and race the shared gate."],
    rule1:["同一场用同款机器人，起跑时刻相同。每 2 秒一起看赛况、选一次工具。等模型答复时，机器人和机关都暂停。","Every entrant uses the same robot. All start together and decide every 2 seconds. Robots and obstacles freeze while models answer."],
    rule2:["SLAM 用沿途地标定位和建图。VLA 按颜色指令跟踪赛标。两者共用同一套强化学习步态。每台只有一次 4 秒冲刺，指令上限从 0.60 升到 0.85 m/s。","SLAM maps landmarks. The small VLA follows colour instructions on a marker image. Both use the same learned gait. One 4-second boost raises the speed command cap from 0.60 to 0.85 m/s."],
    rule3:["G1 必须用手把按键压下至少 9 毫米，或让拨杆转过约 6.9°。联动闸门由实体踏板触发。摔倒或越界退回上一检查点，停 2 秒。","G1 must depress a button at least 9 mm or rotate the lever about 6.9° with its hand. Physical treadles open the shared gate. A fall or exit resets that racer to the last checkpoint for 2 seconds."],
    rule4:["60 秒内依次过关，躯干先过终点者胜。同一物理步过线并列。点选排行榜可跟拍，空格播放，左右键跳 2 秒，数字键 1–4 换机位。","Pass every checkpoint within 60 s. The first torso across the line wins, with ties in the same physics step. Click a racer to follow. Space plays, arrows skip 2 s, 1–4 switch cameras."],
    offline:["这里可离线观看已完成的比赛。要自己指挥或让模型重新比赛，请在配置好机器人资源的仓库根目录运行以下命令。","These recordings work offline. To take a lane or run fresh model races, start the game server in a checkout with the robot assets installed."],
    openlocal:["打开本机游戏厅","Open local arena"],cost:["选择 API 模型会发起实际请求，每台每 2 秒至多一次。","Each selected API model receives a real request every 2 simulated seconds at most."],
    off:["此服务只运行本地选手。用 games serve --online 启用已配置的模型接口。","Local entrants only. Use games serve --online to enable your configured model API."],
    toolkit:["机器人如何执行指令","Robot controls"],judging:["如何判定胜负","Scoring"],report:["单局回放","Race recording"],
    join:["同场竞赛","Simultaneous race"],confirm:["更换赛道将停止当前仿真，已发出的请求仍会完成。","Switching ends this simulation. In-flight requests will still complete."],
    choose:["选 2–12 名选手","Select 2–12 entrants"],heat:["场","Heat"],gap:["领先","Ahead by"],
    noEvents:["暂无此类事件","No events here"],reached:["通过","Cleared"],unspent:["可用","Ready"]
  };
  function t(k){ return labels[k]?.[en?1:0]??k; }
  function short(name) {
    const aliases={"openpangu-embedded-7b-v1.1":"PanGu 7B","deepseek-v4.1-flash":"DeepSeek V4.1 Flash",
      "deepseek-v4-flash":"DeepSeek V4 Flash","qwen3.8-flash-next":"Qwen3.8 Flash Next","chatbit_30b":"ChatBIT 30B","ceep-70b":"CEEP 70B"};
    return aliases[name]||name.replace(/^qwen/i,"Qwen").replace(/-(\d+)b$/i," $1B").replace(/^(pilot|scout|rival|surfer|human)$/,t(name));
  }
  function action(a){
    const [route,driver]=a.replace("+boost","").split("/");
    return t(route)+(driver?" · "+driver.toUpperCase():"")+(a.includes("+boost")?" + "+t("boost"):"");
  }
  function event(e,r) {
    const who=Number.isInteger(e.lane)?short(r.names[e.lane])+" · ":"";
    switch(e.kind){
      case "grip": return who+t(e.side?"handRight":"handLeft")+" "+t("grip");
      case "dock": return who+t("dock")+" · "+e.displacement.toFixed(2)+" m";
      case "hand": return who+t(e.side?"handRight":"handLeft")+" "+t(e.operation)+" "+e.amount+(e.unit==="deg"?"°":" mm");
      case "finish": return who+t("end")+" "+(e.tick/1000).toFixed(3)+" s";
      case "pass": return who+(en?"passes ":"反超 ")+short(r.names[e.previous]);
      case "clear": return who+t("reached")+" "+t(r.course.stages[e.stage].kind);
      case "press": return who+t("press")+" "+e.mm+" mm";
      case "boost": return who+t("boost")+" · 4 s";
      case "miss": return who+t("miss")+" ("+e.status+")";
      default:return who+t(e.kind);
    }
  }
  return {get en(){return en;},toggle(){en=!en;},t,action,event,short};
})();
