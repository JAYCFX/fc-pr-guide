# 日志/报告自动分析工作流

## 何时用

- 用户给出 FC 运行输出：`command.log`、`fc_shell -f` 输出、`*.rpt`、`run.log`
- 用户问"看看这个 run 有没有问题 / 为什么卡在某阶段 / 这些 warning 要不要紧"
- 用户把 QoR、congestion、CTS 报告片段贴出来求解读

**不做**人肉逐行读几百 KB 日志——用 `fc_analyze.py` 结构化提取。

## 核心命令

```bash
S=.opencode/skills/fc-pr-guide/scripts
python3 $S/fc_analyze.py run.log                 # 单文件
python3 $S/fc_analyze.py --dir runs/             # 递归目录
python3 $S/fc_analyze.py --json run.log          # JSON 输出
python3 $S/fc_analyze.py --wns 0.02 --overflow_pct 3.0 run.log  # 覆盖阈值
```

## 解析器识别的内容（按真实日志验证）

### 1. QoR Summary（每个阶段各一次的 initial/final）

真实样例（来自 FC 2025.06 日志）：

```
Place-opt final QoR Summary       WNS        TNS   R2RTNS    NSV      WHV        THV    NHV  MaxTrnV  MaxCapV    Leakage         Area    InstCnt
Place-opt final QoR Summary    0.0000     0.0000   0.0000      0   0.0000     0.0000      0        0        0      1.698     32354.28       6130
Clock-opt final QoR Summary      0.0061     0.0061   0.0000      1   0.0000     0.0000      0        0        0     80.875     42295.68       7419
Route-opt final QoR Summary      0.0618     0.0618   0.0618      1   0.0000     0.0000      0        0        6     80.856     42403.62       7394
```

分析器解析出：`WNS TNS R2RTNS NSV WHV THV NHV MaxTrnV MaxCapV Leakage Area InstCnt`。
**判读**：
- 最终 WNS/TNS ≥ 阈值（默认 0.0）
- MaxCapV / MaxTrnV ≤ 阈值（默认 0）
- 阶段间退化：initial → final 变差 = 问题信号

### 2. Congestion（GR overflow）

真实样例：

```
Initial. Both Dirs: Overflow =    35 Max = 3 GRCs =    50 (0.19%)
phase1. Both Dirs: Overflow =     7 Max = 1 GRCs =     7 (0.03%)
Initial. V routing: Overflow =    17 Max = 2 (GRCs =  4) GRCs =    39 (0.23%)
Initial. M2         Overflow =    17 Max = 2 (GRCs =  4) GRCs =    39 (0.23%)
```

**判读**：Both Dirs 最终 overflow % ≤ 阈值（默认 5%）。逐层看 M2/V 往往是
热点层；`Max` 大说明局部严重（单 GRC 高 overflow → hot spot）。

### 3. CTS QoR（CTS-037 消息）

真实样例：

```
Information: CTS QoR Post Network Flow Optimization: GlobalSkew = 0.0000; ID = 0.0000; NetsWithDRC = 0; ...
```

**判读**：GlobalSkew 大 → 时钟树平衡问题；NetsWithDRC > 0 → 时钟 DRV 未清。

### 4. 阶段告警量（MSG-3103）

真实样例：

```
Information: >>>>>>> Summary: 498 error&warning MSGs observed during clock_opt / build_clock (MSG-3103)
Information: >>>>>>> Summary: 642 error&warning MSGs observed during clock_opt / final_opto (MSG-3103)
```

**判读**：单个阶段 >200 条 error&warning 是明显信号（正常几十条）。
498/642 说明 clock_opt 期间有系统性告警，必须逐个看是什么。

### 5. Warning/Error 频次

按 EMS 码统计 Top15。**高危码直接给处置建议**（内置在分析器）：

| EMS 码 | 含义 | 建议 |
|---|---|---|
| `CSTR-011` | `set_max_fanout` 不支持被忽略 | 改用 app option / 约束替代 |
| `DPUI-924` | 金属层布线方向缺失，自动推导 | 核对 tluplus/techfile 层方向 |
| `OPT-070` | 无默认 max_transition 约束 | `set_max_transition` 提供 DRV 基线 |
| `NEX-045` | VIA 层映射缺失 | 检查 layer mapping 文件 |
| `CTS-967` | generated clock sink 是 master pass-through | 检查 `create_generated_clock` |
| `ZRT-740` | top 端口未摆放 | 检查 IO/pin 摆放（`place_io`） |
| `RTLA-020` | 寄存器可能是 constant | 检查 RTL / 扫描链 dummy |

**重要**：码的含义一定要 `fc_doc.py msg <码>` 二次确认（不同版本文本会变），
分析器内置建议只是初判。

## 输出解读格式

```
>>>>> 发现的问题 (N 条) <<<<<
  ! <问题描述与建议>
  ...
```

之后是明细段：QoR 汇总表、拥塞逐层、CTS、Warning/Error 频次、阶段告警量。

## 结合门禁表判读

分析器给出的是"客观提取 + 参考阈值判定"。**最终结论**要结合：

1. 项目 signoff 规范的实际阈值（若用户提供，覆盖默认值）
2. 当前阶段（`检测到阶段` 字段）— 例如 route 阶段看 route-opt final 即可，
   place 阶段出现 clock-opt 数字说明日志来自更后面的 run
3. 趋势：多 run 对比（`--dir` 全扫）比单 run 更有价值

## 常见场景脚本

```bash
# 场景1: 用户给单个 log
python3 fc_analyze.py run1.log

# 场景2: 多 run 对比找退化
python3 fc_analyze.py --dir runs/ | grep -E "发现的问题|阶段:"

# 场景3: 某 stage 门禁
python3 fc_analyze.py --stage place --wns 0.01 run.log

# 场景4: 转给脚本/CI 用
python3 fc_analyze.py --json run.log > run.json
```

## 局限

- 只解析日志里**出现过的报告段**；如果日志不含某阶段（例如只跑到 place），
  该阶段指标为空，属正常。
- 阈值默认值是通用参考，**不是**签核标准；标定方法见 `qor-gates.md`。
- 特殊 DRC 表（signoff DRC 详细表、antenna 表）未做结构化解析，
  遇此类需人工读原始段 + `fc_doc.py` 辅助。
