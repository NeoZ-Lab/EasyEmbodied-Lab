"""Coordinated counterfactuals. Both timelines advance by one control tick at a time."""
from __future__ import annotations
from hashlib import sha256

# Presets are deliberately paired by a concrete question; no arbitrary command interpreter.
SETS={
    "turn":("go2","normal",0,"fixed","flash","Go2 · 等时转向","忽略测距","读取测距",
            "两边都转身 1.48 秒。观察左侧被封时，采纳测距是否改变路线。"),
    "route":("g1","normal",0,"fixed","flash","G1 · 绕行按键","忽略测距","按测距选路",
             "人形沿同一路线步行，到站后还要触碰面板、按下按钮、收手并站稳。"),
    "steps":("g1","offset",0,"reach","flash","G1 · 站得太远","只重试手臂","调整站位",
             "伸手够不到面板时，再试一次和向前迈一步，结果会有何不同？"),
    "stale":("g1","far",7004,"flash","source","G1 · 测距中断","沿用上次测距","Go2 学到的复查阈值",
             "路障可能在测距中断时换侧。右边用四足数据学到的阈值决定是否多等 0.84 秒。"),
    "button":("g1","resist",0,"reach","flash","G1 · 按键卡住","只重试手臂","按接触情况判断",
              "这次手能碰到按钮。第一次按压时按钮被锁住，第二次伸手就能解决吗？"),
    "dash":("g1","relay",1,"rush","auto","双机 · 同时过闸","门开即走","按键后再走",
            "Go2 和 G1 在同一个空间。第一次升门后，Go2 是否应该等到 G1 在另一头按下开关？"),
    "signal":("g1","relay-lag",0,"sync","source","双机 · 两秒前的消息","收到信号就走","检查消息时间",
              "G1 进入闸门时发出的消息延迟了两秒。把 Go2 导航中学到的时间阈值用于拒绝陈旧消息。"),
    "handover":("g1","relay-slip",0,"auto","source","双机 · 回到踏板","等到按键","按信号接力",
                "Go2 中途离开踏板，两边都先复位。右侧允许使用及时的过门消息提前出发。"),
    "right":("g1","kitchen-right",0,"direct","clearance","G1 · 先让开把手，再扶杯","保持柜门关闭","挪开把手后转腕",
             "杯子横倒在垫子外。保住已经关好的门，会给抓杯带来什么影响？"),
    "restore":("g1","kitchen-restore",2,"door","flash","G1 · 离场前再看一眼","只检查柜门","杯子与柜门分别确认",
               "杯子已放稳，滑门也已合上。两项再次失效时，能否只修复受影响的部位？"),
    "supper":("g1","kitchen-full",0,"once","flash","G1 · 从开柜到离场","只夹一次","重夹并复查柜门",
              "两边都走过去拨开滑门。夹具失灵后能否重新拿住杯子，离开前能否发现柜门又弹开？"),
    "cups":("g1","kitchen-shift",0,"direct","flash","G1 · 杯子换位","沿用杯位","测距后再夹",
            "同一只杯子横向换了位置。左边沿用标称位置，右边执行家务预案，观察夹具是否会把杯子碰倒。"),
    "latch":("g1","kitchen-return",0,"once","flash","G1 · 柜门回弹","不再补关","离开前复查",
             "两边都量过杯位。第 704 帧，柜门沿滑轨回弹，看 G1 能否保住放好的杯子并只补关门。"),
    "pinch":("g1","kitchen-slip",0,"once","flash","G1 · 夹具卡住","照常抬手","定位后重夹",
             "第 304 帧驱动器卡住 1.8 秒。两侧从同一位置起步，比较空夹后继续执行与重新测量杯位。"),
    "dock":("g1","cart-drag",0,"scaled","auto","G1 · 推车入库","按指令速度计时","实测车速再松手",
            "第 4 秒推车阻力增大。比较预先算好的收手时间与根据车道测距估算滑行距离，看看车身能否完整停进绿色区域。"),
    "ware":("go2","hall",0,"direct","auto","Go2 · 新货箱","沿用初始地图","途中更新地图",
            "原本通畅的中路出现货箱。两侧共享出发时的布局。右侧通过前方射线发现变化，再用 A* 寻找通路。"),
    "aisle":("g1","hall",0,"direct","auto","G1 · 新货箱","沿用初始地图","途中更新地图",
             "改用人形走过同一张仓库地图。接管左右任一侧后，可以在地图上放置更多货箱。"),
    "spring":("arm","jam",0,"direct","flash","机械臂 · 抽屉回弹","只执行一次","撤手后复查",
              "两边的抽屉都被推回。比较最后的行程和成功完成的子目标。"),
    "layout":("arm","layout",800,"direct","flash","机械臂 · 家具换位","标称位置","重新定位与复查",
              "换一组家具位置，检查视觉定位与重新接触的能力。部分布局有物理遮挡。"),
    "stroke":("arm","gate-door",4603,"contact","stroke","机械臂 · 关门差一点","碰到就交还","抽屉阈值 · 按目标",
              "同样碰到门，撤手后有没有推够 173 mm？右侧使用只从抽屉训练出的行程阈值判断是否再推。"),
    "keycap":("arm","gate-switch",5603,"relative","stroke","机械臂 · 是否多按一次","抽屉阈值 · 按全程","抽屉阈值 · 按目标",
              "按键总行程是 22 mm，触发只需 13 mm。比较两种归一化方式。改成 5637，检查临界误判。"),
    "cabinet":("home","routine",0,"direct","flash","家务 · 连续两次意外","只执行一次","监测杯位和柜门",
               "托盘在夹取前滑动，撤手时柜门可能再次打开。观察会不会重做已经完成的步骤。"),
    "reopen":("home","regress",0,"direct","flash","家务 · 柜门重开","完成后直接撤手","复查已经完成的目标",
              "杯子已经放好。柜门被弹开后，是否只需要重新关一次门？"),
    "advice":("home","shift",447,"rua","flash","家务 · 一次错误建议","JEPA + Fast-RUA","JEPA 阈值复查",
              "初态 447 里 Fast-RUA 两个顺序都选择沿用旧杯位。可换成 0 比较，缺少一致缓存时自动回退。"),
    "keys":("piano","normal",0,"retry","flash","钢琴 · 漏音与重入","每次都补弹","在节拍窗口内补弹",
            "忽略窗口的迟到音也算额外按键。对比两边整首曲子的音符 F1 和重新加入时间。"),
    "octaves":("piano","spectrum",0,"anchor","flash","钢琴 · 四个八度","锁定手臂","抬手换位",
               "保持相同的十指指令计划，比较固定手位与沿键盘移手。实际起音从 88 个琴键读取，按错也计入。"),
    "tempo":("piano","crossfade",0,"retry","flash","钢琴 · 换位与漏音","延迟也追补","超过拍点就跳过",
             "两边都要演奏白键、黑键并多次抬手。收听单侧，比较追补与保护下一拍。"),
    "notes":("piano","normal",0,"direct","flash","钢琴 · 跳过与等待","漏音直接跳过","在节拍窗口内补弹",
             "短卡键与长卡键各出现一次。观察恢复时保住了哪些音。"),
}
BUTTONS={
    "arm":{"disturb":"干扰机构"},
    "home":{"tray":"滑动托盘","nudge":"碰杯子","reopen":"弹开柜门"},
    "go2":{"block_left":"封左路","block_right":"封右路","bump":"推一下"},
    "g1":{"block_left":"封左路","block_right":"封右路","bump":"推一下","lock":"卡住按钮"},
    "piano":{"lag":"延迟 80 ms","miss":"延迟 240 ms"},
}


def controls_for(key):
    if SETS[key][1].startswith("relay"):return {"release":"离开踏板","delay":"延迟通报","lock":"卡住按钮","bump":"推一下 Go2"}
    if key=="right":return {"reopen":"弹开柜门","bump":"轻推身体"}
    if key=="restore":return {"press":"碰杯底","reopen":"弹开柜门","bump":"轻推身体"}
    if key in ("cups","latch","pinch","supper"):return {"bump":"轻推身体","disturb":"卡住夹具","reopen":"弹开柜门"}
    if key in ("ware","aisle"):return {"bump":"推一下"}
    if key=="dock":return {"lock":"增加阻力","bump":"推一下 G1"}
    return BUTTONS[SETS[key][0]]


def presets(advice=True,transfer=True,strokes=True,cart=True,halls=True,kitchen=True,relay=True):
    return {key:dict(scene=k,challenge=ch,seed=seed,modes=[a,b],title=title,labels=[la,lb],
                     prompt=hint,controls=controls_for(key)) for key,(k,ch,seed,a,b,title,la,lb,hint) in SETS.items()
            if (relay or not ch.startswith("relay")) and (kitchen or key not in ("right","restore","cups","latch","pinch","supper")) and (halls or key not in ("ware","aisle")) and (cart or key!="dock") and (advice or key!="advice") and (transfer or key!="stale") and (strokes or not ch.startswith("gate-"))}


class Paired:
    """A common clock with independent physics and a frozen last frame after termination."""
    keys=frozenset()

    def __init__(self,params,factory):
        key=params.get("pair")
        if not isinstance(key,str) or key not in SETS:raise ValueError("unknown pair")
        scene,ch,default,a,b,*_=SETS[key]
        self.name=key
        self.scene=scene
        self.seed=params.get("seed",default)
        self.timelines=[]
        self.info=[]
        for policy in (a,b):
            tl,info=factory(dict(scene=scene,challenge=ch,seed=self.seed,mode=policy))
            self.timelines.append(tl)
            self.info.append(info)
        x,y=[tl.stamps[0] for tl in self.timelines]
        if x.state.tobytes()!=y.state.tobytes() or x.bias.tobytes()!=y.bias.tobytes():
            raise RuntimeError("different integration states at frame 0")
        self.initial=sha256(x.state.tobytes()+x.bias.tobytes()).hexdigest()
        self.revisions=0
        self.interventions=[]
        self.sent=[0,0]

    @property
    def world(self):return self
    @property
    def serial(self):return sum(self.sent)
    @property
    def terminal(self):return all(tl.world.terminal for tl in self.timelines)
    @property
    def frame(self):return max(tl.world.frame for tl in self.timelines)
    @property
    def earliest(self):return max(tl.earliest for tl in self.timelines)

    def details(self):
        return dict(pair=self.name,initial=self.initial,options=self.info)

    def advance(self):
        for tl in self.timelines:tl.advance()

    def control(self,action,value=None):
        if action not in controls_for(self.name):raise ValueError("unsupported joint event")
        if any(tl.world.terminal for tl in self.timelines):return
        if len(self.interventions)>=200:raise ValueError("intervention limit")
        self.interventions.append([self.frame,action])
        for tl in self.timelines:tl.control(action,value)

    def rewind(self,index):
        if type(index) is not int or not self.earliest<=index<self.frame:raise ValueError("invalid rewind")
        for tl in self.timelines:
            if tl.world.frame>index:tl.rewind(index)
        self.interventions=[v for v in self.interventions if v[0]<index]
        self.sent=[0,0]
        self.revisions+=1

    def packet(self,*,log_since=0):
        out=[]
        for i,tl in enumerate(self.timelines):
            state=tl.world.packet(log_since=self.sent[i])
            self.sent[i]=tl.world.serial
            out.append(state)
        return dict(f=self.frame,sides=out,result=self.terminal,n=len(self.interventions))

    def select(self,side,frame):
        if type(side) is not int or side not in (0,1):raise ValueError("invalid channel")
        tl=self.timelines[side]
        if type(frame) is not int or not tl.earliest<=frame<=tl.world.frame:
            raise ValueError("invalid selection")
        if frame<tl.world.frame:tl.rewind(frame)
        tl.world.log("从对照中继续",f"{'AB'[side]} 侧 · 第 {frame} 帧 · 保留当前物理状态","system")
        return tl,self.info[side]
