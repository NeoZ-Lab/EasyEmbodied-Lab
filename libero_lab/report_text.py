"""Two Markdown views of the same audited LIBERO metrics. This module does no scoring."""


def render(summary, *, zh=False):
    s = summary
    lines = []

    def tr(en, cn):
        return cn if zh else en

    def section(en, cn):
        lines.extend(["", "## " + tr(en, cn)])

    def note(en, cn):
        lines.extend(["", tr(en, cn)])

    def table(en, cn, pattern, rows):
        columns = tr(en, cn).split("|")
        lines.extend(["", "| " + " | ".join(columns) + " |", "|" + "---|" * len(columns)])
        for row in rows:
            cells = pattern.format(**row).split("|")
            if len(cells) != len(columns):
                raise ValueError("Report header and data disagree")
            lines.append("| " + " | ".join(cells) + " |")

    title = tr("Experiment", "实验")
    lines += [f"# {title} {s['tag']}", "",
              tr("EasyEmbodied Lab · Author ZZH · [简体中文](summary.zh-CN.md)",
                 "EasyEmbodied Lab · 作者ZZH · [English](summary.md)")]
    if s.get("layout") == "swap":
        note("LIBERO-Pro object swaps.", "LIBERO-Pro 物体换位。")
    groups = "group" if s["trials"] == 1 else "groups"
    videos = "recording" if s["recordings"] == 1 else "recordings"
    note(f"{s['trials']} trial {groups}, {s['recordings']} {videos}. `live` is a full closed-loop run. "
         "C continues the policy, A repeats C, S resamples locally and R requests recovery.",
         f"共 {s['trials']} 组，{s['recordings']} 个录像。`live` 代表独立闭环，C、A、S、R "
         "分别代表继续执行、重复继续、局部重采样和接管。")
    table("Disturbance|Branch|Successes|Alarms|Interventions|RUA calls|RUA steps|Errors",
          "扰动|分支|成功 / 回合|报警回合|主动干预|RUA 调用|RUA 步数|调用异常",
          "{fault}|{branch}|{successes}/{n}|{alarms}|{interventions}|{rua_calls}|{rua_steps}|{errors}",
          s["groups"])
    if any(row["calibration_overlap"] for row in s["totals"].values()):
        note("**Some starts were used for fitting or calibration. Use this table for diagnosis only.**",
             "**有初态参与过拟合或阈值校准，本表仅供开发诊断。**")
    ref = s["reference"]
    if s["paired"]:
        section("Paired outcomes", "成对结果")
        if ref:
            note(f"Compared with `{ref}`. The pre-intervention history was verified for each pair.",
                 f"与独立对照 `{ref}` 比较，已校验干预前的共同历史。")
        else:
            note("Each branch is paired with C from the same snapshot. Trials that missed the fork are excluded.",
                 "每个分支只与同一快照的 C 比较。未到达分叉点的回合不参与该对比。")
        table("Disturbance|Branch|Pairs|Rescued|Harmed|Both succeeded|Both failed|Net wins",
              "扰动|分支|配对数|救回|误伤|皆成功|皆失败|成功净变化",
              "{fault}|{branch}|{n}|{rescued}|{harmed}|{both_success}|{both_fail}|{net}", s["paired"])
    m = s.get("matched")
    if m:
        note(f"{m['n']} pairs across {m['initial_states']} starts. {m['rescued']} rescued, {m['harmed']} harmed. "
             f"Success changed by {m['change_pp']:+.2f} percentage points. [Pair records](pairs.csv)",
             f"{m['initial_states']} 个初态共 {m['n']} 对。救回 {m['rescued']}，误伤 {m['harmed']}，"
             f"整体成功率变化 {m['change_pp']:+.2f} 个百分点。[逐对记录](pairs.csv)")
        if "bootstrap95_pp" in m:
            lo, hi = m["bootstrap95_pp"]
            note(f"95% percentile interval [{lo:+.2f}, {hi:+.2f}] percentage points from 10,000 resamples "
                 "of starts, keeping all conditions together. Few starts or no changes can mask unseen risks.",
                 f"按初态重采样 10,000 次，保留同初态的所有条件。95% 百分位区间 [{lo:+.2f}, {hi:+.2f}] 个百分点。"
                 "初态少或结果无变化时，区间无法反映未见的风险。")
        tasks = s["task_balanced"]
        if tasks["tasks"] > 1:
            section("Equal weight per task", "按任务等权比较")
            note(f"Mean within-task success difference {tasks['change_pp']:+.2f} percentage points.",
                 f"各任务内的成功率差均值为 {tasks['change_pp']:+.2f} 个百分点。")
            if "bootstrap95_pp" in tasks:
                lo, hi = tasks["bootstrap95_pp"]
                note(f"Resampling tasks 10,000 times gives a 95% interval of [{lo:+.2f}, {hi:+.2f}] percentage points.",
                     f"按任务重采样 10,000 次，95% 百分位区间为 [{lo:+.2f}, {hi:+.2f}] 个百分点。")
            table("Task|Pairs|Rescued|Harmed|Both failed|Change (pp)|Mean without task (pp)",
                  "任务|配对数|救回|误伤|皆失败|变化（百分点）|去掉该任务后的均值（百分点）",
                  "{task}|{n}|{rescued}|{harmed}|{both_fail}|{change_pp:+.2f}|{without_pp:+.2f}",
                  tasks["by_task"])
    if s["detection"]:
        section("Disturbance detection", "扰动检测")
        note("Observation-only runs compare the peak of four decisions in the 20 steps after injection "
             "with the corresponding clean window from the same start. A positive label denotes a planned "
             "disturbance. An alert can precede a successful grasp.",
             "只用不干预的观察组。取注入后 20 步内四个决策点的最高读数，"
             "与同初态、同时段的正常回合配对。正例指计划注入扰动。报警后也可能抓取成功。")
        table("Condition|Signal|Pairs|AUROC|AP|Higher paired score", "条件|信号|配对数|AUROC|AP|配对分数升高",
              "{fault}|{signal}|{n}|{auroc:.3f}|{ap:.3f}|{paired_higher}", s["detection"])

    if "live" in s["totals"]:
        v = s["totals"]["live"]
        section("Intervention costs", "额外开销")
        note(f"{v['extra_calls_per_100']:.2f} extra calls per 100 episodes. Each resample costs three calls. "
             "Each RUA decision costs one, including failed requests. Policy calls include replanning after handback. "
             "Recording time includes simulation, rendering, inference waits and recording. Model load time is separate.",
             f"每百回合 {v['extra_calls_per_100']:.2f} 次额外调用。每次重采样计 3 次，RUA 每次工具决策计 1 次，"
             "含失败调用。策略采样包含交还后的重规划。录制时间包含仿真、渲染、等待推理和录制，模型装载时间单列。")
        table("Resamples|Changed choice|Policy calls|Teacher calls|Decoy calls",
              "重采样|选额外候选|策略采样|教师调用|扰动生成",
              "{resamples}|{changed_candidates}|{policy_calls}|{teacher_calls}|{decoy_calls}", [v])
        if v["takeovers"]:
            note("An episode can succeed after handback and also succeed without an intervention.",
                 "交还后成功的回合可能在对照中同样成功。")
            table("Takeovers|Executed tools|Handbacks|Success after handback",
                  "触发接管回合|实际执行工具回合|完成交还回合|交还后成功回合",
                  "{takeovers}|{acted}|{handbacks}|{success_after_handback}", [v])
        if s.get("confirm_order"):
            note(f"Menu order checks ran in {v['order_checks']} cases. The votes disagreed in "
                 f"{v['order_conflicts']}. Each disagreement handed control back to the policy. "
                 "Both calls count toward the budget.",
                 f"工具顺序复核 {v['order_checks']} 次，其中 {v['order_conflicts']} 次不一致，直接交还控制。"
                 "两次判断均计入调用成本。")
        if s.get("keep_on_abstain"):
            note(f"Kept the original action after abstention in {v['kept_candidates']} episodes.",
                 f"首次判断未执行工具时沿用原动作块，共 {v['kept_candidates']} 回合。")
        if m:
            note(f"Relative to observation only, the net changes are {m['total_step_delta']:+d} control steps "
                 f"and {m['total_wall_delta_s']:+.1f} s of recording time. Unchanged outcomes account for "
                 f"{m['same_outcome_step_delta']:+d} steps.",
                 f"相对观察组，累计控制步变化 {m['total_step_delta']:+d} 步，录制时间变化 "
                 f"{m['total_wall_delta_s']:+.1f} 秒。终局未变的回合累计变化 {m['same_outcome_step_delta']:+d} 步。")
        if "budget" in s:
            b = s["budget"]
            note(f"Online allowance of {b['rate']} calls per 100 episodes. Used {b['spent']}/{b['capacity']}. "
                 f"{v['declined']} proposals were denied.",
                 f"在线每百回合预算 {b['rate']} 次，实际支出 {b['spent']}/{b['capacity']} 次，"
                 f"有 {v['declined']} 个提议未获额度。")
            if b["paced"]:
                note("At most two calls are initially available. Credits accrue with completed adaptive episodes.",
                     "按进度释放额度，初始最多开放两次，完成自动回合后按设定速率积累。")

    times = s["observed_latency_ms"]
    if times:
        section("Model response time", "模型请求耗时")
        table("Request|Samples|P50 (ms)|P95 (ms)|Max (ms)",
              "请求|采样数|P50（毫秒）|P95（毫秒）|最大（毫秒）",
              "{name}|{n}|{median:.1f}|{p95:.1f}|{max:.1f}",
              [dict(name=name, **t) for name, t in times.items()])
        note("Percentiles use valid responses and include interprocess communication. "
             "Shared prefixes in fork recordings can repeat the same request.",
             "分位数只含有效回包，包含进程通信时间。分叉录像共享的前缀可能重复计入同一请求。")
        if "live" in s["totals"]:
            t = s["totals"]["live"]["service_seconds"]
            note(f"Waits including failures total {t['policy']:.2f} s for the policy, {t['teacher']:.2f} s "
                 f"for the teacher and {t['rua']:.2f} s for RUA.",
                 f"含失败调用的累计等待为策略 {t['policy']:.2f} 秒，教师 {t['teacher']:.2f} 秒，RUA {t['rua']:.2f} 秒。")

    if "offline_admission" in s:
        section("Offline budget replay", "固定额度下的离线回算")
        note("Process first proposals in the recorded order. R must reserve two calls and S three. "
             "Only actual calls are charged. A denied proposal uses its uninterrupted control outcome. "
             "These schedules reuse the measured outcomes.",
             "按原顺序处理首次提议，R 预留 2 次、S 预留 3 次，获批后按实际次数扣减。"
             "额度不足时使用成对原策略结局，全回合不再干预。这里复用实测结局。")
        for key in ("offline_admission", "offline_paced"):
            if key == "offline_paced":
                note("With paced release, up to two calls are available initially and unused credit carries over.",
                     "同一批提议按进度释放额度，初始最多开放两次，余量可结转。")
            table("Per 100|Capacity|Used|Admitted|Rescued|Harmed|Net",
                  "每百回合上限|总额度|使用|批准|救回|误伤|净变化",
                  "{rate}|{capacity}|{spent}|{admitted}|{rescued}|{harmed}|{net}", s[key])
    note("Alarm delay starts at the first scheduled visible frame or affected transition. "
         "A tool call can return control immediately. See [episodes](episodes.csv) and [metrics](summary.json).",
         "报警延迟从计划注入的首个可见帧计算，执行端以第一个受影响的转移为准。"
         "调用可以直接交还控制。详见[逐局记录](episodes.csv)和[指标](summary.json)。")
    return "\n".join(lines) + "\n"
