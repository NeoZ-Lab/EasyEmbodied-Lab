# EasyEmbodied Lab · 让 G1 弹奏五个琴键

**作者 ZZH** · [English](piano-setup.md) · [首页](../README.zh-CN.md)

G1 站在琴前，右手放在 C5 到 G5 这五个键上方。让它在 MuJoCo 里弹 16 个音，盯住一个键看。策略每秒决定 25 次，每根手指要么按下，要么松开。PD 控制器负责带动关节。只有琴键压得够深，才算弹出了这个音。

这个例子用 CPU 就能跑，不需要训练好的策略、Studio 服务器、私有数据集或 API 密钥。

## 在 CPU 上运行

在仓库根目录使用 Bash 和 `uv`。下面的命令创建一个临时数据目录。长期使用时，可将第一行的 `EMBODIED_DATA` 改成数据盘上的新目录。请在同一终端中保持该变量有效。

```bash
export EMBODIED_DATA="$(mktemp -d)"
uv venv --python 3.12 "$EMBODIED_DATA/venv"
source "$EMBODIED_DATA/venv/bin/activate"
uv pip install -r panda_lab/requirements.txt
python -B -S tools/piano_assets.py fetch
python -B -S tools/piano_assets.py check
python -B -m easyembodied piano --policy examples/keys.py --lang zh --out "$EMBODIED_DATA/reports/piano"
```

已有干净的 Python 3.12 环境和 pip 时，可以用 `python -m pip install -r panda_lab/requirements.txt` 替代创建、激活和安装环境的三行命令。这里只复用 [MuJoCo 3.3.7 和 NumPy 2.2.6 的依赖清单](../panda_lab/requirements.txt)，无需下载 Panda 网格。

在浏览器中打开命令输出的 `index.html`，可切换中英文查看本次模拟记录。每次运行请换一个新的 `--out` 目录。想自己写策略，可以复制[五键示例](../examples/keys.py)，修改 `choose(obs)`，再用 `--policy` 指向新文件。只运行你信任的 Python 代码。

## 先看第四个音

[默认实验](../examples/piano.json)让各方法使用同一曲谱、节拍和起始姿态。找到两种阻塞情境的第四个音，依次看按键请求 `intent`、实际送达的指令 `applied` 和琴键触发的起音 `onsets`。策略看不到故障计划。计分允许起音比乐谱早或晚两帧。

| 默认乐句的音符 F1 | 正常 | 阻塞 2 帧 | 阻塞 6 帧 |
|---|---:|---:|---:|
| `auto` 在计分窗口内补弹 | 1.0000 | 1.0000 | 0.9677 |
| `direct` 跳过漏音 | 1.0000 | 0.9677 | 0.9677 |
| `retry` 继续追弹 | 1.0000 | 1.0000 | 0.9375 |
| `examples/keys.py` 按节拍持续按键 | 1.0000 | 1.0000 | 0.9677 |

阻塞六帧时，`retry` 漏掉一个目标音，还多弹出一个迟到的音。四种方法都达到单回合 0.90 的通过门槛，仅看通过率会漏掉这个差别。表中数值来自 Linux x86-64、种子 0 的单支乐句，不能据此判断新曲目上的泛化能力。运行 `python -B tools/check_parity.py --task piano --require-all` 可逐帧核对旧入口与新入口。核对覆盖四种速度、三种原有控制器，共 36 回合，每条动作序列结束后的最后一次观测也参与比对。

## 资产与离线运行

[安装脚本](../tools/piano_assets.py)只从 [Unitree RL Gym 固定提交 276801e](https://github.com/unitreerobotics/unitree_rl_gym/tree/276801e46c5d433564f24658bac64f254b7d2d4b/resources/robots/g1_description) 读取 31 个文件，逐个检查字节数和 SHA-256。包括 `g1_23dof.xml`、它引用的 29 个网格和[上游 BSD 3-Clause 许可证](https://github.com/unitreerobotics/unitree_rl_gym/blob/276801e46c5d433564f24658bac64f254b7d2d4b/LICENSE)，合计 20,080,878 字节。项目不包含这些第三方文件，使用时请保留其版权说明和许可条款。

离线安装时，可将上面的下载命令换成 `python -B -S tools/piano_assets.py fetch --from-dir /path/to/unitree_rl_gym`，提供含 `LICENSE` 和 `resources/` 的仓库根目录。安装后可完全离线运行仿真和校验。若 `$EMBODIED_DATA/playground/deps/unitree_rl_gym` 已存在，脚本只做校验，保留所有其他文件。缺失文件或校验不通过时，请改用新数据目录和匹配的资源版本，原安装不会被覆盖或自动修复。
