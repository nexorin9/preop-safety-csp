"""
批量分析页面 - 上传 CSV 文件批量分析多个患者的术前检验数据
"""

import sys
from pathlib import Path

# 将项目根目录添加到 Python 路径
PROJECT_ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

import streamlit as st
import json
from datetime import datetime

from src.engine import PreopSafetyEngine


def get_engine() -> PreopSafetyEngine:
    """获取或初始化分析引擎"""
    if st.session_state.engine is None:
        from src.config import (
            DEFAULT_RULES_FILE,
            DEFAULT_FIELD_MAPPING_FILE,
            DEFAULT_SOLVER_TIMEOUT_SECONDS,
        )
        st.session_state.engine = PreopSafetyEngine(
            rules_file=st.session_state.get("rules_file", str(DEFAULT_RULES_FILE)),
            field_mapping_file=st.session_state.get("field_mapping_file", str(DEFAULT_FIELD_MAPPING_FILE)),
            solver_timeout=st.session_state.get("solver_timeout", DEFAULT_SOLVER_TIMEOUT_SECONDS),
            use_color=False,
        )
    return st.session_state.engine


def render_risk_distribution_chart(risk_distribution):
    """渲染风险分布饼图"""
    if not risk_distribution:
        st.info("暂无数据")
        return

    labels = []
    values = []
    colors = []

    if risk_distribution.get("GREEN", 0) > 0:
        labels.append("🟢 安全 (GREEN)")
        values.append(risk_distribution["GREEN"])
        colors.append("#28a745")
    if risk_distribution.get("YELLOW", 0) > 0:
        labels.append("🟡 警告 (YELLOW)")
        values.append(risk_distribution["YELLOW"])
        colors.append("#ffc107")
    if risk_distribution.get("RED", 0) > 0:
        labels.append("🔴 危险 (RED)")
        values.append(risk_distribution["RED"])
        colors.append("#dc3545")

    if not labels:
        st.info("暂无风险分布数据")
        return

    import plotly.express as px
    fig = px.pie(
        names=labels,
        values=values,
        title="风险等级分布",
        color=labels,
        color_discrete_map={
            "🟢 安全 (GREEN)": "#28a745",
            "🟡 警告 (YELLOW)": "#ffc107",
            "🔴 危险 (RED)": "#dc3545",
        },
    )
    fig.update_layout(
        font=dict(size=14),
        margin=dict(t=50, b=50, l=50, r=50),
    )
    st.plotly_chart(fig, use_container_width=True)


def render_top_violations(top_violations):
    """渲染高频禁忌项柱状图"""
    if not top_violations:
        st.info("暂无禁忌项数据")
        return

    import plotly.express as px

    names = [v["rule_name"] for v in top_violations]
    counts = [v["count"] for v in top_violations]

    # 截断过长的规则名称
    names = [n[:30] + "..." if len(n) > 30 else n for n in names]

    fig = px.bar(
        x=counts,
        y=names,
        orientation="h",
        title="高频禁忌项 TOP 10",
        labels={"x": "出现次数", "y": "禁忌规则"},
        color=counts,
        color_continuous_scale="Reds",
    )
    fig.update_layout(
        font=dict(size=12),
        margin=dict(t=50, b=50, l=150, r=50),
        yaxis=dict(autorange="reversed"),
    )
    st.plotly_chart(fig, use_container_width=True)


def render_results_table(results, errors):
    """渲染批量分析结果表格"""
    if not results and not errors:
        return

    st.markdown("### 📋 分析结果详情")

    # 显示错误信息
    if errors:
        with st.expander(f"⚠️ 错误记录 ({len(errors)} 条)"):
            for err in errors:
                st.error(f"患者 {err.get('patient_id', '未知')} : {err.get('error', '未知错误')}")

    # 显示结果表格
    if results:
        table_data = []
        for r in results:
            risk_emoji = {
                "GREEN": "🟢",
                "YELLOW": "🟡",
                "RED": "🔴",
            }.get(r.get("risk_level", "UNKNOWN"), "❓")

            critical_count = r.get("critical_count", 0)
            warning_count = r.get("warning_count", 0)

            table_data.append({
                "患者ID": r.get("patient_id", ""),
                "风险等级": f"{risk_emoji} {r.get('risk_level', 'UNKNOWN')}",
                "严重冲突": critical_count,
                "警告项": warning_count,
                "分析时间": r.get("analysis_time", "")[:19] if r.get("analysis_time") else "",
            })

        st.dataframe(
            table_data,
            use_container_width=True,
            hide_index=True,
        )


def download_json_lines(results, errors):
    """生成 JSON Lines 格式下载数据"""
    lines = []
    for r in results:
        lines.append(json.dumps(r, ensure_ascii=False))
    for e in errors:
        lines.append(json.dumps(e, ensure_ascii=False))
    return "\n".join(lines)


def download_summary_csv(batch_result):
    """生成汇总 CSV 下载数据"""
    import csv
    import io

    output = io.StringIO()
    writer = csv.writer(output)

    writer.writerow(["术前安全分析 - 批量汇总报告"])
    writer.writerow(["生成时间", datetime.now().strftime("%Y-%m-%d %H:%M:%S")])
    writer.writerow([])

    writer.writerow(["统计摘要"])
    writer.writerow(["总患者数", batch_result.get("total_patients", 0)])
    writer.writerow(["成功分析", batch_result.get("analyzed_count", 0)])
    writer.writerow(["分析失败", batch_result.get("error_count", 0)])
    writer.writerow([])

    writer.writerow(["风险分布"])
    risk_dist = batch_result.get("risk_distribution", {})
    writer.writerow(["🟢 绿色 (GREEN)", risk_dist.get("GREEN", 0)])
    writer.writerow(["🟡 黄色 (YELLOW)", risk_dist.get("YELLOW", 0)])
    writer.writerow(["🔴 红色 (RED)", risk_dist.get("RED", 0)])
    writer.writerow([])

    writer.writerow(["高频禁忌项 TOP 10"])
    writer.writerow(["规则名称", "出现次数"])
    for v in batch_result.get("top_violations", []):
        writer.writerow([v["rule_name"], v["count"]])

    return output.getvalue()


def render():
    """渲染批量分析页面"""
    st.markdown("## 📊 批量分析")
    st.markdown("上传包含多个患者数据的 CSV 文件，系统将批量分析并生成统计摘要。")
    st.divider()

    # 获取引擎
    try:
        engine = get_engine()
    except Exception as e:
        st.error(f"引擎初始化失败: {e}")
        st.info("请在侧边栏「应用配置」中检查规则文件和字段映射文件路径是否正确。")
        return

    # CSV 格式说明
    with st.expander("📄 CSV 文件格式要求"):
        st.markdown("""
        **必填字段：**
        - `patient_id` - 患者唯一标识符

        **可选字段（患者信息）：**
        - `name` - 姓名
        - `age` - 年龄
        - `gender` - 性别
        - `surgery_type` - 拟施手术类型
        - `anesthesia_type` - 麻醉方式

        **检验指标字段：**
        - 血常规：`Hb`（血红蛋白）、`WBC`（白细胞）、`PLT`（血小板）
        - 凝血功能：`PT`（凝血酶原时间）、`APTT`、`FBG`（纤维蛋白原）
        - 肾功能：`Cr`（肌酐）、`BUN`（尿素氮）
        - 电解质：`K`（血钾）、`Na`（血钠）、`Cl`（血氯）
        - 血糖：`GLU`
        - 肝功能：`ALT`、`AST`、`Alb`（白蛋白）、`TBiL`（总胆红素）
        - 文字结论：`ECG_conclusion`（心电图结论）、`Chest_Xray_conclusion`（胸片结论）

        **默认手术类型：** 如果 CSV 中未指定手术类型，将使用下方选择的默认类型。
        """)

    # 文件上传和配置
    col_upload, col_config = st.columns([2, 1])

    with col_upload:
        uploaded_file = st.file_uploader(
            "📤 上传患者数据 CSV 文件",
            type=["csv"],
            help="支持包含多个患者检验数据的 CSV 文件",
        )

    with col_config:
        default_surgery_type = st.selectbox(
            "默认手术类型",
            options=[
                "心脏手术", "神经外科手术", "骨科手术", "普外科手术",
                "泌尿外科手术", "胸外科手术", "妇产科手术", "眼科手术",
                "耳鼻喉科手术", "口腔颌面手术", "血管外科手术",
                "肝胆外科手术", "胃肠外科手术", "甲状腺/乳腺手术", "其他手术",
            ],
            index=0,
        )

        default_anesthesia_type = st.selectbox(
            "默认麻醉方式",
            options=["全身麻醉", "椎管内麻醉", "神经阻滞麻醉", "局部麻醉", "复合麻醉", "其他"],
            index=0,
        )

        urgency = st.selectbox(
            "手术紧迫性",
            options=["择期", "限期", "急诊"],
            index=0,
        )

    # 分析按钮
    col_btn1, col_btn2 = st.columns([1, 3])
    with col_btn1:
        analyze_button = st.button(
            "🚀 开始批量分析",
            type="primary",
            use_container_width=True,
        )

    # 存储批量结果到 session_state
    if "batch_result" not in st.session_state:
        st.session_state.batch_result = None

    # 执行批量分析
    if analyze_button and uploaded_file is not None:
        # 读取 CSV 文件
        import pandas as pd
        from io import StringIO

        try:
            csv_content = uploaded_file.getvalue().decode("utf-8")
            df = pd.read_csv(StringIO(csv_content))

            if df.empty:
                st.error("⚠️ CSV 文件为空")
                return

            # 保存 CSV 到临时文件
            import tempfile
            with tempfile.NamedTemporaryFile(mode="w", suffix=".csv", delete=False, encoding="utf-8") as f:
                f.write(csv_content)
                temp_csv_path = f.name

            # 显示进度条
            progress_bar = st.progress(0)
            status_text = st.empty()

            with st.spinner("正在批量分析患者数据..."):
                try:
                    batch_result = engine.analyze_batch(
                        csv_path=temp_csv_path,
                        surgery_type=default_surgery_type,
                        anesthesia_type=default_anesthesia_type,
                        urgency=urgency,
                        show_progress=True,
                    )

                    # 存储结果
                    st.session_state.batch_result = batch_result

                    status_text.markdown("✅ 批量分析完成！")
                    progress_bar.progress(100)

                except Exception as e:
                    st.error(f"❌ 批量分析失败: {e}")
                    progress_bar.empty()
                    status_text.empty()
                    return
                finally:
                    # 清理临时文件
                    import os
                    try:
                        os.unlink(temp_csv_path)
                    except Exception:
                        pass

        except Exception as e:
            st.error(f"❌ 读取 CSV 文件失败: {e}")
            return

    # 显示批量分析结果
    if st.session_state.batch_result:
        batch_result = st.session_state.batch_result

        st.divider()
        st.markdown("## 📈 分析结果统计")

        # 统计卡片
        col1, col2, col3, col4 = st.columns(4)
        with col1:
            st.metric("总患者数", batch_result.get("total_patients", 0))
        with col2:
            st.metric("成功分析", batch_result.get("analyzed_count", 0))
        with col3:
            st.metric("分析失败", batch_result.get("error_count", 0))
        with col4:
            green = batch_result.get("risk_distribution", {}).get("GREEN", 0)
            safe_rate = (green / batch_result.get("analyzed_count", 1)) * 100 if batch_result.get("analyzed_count", 0) > 0 else 0
            st.metric("安全率", f"{safe_rate:.1f}%")

        # 风险分布和禁忌项图表
        col_chart1, col_chart2 = st.columns(2)

        with col_chart1:
            st.markdown("### 🎯 风险分布")
            render_risk_distribution_chart(batch_result.get("risk_distribution", {}))

        with col_chart2:
            st.markdown("### ⚠️ 高频禁忌项")
            render_top_violations(batch_result.get("top_violations", []))

        # 结果详情表格
        st.divider()
        render_results_table(
            batch_result.get("results", []),
            batch_result.get("errors", [])
        )

        # 导出按钮
        st.divider()
        st.markdown("## 📥 导出批量结果")

        col_export1, col_export2, col_export3 = st.columns(3)

        with col_export1:
            # JSON Lines 下载
            json_lines_data = download_json_lines(
                batch_result.get("results", []),
                batch_result.get("errors", [])
            )
            st.download_button(
                label="📋 下载 JSON Lines",
                data=json_lines_data,
                file_name=f"batch_results_{datetime.now().strftime('%Y%m%d_%H%M%S')}.jsonl",
                mime="application/json",
                use_container_width=True,
            )

        with col_export2:
            # CSV 汇总下载
            summary_csv = download_summary_csv(batch_result)
            st.download_button(
                label="📊 下载汇总 CSV",
                data=summary_csv,
                file_name=f"batch_summary_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv",
                mime="text/csv",
                use_container_width=True,
            )

        with col_export3:
            # 完整结果 JSON 下载
            full_json = json.dumps(batch_result, ensure_ascii=False, indent=2, default=str)
            st.download_button(
                label="📦 下载完整结果 JSON",
                data=full_json,
                file_name=f"batch_full_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json",
                mime="application/json",
                use_container_width=True,
            )

        # 清空结果按钮
        if st.button("🗑️ 清空结果", type="secondary"):
            st.session_state.batch_result = None
            st.rerun()