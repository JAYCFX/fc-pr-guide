#!/bin/bash
# ============================================================================
# fc_env_check.sh - Fusion Compiler 环境诊断
#
# 检查: fc_shell 可执行性 / 关键共享库 / license 环境变量 / 文档与库路径 /
#       基准 NDM 库存在性。只读, 不运行工具, 不修改任何文件。
#
# 用法: bash fc_env_check.sh [--fc-root <安装根目录>]
# ============================================================================

set -u

# 默认从 PATH 或已知安装位置探测
FC_ROOT="${FC_ROOT:-}"
if [ -z "$FC_ROOT" ]; then
    # 从 PATH 里找 fc_shell
    FC_SHELL=$(command -v fc_shell 2>/dev/null)
    if [ -n "$FC_SHELL" ]; then
        FC_ROOT=$(cd "$(dirname "$FC_SHELL")/.." && pwd)
    else
        # 常见安装位置
        for cand in \
            /local/eda/synopsys/fusioncompiler/* \
            /opt/synopsys/fusioncompiler/* \
            /eda/synopsys/fusioncompiler/* ; do
            [ -d "$cand/bin" ] && FC_ROOT="$cand" && break
        done
    fi
fi

pass=0; warn=0; fail=0
note()  { printf "  [OK]      %s\n" "$1";   pass=$((pass+1)); }
warnf() { printf "  [WARN]    %s\n" "$1";   warn=$((warn+1)); }
failf() { printf "  [FAIL]    %s\n" "$1";   fail=$((fail+1)); }

echo "==============================================="
echo " FC 环境诊断  $(date '+%Y-%m-%d %H:%M:%S')"
echo "==============================================="

# ---- 1. 安装位置 ----
echo ""
echo "## 1. 安装目录"
if [ -n "$FC_ROOT" ] && [ -d "$FC_ROOT" ]; then
    note "FC_ROOT = $FC_ROOT"
    VER=$(basename "$FC_ROOT")
    # 尝试取版本号
    if expr "$VER" : 'X-[0-9]' >/dev/null 2>&1; then
        note "版本目录: $VER"
    else
        warnf "版本目录命名非标准: $VER (期望 X-2025.06-SP* 形式)"
    fi
else
    failf "找不到 FC 安装目录 (设置 FC_ROOT 或检查 /local/eda/synopsys/fusioncompiler)"
    FC_ROOT=""
fi

# ---- 2. 可执行文件 ----
echo ""
echo "## 2. 可执行文件"
if [ -n "$FC_ROOT" ]; then
    for exe in fc_shell fc_common_shell; do
        if [ -x "$FC_ROOT/bin/$exe" ]; then
            note "bin/$exe 存在且可执行"
        else
            warnf "bin/$exe 缺失或不可执行"
        fi
    done
else
    failf "跳过 (无安装目录)"
fi

# ---- 3. 关键共享库 (常见缺失项) ----
echo ""
echo "## 3. 关键共享库 (本机实际缺失检测)"
LDDIR="$(pwd)/.fc_env_tmp"
rm -rf "$LDDIR"; mkdir -p "$LDDIR"
if [ -n "$FC_ROOT" ] && [ -x "$FC_ROOT/bin/fc_shell" ]; then
    # ldd 输出中 not found 的行
    ldd "$FC_ROOT/bin/fc_shell" 2>/dev/null | grep -i "not found" > "$LDDIR/ldd_missing.txt" || true
    MISS=$(wc -l < "$LDDIR/ldd_missing.txt")
    if [ "$MISS" -eq 0 ]; then
        note "fc_shell 依赖的共享库全部解析"
    else
        warnf "fc_shell 有 $MISS 个共享库未解析:"
        sed 's/^/        /' "$LDDIR/ldd_missing.txt" | head -10
    fi
    # 选择二进制 (有的版本用 linux64/linuxaarch64 目录下的真正二进制)
    if [ -d "$FC_ROOT/linux64" ]; then
        note "linux64 运行环境目录存在"
    fi
else
    warnf "跳过 ldd 检查 (无 fc_shell)"
fi

# ---- 4. License 环境变量 ----
echo ""
echo "## 4. License"
for v in SNPSLMD_LICENSE_FILE SNPS_LICENSE_FILE LM_LICENSE_FILE MGLS_LICENSE_FILE; do
    val="${!v:-}"
    if [ -n "$val" ]; then
        note "$v = $val"
    else
        warnf "$v 未设置 (通常至少需要 SNPSLMD_LICENSE_FILE 或 SNPS_LICENSE_FILE)"
    fi
done
# 常见 SNPSLMD 端口扫描 (可选, 快速)
# 支持两种格式: port@host 与 port@host:failover / host:port
SNPSVAL="$SNPSLMD_LICENSE_FILE"
if [ -n "$SNPSVAL" ]; then
    case "$SNPSVAL" in
        *@*)
            # port@host 或 port@host:failover
            PORT="${SNPSVAL%%@*}"
            HOSTPORT="${SNPSVAL#*@}"
            HOST="${HOSTPORT%%:*}"
            ;;
        *:*)
            # host:port
            HOST="${SNPSVAL%%:*}"
            PORT="${SNPSVAL##*:}"
            ;;
        *)
            HOST=""; PORT=""
            ;;
    esac
    if [ -n "$HOST" ] && [ -n "$PORT" ] && [ "$PORT" = "$PORT" ] && [ -n "$(echo "$PORT" | grep -E '^[0-9]+$')" ]; then
        (exec 3<>/dev/tcp/$HOST/$PORT) 2>/dev/null && {
            exec 3>&- 3<&-
            note "license 服务器 $HOST:$PORT TCP 可达 ($SNPSVAL)"
        } || {
            warnf "license 服务器 $HOST:$PORT 不可达 (防火墙/服务未起?) -> $SNPSVAL"
        }
    else
        warnf "license 变量无法解析: $SNPSVAL (期望 port@host 或 host:port)"
    fi
fi

# ---- 5. 文档 ----
echo ""
echo "## 5. 文档 (skill 检索依赖)"
if [ -n "$FC_ROOT" ]; then
    DOC="$FC_ROOT/doc/FC/man/htmlView/command"
    if [ -d "$DOC" ]; then
        N=$(ls "$DOC" | wc -l)
        note "命令手册存在: $N 条命令 ($DOC)"
    else
        failf "命令手册目录缺失: $DOC (检索器将不可用)"
    fi
    if [ -d "$FC_ROOT/doc/FC/ems" ]; then
        NG=$(ls "$FC_ROOT/doc/FC/ems" | wc -l)
        note "EMS 消息库存在: $NG 组"
    else
        warnf "EMS 消息库目录缺失: $FC_ROOT/doc/FC/ems"
    fi
fi

# ---- 6. 库 (NDM) ----
echo ""
echo "## 6. 参考库 / NDM"
if [ -n "$FC_ROOT" ]; then
    # 库通常在 lib/ 或安装外; 检查典型的 .ndm 搜索目录
    NDM_DIRS=$(find /local/eda/synopsys/fusioncompiler*/ -maxdepth 2 -name "*.ndm" -o -maxdepth 2 -name "lib" 2>/dev/null | head -5)
    if [ -n "$NDM_DIRS" ]; then
        note "找到潜在库目录: $(echo "$NDM_DIRS" | tr '\n' ' ')"
    else
        warnf "安装树内未见 .ndm/库目录 (工艺库通常由项目单独提供, 属正常)"
    fi
    # .synopsys 配置文件
    for f in ~/.synopsys_fc.setup ~/.snps_icc2.setup; do
        [ -f "$f" ] && note "启动脚本存在: $f" || warnf "启动脚本缺失: $f (fc_shell 会用默认配置)"
    done
fi

# ---- 汇总 ----
echo ""
echo "==============================================="
printf " 汇总: 通过 %d | 警告 %d | 失败 %d\n" "$pass" "$warn" "$fail"
if [ "$fail" -gt 0 ]; then
    echo "  存在 FAIL 项, 建议先解决再跑 FC。"
elif [ "$warn" -gt 0 ]; then
    echo "  存在 WARN 项, 通常不阻塞运行, 但建议核对。"
else
    echo "  环境基本健康。"
fi
echo "==============================================="
rm -rf "$LDDIR"
exit $([ "$fail" -gt 0 ] && echo 1 || echo 0)
