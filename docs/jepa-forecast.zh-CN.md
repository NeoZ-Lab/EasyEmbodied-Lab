# 提前 480 毫秒预测杯面位移

作者 ZZH · [English](jepa-forecast.md)

站在第 60 帧看，到第 72 帧时，观测到的杯面会移动多少毫米？本实验在冻结的 V-JEPA 2.1 表征上拟合两个连续位移分量。[之前的风险实验](jepa-study.zh-CN.md)判断沿用旧杯位会不会导致任务失败。这里的物理轨迹在机械臂决定是否复测之前停止，不选择动作，也不推断抓取成功率。

## 实测结果

320 个新仿真样本上，四帧 V-JEPA 的平均端点误差为 **3.22 毫米**，在粗分辨率 RGB 像素上拟合的岭回归为 **2.60 毫米**。前者减去后者的配对差为 **+0.616 毫米**，按布局重采样的 95% 区间为 **[+0.454, +0.785] 毫米**。V-JEPA 在 119 个样本上误差更低，201 个样本上误差更高。仅看训练中未出现的推力档位，共 240 个样本，平均差为 +0.741 毫米，区间为 [+0.544, +0.948]。

| 输入和方法 | 平均误差（毫米） | 中位数（毫米） | 第 95 百分位（毫米） |
| --- | ---: | ---: | ---: |
| 四帧 RGB，V-JEPA | 3.22 | 3.12 | 6.34 |
| 同样四帧，18 × 18 RGB 像素 | 2.60 | 2.52 | 4.99 |
| 重复末帧，重训 V-JEPA 预测头 | 3.10 | 2.89 | 6.49 |
| 帧倒序，沿用四帧预测头 | 8.09 | 7.39 | 17.85 |
| RGB 颜色跟踪，拟合预测头 | 3.19 | 3.09 | 6.78 |
| RGB 颜色跟踪，恒速外推 | 6.91 | 6.72 | 16.68 |
| 零位移 | 5.97 | 4.43 | 14.19 |
| 训练集平均位移 | 6.19 | 5.40 | 14.63 |
| 额外分割深度视角，拟合预测头 | 3.74 | 3.06 | 9.72 |
| 额外分割深度视角，恒速外推 | 8.34 | 7.67 | 18.34 |

倒序提高了误差，但只看第 60 帧的模型也有相近表现。四帧减去重复末帧的平均差为 +0.120 毫米，区间为 [−0.019, +0.254]。对时间顺序敏感不足以证明观察运动有优势。布局 7522 在 0.58 牛时，V-JEPA 预测位移为 (+0.2, +1.4) 毫米，实测为 (−2.4, +11.0) 毫米，端点误差达到 9.91 毫米。布局 7500 在 0.69 牛时，实测几乎未动，误差仍有 7.52 毫米。

## 如何理解这些数字

- 固定的 144 × 144 仿真 RGB 相机在第 51、54、57、60 帧观察杯子和托盘。仿真频率为 25 Hz，最后一帧距目标 12 帧。预测头直接输出 Δx、Δy。RGB 预测时无需当前深度中心。
- 评分使用独立标定的[分割深度相机](../playground/features.py)，对命中杯面的可见三维点求均值。取第 72 帧 XY 读数减去第 60 帧读数，再乘以 1000 转为毫米。端点误差是预测向量和实测向量之差的欧氏长度。采样和可见性都会影响读数，杯面读数只是杯子平移的近似指标。
- [五个岭回归预测头](../easyembodied/jepa_forecast/model.py)使用 80 个布局中的 560 个训练样本，分别在另 24 个布局的 168 个验证样本上从七档正则强度中选择。RGB 模型复用此前封存的开发数据，编码器特征只取早期和重复末帧两组。旧风险分数、动作标签、推力与起点编号都不进入预测头。旧测试索引仅用于排查重复样本。
- 新测试使用 7500–7539 共 40 个全新布局，每个布局测试从 0 至 1.06 牛的八档托盘推力，其中仅 0 和 1.06 牛在训练中出现。所有方法共享样本。配对自助法重复 4000 次，每次以整个布局为单位重采样，保留同一布局的八档推力。区间只反映模型、场景、相机和推力网格固定时布局间的变异。
- RGB 跟踪器使用已知的杯底颜色 (109, 201, 180)，取颜色中心，按离原点 40 毫米的标称平面投影，约每像素 1.82 毫米。恒速法把第 51 到 60 帧的位移乘以 12/9。学习版使用相对第 51 帧的三组 XY 偏移和各分量的平方。两种深度对照改用早期四帧的分割深度读数。只有这两种对照在预测时接收深度。
- V-JEPA 将两个时段的空间池化结果拼成 2816 维向量。一张 A800 编码了 960 条新片段，包含两组时序对照。PyTorch 分配峰值为 2424 MiB，预留峰值为 2830 MiB。编码器始终冻结，实验衡量其表征在一个简化场景上的监督读出效果。

## 复算已有记录

源码包和证据包分别解压。进入源码根目录，使用装有 NumPy 的 Python 3.10 或更高版本。记录目录内包含 `reference/` 与 `forecast/`。

```bash
records=/absolute/path/to/records
JEPA_SIM_PYTHON=python3 bash tools/jepa_forecast.sh verify "$records/reference" "$records/forecast"
python3 -B -m unittest easyembodied.tests.test_jepa_forecast
```

核验会检查观测哈希和布局隔离，重新拟合 35 组验证候选，使用已保存的表征复算所有预测，检查其后的测量记录并重建报告。GPU 输出和物理读数来自已保存的记录。[数字证据包](../easyembodied/jepa_forecast/bundle.py)仅含 JSON 与 NumPy 数组。`predictions.npz` 为 `test.json` 每行和每种方法保存一个 XY 向量。`future.npz` 保存单独测量的第 72 帧杯面位置。`summary.json` 包含各推力分组、区间、难例和证据哈希。

## 重新测量

使用[本地 Panda 和 V-JEPA 环境](jepa-study.zh-CN.md)及已有研究目录或解压的 `reference/`。选择仓库外的新目录和一张至少有 8 GiB 空闲显存的物理 GPU，使用 UUID 指定。所有资产需要提前安装。[启动器](../tools/jepa_forecast.sh)默认使用 4 个 CPU 工作者，PyTorch 分配器上限为 7 GiB。

```bash
export EMBODIED_DATA=/absolute/path/to/installed/data
ref=/absolute/path/to/reference
out=/absolute/path/to/new-forecast
CUDA_VISIBLE_DEVICES=GPU-xxxxxxxx-xxxx-xxxx-xxxx-xxxxxxxxxxxx tools/jepa_forecast.sh run "$ref" "$out"
python3 -B -m easyembodied.jepa_forecast.bundle /absolute/path/to/jepa-forecast-source.zip
python3 -B -m easyembodied.jepa_forecast.bundle /absolute/path/to/jepa-forecast-evidence.zip --evidence "$ref" "$out"
```

[采集进程](../easyembodied/jepa_forecast/sensors.py)停在第 60 帧。所有预测落盘后，另一个进程在 CPU 上复算，写入预测哈希，再逐个把仿真重放到第 72 帧。只有早期 RGB、深度与重置指纹全部匹配，才接纳未来读数。整个过程不下载模型，也不调用远程服务。
