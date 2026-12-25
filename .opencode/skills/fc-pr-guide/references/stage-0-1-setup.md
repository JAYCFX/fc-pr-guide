# 阶段 0-1：环境、库准备与设计导入

## 阶段 0：环境与库准备

### 启动 shell

```bash
fc_shell                       # 交互
fc_shell -f run.tcl            # 批处理跑脚本
fc_shell -f run.tcl -no_init   # 不加载 .synopsys_fc.setup
fc_shell -x "cmd"              # 执行单条命令后退出
fc_shell -gui                  # 带 GUI
```

fc_shell 的启动选项已用 `fc_doc.py cmd fc_shell` 核实。常用：`-file`、`-no_init`、
`-no_local_init`、`-no_home_init`、`-no_log`、`-output_log_file`、`-no_motd`、
`-x`、`-version`、`-batch`、`-gui`。

> 复现问题时的标准做法：`fc_shell -no_init -f command.log`，避免本机 setup 干扰。

### 打开库

```tcl
open_lib <lib_name>            # 打开 NDM 库
current_block <block>          # 切换当前 block
```

库相关的完整性检查：`check_starrc_in_design`、`read_lib_package`、`save_lib`。

### 关键 app option 基线

库/工艺相关的 option 前缀（用 `fc_doc.py opt <前缀>` 列全部）：

```bash
python3 scripts/fc_doc.py opt "library."
python3 scripts/fc_doc.py opt "tech."
python3 scripts/fc_doc.py opt "parasitic."
```

**不要凭记忆写 option 名**，尤其 `library.*` 与 `tech.*` 命名很细。

## 阶段 1：设计导入

### 导入顺序（FC 特有：elaborate 与 link 分离）

```tcl
# 1) 分析 Verilog（或用 read_verilog 直接读入）
analyze -format verilog -library work rtl/*.v      # 若走 analyze 路线

# 2) 构建设计（elaborate 而非 link_design）
elaborate <template_name> -architecture <arch> -hdl_library <lib>

# 或直接读网表
read_verilog <file>

# 3) 解析引用（link_block 而非 link_design）
link_block -force

# 4) 约束
read_sdc <file.sdc>
```

**这是 FC 与 DC 最大的差异点。** FC 中 `link_design` 不存在，
`elaborate` 负责 build，`link_block` 负责 resolve references。

- `elaborate` 参数：`template_name`、`-architecture`、`-hdl_library`、`-parameters`
- `link_block` 参数：`-force`、`-rebind | -incremental`、`-verbose`、`block_name`

`link_block -force` 在 block 已 link 时强制重链；`-rebind` 用当前 ref_lib
重绑所有引用（改库版本后必用）。

### 导入后的门禁检查

| 检查项 | 方法 | 判据 |
|---|---|---|
| 无 unresolved reference | `link_block -verbose`，看警告 | 零 unresolved |
| 无 black box / 空 module | EMS `PRSN` 组设计统计 | blackbox=0，emptymodule 合理 |
| 时序约束语法正确 | `check_timing` | 无 unconstrained endpoint 意外项 |
| SDC 正确读入 | `report_clocks`、`write_sdc` 往返比对 | clock 数与被约束对象匹配 |

`PRSN-001` 是设计统计消息（leaf cells / macros / black boxes / die bbox 等），
用 `fc_doc.py msg PRSN-001` 查看模板字段。

### 常见问题

**约束读入后时序全为 0 / 无路径**
先 `check_timing`，再确认 clock 是否真的定义（`report_clocks`）。
SDC 中的 reference 名称需与 link 后网表一致——`link_block -rebind` 后要重新读 SDC。

**elaborate 报 template 找不到**
`hdl_library` 未设置或 analyze 未发生。检查 `-hdl_library`，默认库名是 `default`。

**层次化设计 block 未 link**
对每个 block 单独 `current_block` + `link_block -force`，不要依赖自动链接。

---

所有命令名均经 `fc_doc.py cmd` 核实。若版本不同，先用 `fc_doc.py find <名>` 验证。
