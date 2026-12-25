# cs32k782_top UPF 端口路径修复 + Abstract 重建改动清单

> 依据：`layout_cs32k782_top_rtl85_hier_func_lay1_1221` 的
> `logs_fc/place_opt.log`（UPF-071 x4793 / SEL-005 x450 / MV-009 x120）、
> `logs_fc/init_design.log`、`rpts_fc/init_design/check_mv_design`、
> `common/upf_v1.0/cs32k782_top/cs32k782_top.upf` 及
> `user_scr/*.tcl` 实证。命令/选项均已用 `fc_doc.py` 查证。

---

## 0. 根因结论（证据链已闭合）

本项目网表（cs32k782_top，GF 40nm LP-ESF3H）**真实层级前缀是 `u_cpuss`**，
`check_mv_design` 中 `u_cpuss` 出现 25 次、`u_uncore_top` 出现 0 次。
`u_uncore_top` 是另一套通用 78x UPF（shaoqi `upf_v3.2`）的层级名。

**UPF-071 x4793 的直接原因：place_opt run 中途 load 了 shaoqi v3.2 的
`cs32k78x_top.upf`（日志 2358 行 `reset_upf` 后硬编码 load），其内部
FLASH_LIST / RAM_LIST / ADC 等路径全部用 `u_uncore_top/`、`u_perhss/`
前缀，与 cs32k782 网表的 `u_cpuss/`、`u_perh_gtm_top/u_perh/` 不符，
导致 `connect_supply_net -ports` 9586 次失配（其中 4793 次升级为 UPF-071
错误，其余为 SEL-003 警告）。**

修复 = 统一 UPF 源 + 修正前缀/通配符/宏实例名 + 重建 abstract。

---

## 1. 修复项清单

### 1.1 【必须】统一 UPF 源：place_opt 不要再 load shaoqi v3.2

- **文件**：`user_scr/my_design_setup.tcl`（RM 的 `UPF_FILE` 正确指向
  `../input/v1.0/cs32k782_top.upf`，但被运行时硬编码覆盖）
- **动作**：排查 `fc.read_design.tcl` / RM `header_fc.tcl` / 启动脚本中
  `reset_upf` + `load_upf /simulation/.../shaoqi/upf_v3.2/cs32k78x_top/...` 的
  覆盖来源（place_opt.log 2358 行），删除/注释，保证与 init_design 一致
  只 load `$UPF_FILE`（`../input/v1.0/cs32k782_top.upf`）。
- **验证**：`grep -n "load_upf" logs_fc/place_opt.log` 只应出现一次，
  且路径含 `input/v1.0/cs32k782_top.upf`。

### 1.2 【必须】`cs32k782_top.upf` FLASH_LIST 前缀修正

- **文件**：`common/upf_v1.0/cs32k782_top/cs32k782_top.upf` L230-238
- **现状**：
  ```tcl
  set FLASH_LIST [list \
  u_cpuss/u_uncore_flash/u_nvm_top/u_nvm_flash/u_df0/*u_GF40lpesf3h_eflash32Kx72 \
  u_cpuss/u_uncore_flash/u_nvm_top/u_nvm_flash/u_pf0/*u_GF40lpesf3h_eflash64Kx288 \
  ]
  ```
- **问题**：前缀 `u_cpuss/` 正确（网表真实层级），但宏实例名带
  `gen_dflash_inst_gen_dflash_macro_inst_0__` 前缀（网表内例化名），
  通配 `*u_GF40lpesf3h_eflash32Kx72` 依赖 FC 通配展开；实测日志中
  失配路径为 `u_uncore_top/.../gen_dflash_inst_gen_dflash_macro_inst_0__u_GF40lpesf3h_eflash32Kx72`。
- **建议**：把 df0/df1 用具体实例名（对照 init_design.log 中
  `set_case_analysis ... {u_cpuss/u_uncore_flash/u_nvm_top/u_nvm_flash/u_df0/gen_dflash_inst_gen_dflash_macro_inst_0__u_GF40lpesf3h_eflash32Kx72/CEb}`
  成功匹配的路径），或用 FC 支持的 `-ports {u_cpuss/.../u_df0/gen_dflash_inst*/...}` glob。
  **关键**：确认宏 VDD/VDD11/VSS 是 **PG leaf pin**（`connect_supply_net -ports`
  只能连 supply port / PG leaf pin），若宏建模为 supply port 则需调整。

### 1.3 【必须】`set_voltage 2.25 -cell` 宏实例名修正（SEL-005 x450）

- **文件**：`user_scr/cs32k782_top.TCL_MCMM_SETUP_FILE.auto_expanded.user.tcl`
  L514-515/L547-548/L580+（当前**被注释**，但 init_design.log 显示部分执行）
- **现状**：
  ```tcl
  # set_voltage 2.25 -cell u_uncore_top/u_uncore_flash/.../u_df0/gen_dflash_inst_gen_dflash_macro_inst_0__u_GF40lpesf3h_eflash32Kx72 -pg_pin_name VDD
  ```
- **问题**：① 前缀 `u_uncore_top/` 应为 `u_cpuss/`；② 若按 `.tcl.bak`
  设计意图是注释掉的，应保持注释，并确认真正生效的 2.25V 设置来源
  （`cs32k782_top.set_voltage_fc.tcl` 是否有对应 `-cell` 项）。
- **建议**：与 1.2 同一路径基准修正后，保留注释或按需启用；
  若启用，-cell 用 `u_cpuss/u_uncore_flash/.../gen_dflash_inst_gen_dflash_macro_inst_0__u_GF40lpesf3h_eflash32Kx72`。

### 1.4 【必须】通配符未展开（13 条含 `*` 失配）

- **失配样例**：`P32*`、`VGATE1*`、`FLASHB_VREF*`、`CMP*_VREF*_EXTIN`、
  `u_*f*`、`u_mcs*`（`set_related_supply_net` / `set_port_attributes` /
  RAM_LIST / FLASH_LIST_A 中的通配）。
- **动作**：`set_related_supply_net -object_list` 与
  `set_port_attributes -ports` 支持 glob；但 `connect_supply_net -ports`
  需具体路径。将 FLASH_LIST_A 的 `u_*f*`/`gen_pflash_macro_inst*` 展开为
  具体实例名（对照网表），或改用 FC 支持的匹配语法（文档查证后实施）。

### 1.5 【必须】ADC / HARDEN 路径前缀统一（SEL-005 x450 / UPF-547）

- **UPF 写法**：`u_perh_gtm_top/u_perh/u_perh2_top/u_csa_adc_block/u_ADC_TOP_HARDEN/...`
- **失配提示**：日志 UPF-547 `Supply port u_perh_gtm_top/u_perh/u_perh2_top/...`。
- **动作**：核对网表中 ADC 实例真实路径（可能为 `u_perhss/u_perh2_top/...`）。
  若网表已改名，需同步 UPF；若只是该 macro 未例化，则删除或加条件保护。

### 1.6 【必须】u_uncore_ram / u_ccu_dig_top / u_safc_dig_wrapper 等失配

- **失配量**：u_uncore_ram x276、u_ccu_dig_top x196、u_safc_dig_wrapper x72
  等——**顶层 UPF 里没有这些 connect_supply_net**，说明来自 shaoqi v3.2
  UPF（1.1 修掉后自动消失）。若确认项目意图需要它们，应在
  `cs32k782_top.upf` 中以 `u_cpuss/u_uncore_ram/...` 前缀补 connect。

### 1.7 【必须】`connect_supply_net` 只连 PG leaf pin / supply port

- **文档依据**（fc_doc.py cmd connect_supply_net）：`-ports` 只接受
  **supply port 或 PG leaf pin**（`SEL-003` 会对每个无效名 echo）。
- **动作**：对 `u_cpu_cl0_wrapper/VDD`、`dummy_efuse_inst/u_efuse/VDD`、
  `u_aon/VDDM` 这类子块接口，先 `create_abstract` 使子块 PG 端口暴露，
  再在顶层 connect（见第 2 节）；对确实不存在的端口，从 UPF 删除。

### 1.8 【建议】`u_io_ring` PAD 电源端口

- 失配含 `u_io_ring/PAD_PG_VEXTC_35_BREAK`、`u_L2H_P32_06_2_DCDC` 等
  PAD break cell。核对 `u_io_ring` 例化的 PAD 名与 UPF 中 `u_io_ring/u_P32*`
  等是否一致（PAD 电源引脚通常建模为 supply port）。

---

## 2. Abstract 重建流程（ABS-009 x789 / ABS-514）

- **文档依据**（fc_doc.py）：
  - `create_abstract`：`-force_recreate` 重建 abstract；
  - `update_block_views`：检测 readonly abstract block 边界变化并增量更新；
  - `change_abstract` / `remove_abstract` / `report_abstracts` 配套。
- **前置**：先完成第 1 节 UPF 修复并重跑 init_design（保证顶层与子块
  约束一致，消除 ABS-009 的 "789 mismatched constraints"）。
- **步骤**：
  1. 重跑 `init_design`（或 incremental），确认 UPF-071/SEL-005/MV-009
     归零；`check_pg_connectivity` / `check_mv_design` 干净。
  2. 对子块（aon_top / cpu_cl0_wrapper / cpu_cl1_wrapper）：
     ```tcl
     create_abstract -force_recreate -blocks {...}   # 或 -all_blocks
     ```
     （若子块未读入，先 `link_block` / `read_ndm` 子块 .ndm）
  3. 顶层 `change_abstract` 引用新 abstract（或用 RM 的
     `update_block_views` 增量更新）。
  4. 重跑 `place_opt`，验证：
     - `ABS-009` / `ABS-514` 消除（check_design.pre_placement_stage）；
     - UPF-071 / SEL-005 / MV-009 / MV-050 归零；
     - `connect_supply_net` 不再报 `Nothing implicitly matched`。

---

## 3. 验证清单（修复后重跑）

| # | 检查项 | 命令/数据源 | 通过标准 |
|---|--------|-------------|---------|
| 1 | UPF-071 归零 | `grep -c "UPF-071" logs_fc/init_design.log` | 0 |
| 2 | SEL-005 归零 | `grep -c "SEL-005" logs_fc/init_design.log` | 0 |
| 3 | MV-009/MV-050 归零 | `grep -c "MV-009\|MV-050" logs_fc/init_design.log` | 0 |
| 4 | connect 失配归零 | `grep -c "Nothing implicitly matched" logs_fc/init_design.log` | 0 |
| 5 | ABS-009/514 消除 | `check_design.pre_placement_stage.ems` | 无 ABS 项 |
| 6 | PG 完整性 | `report_pg_connectivity` / `check_mv_design` | clean |
| 7 | 时序 | `rpts_fc/place_opt/proc_qor` | WNS ≥ 0 |
| 8 | 只 load 一份 UPF | `grep -n "load_upf" logs_fc/place_opt.log` | 仅 `input/v1.0` |

---

## 4. 结论

**不要修改 `u_cpuss` 为 `u_uncore_top`**——网表真实层级是 `u_cpuss`。
真正要修的是：**place_opt 用错 UPF 源（shaoqi v3.2）**，以及
本地 v1.0 UPF 中少量通配符/宏实例名/子块 PG 端口的写法。
修完后重建 abstract，ABS-009 与 UPF-071 会一起消失。
