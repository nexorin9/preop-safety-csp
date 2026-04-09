"""
数据仪表盘页面 - 展示历史分析数据的统计仪表盘
"""

import sys
from pathlib import Path

# 将项目根目录添加到 Python 路径
PROJECT_ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

import streamlit as st
import json
from datetime import datetime
from collections import defaultdict


def load_results_from_jsonl(jsonl_content: str) -> list:
    """从 JSON Lines 格式加载分析结果"""
    results = []
    for line in jsonl_content.strip().split("\n"):
        if line:
            try:
                results.append(json.loads(line))
            except json.JSONDecodeError:
                continue
    return results


def calculate_risk_distribution(results: list) -> dict:
    """计算风险分布"""
    distribution = {"GREEN": 0, "YELLOW": 0, "RED": 0}
    for r in results:
        risk = r.get("risk_level", "UNKNOWN")
        if risk in distribution:
            distribution[risk] += 1
    return distribution


def calculate_top_violations(results: list, top_n: int = 10) -> list:
    """统计高频禁忌项"""
    violation_counts = defaultdict(int)
    for r in results:
        for v in r.get("violations", []):
            rule_name = v.get("rule_name", "未知规则")
            violation_counts[rule_name] += 1

    # 按出现次数排序
    sorted_violations = sorted(
        violation_counts.items(),
        key=lambda x: x[1],
        reverse=True
    )[:top_n]

    return [{"rule_name": name, "count": count} for name, count in sorted_violations]


def calculate_department_distribution(results: list) -> dict:
    """按科室统计风险分布"""
    dept_stats = defaultdict(lambda: {"GREEN": 0, "YELLOW": 0, "RED": 0})
    for r in results:
        dept = r.get("department", "未知科室")
        risk = r.get("risk_level", "UNKNOWN")
        if risk in dept_stats[dept]:
            dept_stats[dept][risk] += 1
    return dict(dept_stats)


def calculate_surgery_type_distribution(results: list) -> dict:
    """按手术类型统计风险分布"""
    surgery_stats = defaultdict(lambda: {"GREEN": 0, "YELLOW": 0, "RED": 0})
    for r in results:
        surgery = r.get("surgery_type", "未知手术")
        risk = r.get("risk_level", "UNKNOWN")
        if risk in surgery_stats[surgery]:
            surgery_stats[surgery][risk] += 1
    return dict(surgery_stats)


def calculate_time_trend(results: list) -> list:
    """按时间统计风险趋势（按分析时间的小时）"""
    time_stats = defaultdict(lambda: {"GREEN": 0, "YELLOW": 0, "RED": 0})
    for r in results:
        analysis_time = r.get("analysis_time", "")
        if analysis_time:
            try:
                # 提取小时或日期
                if "T" in analysis_time:
                    dt = datetime.fromisoformat(analysis_time.replace("Z", "+00:00"))
                    key = dt.strftime("%m-%d %H:00")
                else:
                    key = analysis_time[:13]  # 取前13个字符 yyyy-mm-dd HH
                risk = r.get("risk_level", "UNKNOWN")
                if risk in time_stats[key]:
                    time_stats[key][risk] += 1
            except Exception:
                continue

    # 排序
    sorted_times = sorted(time_stats.keys())
    return [{"time": t, **time_stats[t]} for t in sorted_times]


def render_risk_distribution_pie(distribution: dict):
    """渲染风险分布饼图"""
    labels = []
    values = []
    colors = []

    if distribution.get("GREEN", 0) > 0:
        labels.append("🟢 安全 (GREEN)")
        values.append(distribution["GREEN"])
        colors.append("#28a745")
    if distribution.get("YELLOW", 0) > 0:
        labels.append("🟡 警告 (YELLOW)")
        values.append(distribution["YELLOW"])
        colors.append("#ffc107")
    if distribution.get("RED", 0) > 0:
        labels.append("🔴 危险 (RED)")
        values.append(distribution["RED"])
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


def render_top_violations_bar(top_violations: list):
    """渲染高频禁忌项柱状图"""
    if not top_violations:
        st.info("暂无禁忌项数据")
        return

    import plotly.express as px

    names = [v["rule_name"] for v in top_violations]
    counts = [v["count"] for v in top_violations]

    # 截断过长的规则名称
    names = [n[:25] + "..." if len(n) > 25 else n for n in names]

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


def render_department_chart(dept_stats: dict):
    """渲染按科室分组的风险分布"""
    if not dept_stats:
        st.info("暂无科室分布数据")
        return

    import plotly.express as px

    departments = []
    greens = []
    yellows = []
    reds = []

    for dept, stats in sorted(dept_stats.items()):
        departments.append(dept[:15] + "..." if len(dept) > 15 else dept)
        greens.append(stats.get("GREEN", 0))
        yellows.append(stats.get("YELLOW", 0))
        reds.append(stats.get("RED", 0))

    chart_data = {
        "科室": departments,
        "🟢 安全": greens,
        "🟡 警告": yellows,
        "🔴 危险": reds,
    }

    fig = px.bar(
        chart_data,
        x="科室",
        y=["🟢 安全", "🟡 警告", "🔴 危险"],
        title="科室风险分布",
        color_discrete_map={
            "🟢 安全": "#28a745",
            "🟡 警告": "#ffc107",
            "🔴 危险": "#dc3545",
        },
        barmode="stack",
    )
    fig.update_layout(
        font=dict(size=12),
        margin=dict(t=50, b=100, l=50, r=50),
        xaxis_tickangle=-45,
        legend_title="风险等级",
    )
    st.plotly_chart(fig, use_container_width=True)


def render_surgery_type_chart(surgery_stats: dict):
    """渲染按手术类型分组的风险分布"""
    if not surgery_stats:
        st.info("暂无手术类型分布数据")
        return

    import plotly.express as px

    surgeries = []
    greens = []
    yellows = []
    reds = []

    for surgery, stats in sorted(surgery_stats.items()):
        surgeries.append(surgery[:12] + "..." if len(surgery) > 12 else surgery)
        greens.append(stats.get("GREEN", 0))
        yellows.append(stats.get("YELLOW", 0))
        reds.append(stats.get("RED", 0))

    chart_data = {
        "手术类型": surgeries,
        "🟢 安全": greens,
        "🟡 警告": yellows,
        "🔴 危险": reds,
    }

    fig = px.bar(
        chart_data,
        x="手术类型",
        y=["🟢 安全", "🟡 警告", "🔴 危险"],
        title="手术类型风险分布",
        color_discrete_map={
            "🟢 安全": "#28a745",
            "🟡 警告": "#ffc107",
            "🔴 危险": "#dc3545",
        },
        barmode="stack",
    )
    fig.update_layout(
        font=dict(size=12),
        margin=dict(t=50, b=100, l=50, r=50),
        xaxis_tickangle=-45,
        legend_title="风险等级",
    )
    st.plotly_chart(fig, use_container_width=True)


def render_time_trend_line(time_trend: list):
    """渲染时间趋势折线图"""
    if not time_trend:
        st.info("暂无时间趋势数据")
        return

    import plotly.express as px

    times = [t["time"] for t in time_trend]
    greens = [t.get("GREEN", 0) for t in time_trend]
    yellows = [t.get("YELLOW", 0) for t in time_trend]
    reds = [t.get("RED", 0) for t in time_trend]

    chart_data = {
        "时间": times,
        "🟢 安全": greens,
        "🟡 警告": yellows,
        "🔴 危险": reds,
    }

    fig = px.line(
        chart_data,
        x="时间",
        y=["🟢 安全", "🟡 警告", "🔴 危险"],
        title="风险等级时间趋势",
        color_discrete_map={
            "🟢 安全": "#28a745",
            "🟡 警告": "#ffc107",
            "🔴 危险": "#dc3545",
        },
        markers=True,
    )
    fig.update_layout(
        font=dict(size=12),
        margin=dict(t=50, b=100, l=50, r=50),
        xaxis_tickangle=-45,
        legend_title="风险等级",
    )
    st.plotly_chart(fig, use_container_width=True)


def render():
    """渲染数据仪表盘页面"""
    st.markdown("## 📈 数据仪表盘")
    st.markdown("上传历史分析结果文件，查看风险分布统计和趋势分析。")
    st.divider()

    # 数据来源选择
    data_source = st.radio(
        "选择数据来源",
        options=["上传历史结果文件", "使用当前批量分析结果"],
        horizontal=True,
    )

    results = []

    if data_source == "上传历史结果文件":
        uploaded_file = st.file_uploader(
            "📤 上传 JSON Lines 格式的历史分析结果",
            type=["jsonl", "json"],
            help="批量分析生成的 JSON Lines 文件（.jsonl）或完整结果 JSON 文件",
        )

        if uploaded_file is not None:
            try:
                content = uploaded_file.getvalue().decode("utf-8")
                if uploaded_file.name.endswith(".jsonl"):
                    results = load_results_from_jsonl(content)
                else:
                    # 尝试作为完整 JSON 解析
                    full_data = json.loads(content)
                    if "results" in full_data:
                        results = full_data["results"]
                    elif isinstance(full_data, list):
                        results = full_data

                if not results:
                    st.warning("文件中未找到有效的分析结果数据")

            except Exception as e:
                st.error(f"读取文件失败: {e}")
    else:
        # 使用 session_state 中的批量分析结果
        if "batch_result" in st.session_state and st.session_state.batch_result:
            batch_result = st.session_state.batch_result
            results = batch_result.get("results", [])
            if not results:
                st.info("当前批量分析结果为空，请先执行批量分析")
        else:
            st.info("暂无批量分析结果，请先在「批量分析」页面执行分析")

    # 如果有数据，渲染仪表盘
    if results:
        # 计算统计数据
        risk_distribution = calculate_risk_distribution(results)
        top_violations = calculate_top_violations(results)
        dept_stats = calculate_department_distribution(results)
        surgery_stats = calculate_surgery_type_distribution(results)
        time_trend = calculate_time_trend(results)

        # 概览卡片
        st.markdown("### 📊 概览统计")
        col1, col2, col3, col4 = st.columns(4)

        total = len(results)
        green_count = risk_distribution.get("GREEN", 0)
        yellow_count = risk_distribution.get("YELLOW", 0)
        red_count = risk_distribution.get("RED", 0)

        with col1:
            st.metric("总分析数", total)
        with col2:
            st.metric("🟢 安全", green_count, delta=f"{green_count/total*100:.1f}%" if total > 0 else "0%")
        with col3:
            st.metric("🟡 警告", yellow_count, delta=f"{yellow_count/total*100:.1f}%" if total > 0 else "0%")
        with col4:
            st.metric("🔴 危险", red_count, delta=f"{red_count/total*100:.1f}%" if total > 0 else "0%")

        st.divider()

        # 风险分布和禁忌项图表
        st.markdown("### 🎯 风险分析")
        col_chart1, col_chart2 = st.columns(2)

        with col_chart1:
            render_risk_distribution_pie(risk_distribution)
        with col_chart2:
            render_top_violations_bar(top_violations)

        st.divider()

        # 分布图表
        st.markdown("### 📋 分类分布")

        tab_dept, tab_surgery = st.tabs(["按科室", "按手术类型"])

        with tab_dept:
            render_department_chart(dept_stats)

        with tab_surgery:
            render_surgery_type_chart(surgery_stats)

        st.divider()

        # 时间趋势
        st.markdown("### 📈 时间趋势")
        render_time_trend_line(time_trend)

        # 详细数据表格
        st.divider()
        st.markdown("### 📝 详细数据")

        with st.expander("查看原始数据"):
            table_data = []
            for r in results:
                risk_emoji = {
                    "GREEN": "🟢",
                    "YELLOW": "🟡",
                    "RED": "🔴",
                }.get(r.get("risk_level", "UNKNOWN"), "❓")

                table_data.append({
                    "患者ID": r.get("patient_id", ""),
                    "科室": r.get("department", ""),
                    "手术类型": r.get("surgery_type", ""),
                    "风险等级": f"{risk_emoji} {r.get('risk_level', 'UNKNOWN')}",
                    "严重冲突": r.get("critical_count", 0),
                    "警告项": r.get("warning_count", 0),
                    "分析时间": r.get("analysis_time", "")[:19] if r.get("analysis_time") else "",
                })

            if table_data:
                st.dataframe(
                    table_data,
                    use_container_width=True,
                    hide_index=True,
                )
            else:
                st.info("无详细数据")
