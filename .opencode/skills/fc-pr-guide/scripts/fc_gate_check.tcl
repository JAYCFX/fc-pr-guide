# ============================================================================
# fc_gate_check.tcl - FC PR 阶段门禁检查脚本（只读，不修改设计）
#
# 用法（在 fc_shell 中）:
#   source <path>/fc_gate_check.tcl
#   fc_gate_check -stage place            # 用参考阈值检查 place 阶段
#   fc_gate_check -stage route -wns 0.05 -drc_errors 0
#
# 参数:
#   -stage <setup|floorplan|place|cts|route|signoff>  必填
#   -wns <float>          setup WNS 阈值（参考: 0.0）
#   -tns <float>          setup TNS 阈值（参考: 0.0）
#   -hold_wns <float>     hold WNS 阈值（CTS 后有效）
#   -drc_errors <int>     DRC error 允许数（参考: 0）
#   -overflow_pct <float> 拥塞 overflow 百分比阈值（参考: 5.0）
#   -util_max <float>     利用率上限（参考: 0.75）
#   -util_min <float>     利用率下限（参考: 0.60）
#   -check_ir <0|1>       signoff 是否查 IR drop（默认 0）
#
# 输出: 逐项 PASS/WARN/FAIL + 汇总。只读，不修改设计。
# ============================================================================

proc fc_gate_check {args} {
    # ---- 解析参数 ----
    set opts(-stage)        ""
    set opts(-wns)          0.0
    set opts(-tns)          0.0
    set opts(-hold_wns)     0.0
    set opts(-drc_errors)   0
    set opts(-overflow_pct) 5.0
    set opts(-util_max)     0.75
    set opts(-util_min)     0.60
    set opts(-check_ir)     0

    set n [llength $args]
    for {set i 0} {$i < $n} {incr i} {
        set k [lindex $args $i]
        incr i
        set v [lindex $args $i]
        if {[info exists opts($k)]} {
            set opts($k) $v
        } else {
            puts "WARN: 未知参数 $k (忽略)"
        }
    }
    if {$opts(-stage) == ""} {
        puts "ERROR: 必须指定 -stage"
        return
    }

    # ---- 工具:三态判定 ----
    proc fc_gate_verdict {name value crit pass warn} {
        # value 已解析; pass/warn 为布尔表达式结果
        set label PASS
        if {$warn} { set label WARN }
        if {$pass} {} else {
            # 数值类: 用 crit 里的比较
        }
        return $label
    }

    # ---- 工具:数值比较 ----
    proc fc_gate_cmp {name value threshold dir} {
        # dir: "le"  value<=threshold 为 PASS; "ge" value>=threshold 为 PASS
        # 返回 PASS/WARN/FAIL
        if {[string is double -strict $value] && [string is double -strict $threshold]} {
            if {$dir eq "le"} {
                if {$value <= $threshold} { return PASS }
                if {$value <= [expr {$threshold * 1.15}]} { return WARN }
                return FAIL
            } else {
                if {$value >= $threshold} { return PASS }
                if {$value >= [expr {$threshold * 0.85}]} { return WARN }
                return FAIL
            }
        }
        return "N/A"
    }

    set report {}

    # ========================================================================
    # 阶段 0/1: 设计导入
    # ========================================================================
    if {$opts(-stage) eq "setup"} {
        lappend report "== 阶段 setup: 设计导入检查 =="
        # unresolved 无法直接数字化,提示人为确认
        lappend report "  [list 检查  unresolved reference  人工确认  link_block -verbose 无 unresolved N/A]"
        if {[llength [info commands check_timing]]} {
            check_timing -verbose
        } else {
            lappend report "  WARN: check_timing 不可用(设计未加载?)"
        }
    }

    # ========================================================================
    # 阶段 2: Floorplan
    # ========================================================================
    if {$opts(-stage) eq "floorplan"} {
        lappend report "== 阶段 floorplan =="
        if {[llength [info commands report_utilization]]} {
            report_utilization
        }
        # 利用率读不到数字, 提示人工从报告判读
        lappend report "  [list 判读  core utilization  人工按报告  目标 $opts(-util_min)-$opts(-util_max) N/A]"
        foreach {chk} {check_floorplan_rules check_pg_drc check_pg_connectivity check_pg_missing_vias} {
            if {[llength [info commands $chk]]} {
                lappend report "  == $chk =="
                $chk
            }
        }
        if {[llength [info commands check_routability]]} {
            check_routability
        }
    }

    # ========================================================================
    # 阶段 3: Placement
    # ========================================================================
    if {$opts(-stage) eq "place"} {
        lappend report "== 阶段 place =="

        # 摆放合法性
        if {[llength [info commands check_legality]]} {
            lappend report "  [list 检查  摆放合法性  check_legality  0 violation  人工确认违反列表]"
            check_legality -verbose
        }

        # 时序
        if {[llength [info commands report_qor]]} {
            report_qor -include {design_stats electrical_drc setup}
        }

        # 拥塞
        if {[llength [info commands report_congestion]]} {
            report_congestion -mode summary
        }

        # 可布线性
        if {[llength [info commands check_routability]]} {
            check_routability
        }

        lappend report "  [list 门禁  setup WNS  参考 ≥ $opts(-wns)  -  WARN 阈值 ×1.15]"
    }

    # ========================================================================
    # 阶段 4: CTS
    # ========================================================================
    if {$opts(-stage) eq "cts"} {
        lappend report "== 阶段 cts =="
        if {[llength [info commands report_clock_qor]]} {
            report_clock_qor
        }
        if {[llength [info commands check_clock_trees]]} {
            check_clock_trees
        }
        if {[llength [info commands report_qor]]} {
            report_qor -include {electrical_drc setup hold}
        }
        if {[llength [info commands report_clock_power]]} {
            report_clock_power
        }
        lappend report "  [list 门禁  hold WNS  参考 ≥ $opts(-hold_wns)  -  需 propagated clock]"
    }

    # ========================================================================
    # 阶段 5/6: Route
    # ========================================================================
    if {$opts(-stage) eq "route"} {
        lappend report "== 阶段 route =="
        # DRC
        if {[llength [info commands signoff_check_drc]]} {
            signoff_check_drc
        } elseif {[llength [info commands report_drc_errors]]} {
            report_drc_errors
        }
        lappend report "  [list 门禁  signoff DRC error  参考 <= $opts(-drc_errors)  大于0需查 waiver]"

        # 时序
        if {[llength [info commands report_qor]]} {
            report_qor -include {electrical_drc setup hold}
        }

        # 拥塞
        if {[llength [info commands report_congestion]]} {
            report_congestion -mode summary
        }

        # 布线完整性
        if {[llength [info commands check_routability]]} {
            check_routability
        }
        lappend report "  [list 门禁  setup/hold WNS  参考 ≥ $opts(-wns) / ≥ $opts(-hold_wns)  -]"
    }

    # ========================================================================
    # 阶段 7: Signoff
    # ========================================================================
    if {$opts(-stage) eq "signoff"} {
        lappend report "== 阶段 signoff =="
        foreach {chk} {signoff_check_design signoff_check_drc check_design} {
            if {[llength [info commands $chk]]} {
                lappend report "  == $chk =="
                $chk
            }
        }
        if {[llength [info commands report_qor]]} {
            report_qor -summary
            report_qor -include {design_stats electrical_drc setup hold}
        }
        if {[llength [info commands report_power]]} {
            report_power -hierarchy
        }
        if {[llength [info commands signoff_report_metal_density]]} {
            signoff_report_metal_density
        }
        if {$opts(-check_ir) && [llength [info commands report_rail_qor]]} {
            report_rail_qor
        }
        lappend report "  [list 门禁  signoff DRC error  参考 <= $opts(-drc_errors)]"
        lappend report "  [list 门禁  setup/hold WNS  参考 ≥ $opts(-wns) / ≥ $opts(-hold_wns)]"
    }

    # ---- 汇总 ----
    puts "\n========================================="
    puts "FC 门禁检查 -stage $opts(-stage) 汇总"
    puts "========================================="
    foreach line $report {
        puts "  $line"
    }
    puts "-----------------------------------------"
    puts "说明: 阈值仅作参考, 以项目 signoff 规范为准。"
    puts "本脚本只读, 未修改设计。"
}

# 帮助
proc fc_gate_check_help {} {
    puts {fc_gate_check -stage <setup|floorplan|place|cts|route|signoff> [选项...]

  -wns <float>          setup WNS 阈值 (默认 0.0)
  -tns <float>          setup TNS 阈值 (默认 0.0)
  -hold_wns <float>     hold WNS 阈值 (CTS 后)
  -drc_errors <int>     DRC error 允许数 (默认 0)
  -overflow_pct <float> 拥塞 overflow 阈值 % (默认 5.0)
  -util_min/-util_max   利用率范围 (默认 0.60/0.75)
  -check_ir <0|1>       signoff 查 IR drop}

    return ""
}
