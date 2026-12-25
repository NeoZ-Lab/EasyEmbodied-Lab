# Model Rush · 男模女模向前冲

**EasyEmbodied Lab · Author ZZH** · [中文](#中文) · [Setup and controls](../../docs/games.md) · [Project](../../README.md)

Ten models, one starting signal. Two G1 racers hit the pressure plates together. At **51.744 s**, one was 0.247 mm past the finish and the other was still 0.173 mm short.

![Go2 crosses a moving bridge. G1 pushes a trolley and operates a two-hand lock.](../../docs/media/model-rush.webp)

1. [Download the repository ZIP](https://github.com/NeoZ-Lab/EasyEmbodied-Lab/archive/refs/heads/main.zip), extract it and open `demo/games/index.html` locally. Keep this folder together. GitHub displays HTML source.
2. Choose **EN**. Open **Expert cup → Deepwater Final → Finish judge**. Step forward once to see the second robot cross. Try the alternate lane orders.
3. Explore all 15 recordings offline or [start the CPU simulator](../../docs/games.md#take-a-lane) for a new race. Only the simulator can take new decisions. Online inference is opt-in.

To export all recordings as one portable file, run this from the checkout root with Python 3.10 or later.

```bash
python3 -B -S tools/build_races.py --export ../Model-Rush.html
```

[Competition rules and players](../../easyembodied/games) · [MuJoCo physics](../../playground/race) · [Credits and terms](../../AUTHORS.md) · [Go2 mesh notice](LICENSE-Go2.txt)

## 中文

**作者 ZZH** · [安装与操作](../../docs/games.zh-CN.md) · [项目首页](../../README.zh-CN.md)

十个模型同场发车。两台 G1 同时踩板，到了 **51.744 秒**，一台已过线 0.247 毫米，另一台还差 0.173 毫米。

1. [下载仓库 ZIP](https://github.com/NeoZ-Lab/EasyEmbodied-Lab/archive/refs/heads/main.zip)，解压后双击 `demo/games/index.html`，保留旁边的脚本和样式文件。GitHub 上的 HTML 文件页只显示源码。
2. 选「进阶十模联赛 → 深水总决战 → 终点判读」，往后走一个物理步，看第二台机器人冲线。再比较互换前两名和全部逆排的结果。
3. 15 场实录可以离线观看。想亲自指挥机器人或让模型重新比赛，按[独立安装指南](../../docs/games.zh-CN.md#自己参赛)启动 CPU 仿真。在线推理需要手动开启。

想把全部实录带走，在仓库根目录用 Python 3.10 或更高版本执行上面的导出命令。生成的 `Model-Rush.html` 可以单独复制。

[赛程与选手](../../easyembodied/games) · [同场物理仿真](../../playground/race) · [署名与许可](../../AUTHORS.md#中文) · [Go2 网格声明](LICENSE-Go2.txt)
