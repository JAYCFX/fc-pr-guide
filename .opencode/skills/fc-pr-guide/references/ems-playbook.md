# FC 常见 EMS 报错码处置手册

> EMS（Error Message System）消息按组组织在
> `<FC_ROOT>/doc/FC/ems/<组>/<ID>.xml`，带 severity、模板参数与 WHAT NEXT。
> 完整内容用：`fc_doc.py msg <ID>`（会同时打印 XML 模板 + 说明）。

## 消息严重级别

| severity | 含义 | 默认动作 |
|---|---|---|
| `Error` | 功能错误，直接阻断流程/结果不可信 | 必须解决 |
| `Warning` | 潜在问题 | 确认是否影响本设计语境 |
| `Info` / `Information` | 提示/统计 | 记录 |

> **处置原则**：先看 severity 再决定动作。Error 不解决不许带病前进；
> Warning/Info 要判断"本设计语境下是否有影响"，不要一律忽略，也不要一律阻塞。

---

## 高频报错码与建议处置

### 时序/约束相关

**TIM-001（Warning）Case propagation conflict**
- 含义：传播的 case 值与 `set_case_analysis` 给定值冲突，将采用约束值。
- 处置：检查约束文件是否用于当前 mode/corner；确认 case analysis 配置。
- 参考：`fc_doc.py msg TIM-001`。

### 优化器相关

**OPT-009（Info）dont_touch 网上的约束违反无法修复**
- 含义：某 net 违反 DRV 约束，但因 `set_dont_touch_network` 无法被优化器修复。
- 处置：检查该 dont_touch 设置是否必要、是否误设到高扇出信号上；
  若无必要则移除，让优化器修复。
- 参考：`fc_doc.py msg OPT-009`。

**OPT-010（Info）高度阻塞的网上约束违反**
- 含义：网被 placement 阻塞，DRV 违反难以修复。
- 处置：检查 placement 约束是否过紧（halo/blockage/密度）。
- 参考：`fc_doc.py msg OPT-010`。

### 时钟/CTS 相关

**CTS-967（Error）generated clock sink 是 master clock 的 pass-through**
- 含义：master clock 树的非 sink pin 被用作 generated clock 的 sink，
  会破坏该 pin 之后 endpoint 的 skew 平衡。
- 处置：检查 generated clock 定义（`create_generated_clock`），
  修正时钟结构，不要盲目加 buffer。
- 参考：`fc_doc.py msg CTS-967`。

### 寄存器/逻辑相关

**RTLA-020（Info）Register 可能是 constant register**
- 含义：检测到寄存器输出恒定（与 `%value` 恒等），可能被 constant 化/优化。
- 处置：确认是设计意图（虚拟寄存器/扫描链 dummy）还是 RTL 问题
  （未连接输入、逻辑错误）。RTL 问题回综合修。
- 参考：`fc_doc.py msg RTLA-020`。

---

## 通用查找流程

遇到一个 EMS 报错：

1. **认组**：前缀即 EMS 组（`OPT-` → OPT 组；`CTS-` → CTS 组；
   `TIM-` → TIM 组……）。
2. **查详情**：
   ```bash
   python3 scripts/fc_doc.py msg OPT-010
   python3 scripts/fc_doc.py msg CTS-967
   ```
   打印 XML 模板（参数/severity）+ HTML 说明（含 WHAT NEXT）。
3. **看组内全量**：查不到具体 ID 时，`msg <组前缀>` 会列出该组全部 ID：
   ```bash
   python3 scripts/fc_doc.py msg CTS    # 不存在则列 CTS 组全部
   ```
4. **溯源命令**：EMS 的 SEE ALSO / 说明中的相关命令，用
   `fc_doc.py cmd <命令>` 细查。

## 组目录速查（57 组，节选常用）

| 组前缀 | 内容域 | 组前缀 | 内容域 |
|---|---|---|---|
| `TIM` | 时序约束/分析 | `CTS` | 时钟树综合 |
| `OPT` | 优化器报告 | `CLK` | 时钟 |
| `RTLA` | 寄存器/RTL 分析 | `DCHK` | 设计检查 |
| `DPCHK`/`DPLACE` | 摆放检查 | `PRSN` | 设计统计呈现 |
| `DCM` | 数据通路/时钟交互 | `EXC` | 例外 |
| `EMS` | EMS 自身 | `CSTR` | 约束 |
| `NLDM` | 时序库 | `S2S*` | 结构到结构（hier） |

完整组列表：`ls <FC_ROOT>/doc/FC/ems`。

---

## 处置流程模板

```
[报错] EMS-XXX (severity) <消息文本>
[阶段] 当前所处 PR 阶段
[影响] 是否阻断结果/是否影响该阶段门禁
[根因候选] 按 WHAT NEXT + 本手册常见项排查
[动作] 具体命令/修改
[验证] 复跑什么命令确认修复
```
