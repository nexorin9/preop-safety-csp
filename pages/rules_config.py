"""
规则配置页面 - 查看和编辑禁忌规则 YAML 配置
"""

import sys
from pathlib import Path

# 将项目根目录添加到 Python 路径
PROJECT_ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

import streamlit as st
import yaml


def get_engine():
    """获取或初始化分析引擎"""
    if st.session_state.engine is None:
        from src.config import (
            DEFAULT_RULES_FILE,
            DEFAULT_FIELD_MAPPING_FILE,
            DEFAULT_SOLVER_TIMEOUT_SECONDS,
        )
        from src.engine import PreopSafetyEngine
        st.session_state.engine = PreopSafetyEngine(
            rules_file=st.session_state.get("rules_file", str(DEFAULT_RULES_FILE)),
            field_mapping_file=st.session_state.get("field_mapping_file", str(DEFAULT_FIELD_MAPPING_FILE)),
            solver_timeout=st.session_state.get("solver_timeout", DEFAULT_SOLVER_TIMEOUT_SECONDS),
            use_color=False,
        )
    return st.session_state.engine


def load_yaml_file(file_path: str) -> dict:
    """加载 YAML 文件"""
    try:
        with open(file_path, "r", encoding="utf-8") as f:
            return yaml.safe_load(f), None
    except Exception as e:
        return None, str(e)


def save_yaml_file(file_path: str, data: dict) -> tuple:
    """保存 YAML 文件"""
    try:
        with open(file_path, "w", encoding="utf-8") as f:
            yaml.safe_dump(data, f, allow_unicode=True, sort_keys=False)
        return True, None
    except Exception as e:
        return False, str(e)


def render_rule_card(rule: dict, index: int):
    """渲染单条规则的详细信息卡片"""
    severity = rule.get("severity", "warning")
    severity_color = "#dc3545" if severity == "critical" else "#ffc107"
    severity_emoji = "🔴" if severity == "critical" else "🟡"

    applicable_surgeries = rule.get("applicable_surgery_types", [])
    if not isinstance(applicable_surgeries, list):
        applicable_surgeries = [applicable_surgeries]

    conditions = rule.get("conditions", [])

    with st.expander(f"{index + 1}. {rule.get('name', '未命名规则')} {severity_emoji}"):
        # 基本信息
        col1, col2 = st.columns([3, 1])
        with col1:
            st.markdown(f"**规则ID:** `{rule.get('id', 'N/A')}`")
            st.markdown(f"**严重程度:** <span style='color:{severity_color}'>{severity_emoji} {severity.upper()}</span>", unsafe_allow_html=True)
        with col2:
            st.markdown("**规则描述:**")
            st.markdown(rule.get("description", "无描述")[:200])

        # 适用手术类型
        st.markdown("**适用手术类型:**")
        if applicable_surgeries:
            for surgery in applicable_surgeries:
                st.markdown(f"- {surgery}")
        else:
            st.markdown("- 全部手术类型")

        # 条件
        st.markdown("**触发条件:**")
        if conditions:
            for cond in conditions:
                if isinstance(cond, dict):
                    indicator = cond.get("indicator", "N/A")
                    operator = cond.get("operator", "N/A")
                    value = cond.get("value", "N/A")
                    unit = cond.get("unit", "")
                    logic = cond.get("logic", "AND")
                    st.markdown(f"- `{indicator}` {operator} {value} {unit} ({logic})")
                else:
                    st.markdown(f"- {cond}")
        else:
            st.markdown("- 无明确条件")

        # 建议措施
        st.markdown("**💊 建议措施:**")
        st.info(rule.get("suggested_action", "无建议"))

        # 引用
        references = rule.get("references", [])
        if references:
            st.markdown("**📚 参考文献:**")
            if isinstance(references, list):
                for ref in references:
                    st.markdown(f"- {ref}")
            else:
                st.markdown(f"- {references}")


def render_yaml_editor(rules_data: list, file_path: str):
    """渲染 YAML 编辑器"""
    st.markdown("### ✏️ YAML 编辑器")

    # 转换为 YAML 格式
    yaml_content = yaml.safe_dump(rules_data, allow_unicode=True, sort_keys=False, indent=2)

    # 编辑框
    edited_content = st.text_area(
        "编辑禁忌规则 YAML",
        value=yaml_content,
        height=400,
        help="修改 YAML 内容后，点击「保存更改」按钮保存",
    )

    col_save, col_reload = st.columns(2)

    with col_save:
        save_button = st.button("💾 保存更改", type="primary", use_container_width=True)

    with col_reload:
        reload_button = st.button("🔄 重置", type="secondary", use_container_width=True)

    if save_button:
        try:
            # 解析 YAML
            parsed = yaml.safe_load(edited_content)
            if parsed is None:
                parsed = []

            # 保存文件
            success, error = save_yaml_file(file_path, parsed)
            if success:
                st.success("✅ 规则文件保存成功！")
                # 重新加载引擎
                try:
                    engine = get_engine()
                    engine.knowledge_base.reload()
                    st.session_state.engine = None  # 重置引擎以重新加载
                    st.rerun()
                except Exception:
                    pass
            else:
                st.error(f"❌ 保存失败: {error}")
        except yaml.YAMLError as e:
            st.error(f"❌ YAML 语法错误: {e}")

    if reload_button:
        st.rerun()


def render():
    """渲染规则配置页面"""
    st.markdown("## ⚙️ 规则配置")
    st.markdown("查看禁忌规则的详细信息，支持 YAML 格式编辑。")
    st.divider()

    # 获取规则文件路径
    rules_file = st.session_state.get("rules_file", "")

    # 标签页：查看规则 / 编辑规则
    tab_view, tab_edit = st.tabs(["👁️ 查看规则", "✏️ 编辑规则"])

    with tab_view:
        # 加载规则
        rules_data, error = load_yaml_file(rules_file)

        if error:
            st.error(f"❌ 加载规则文件失败: {error}")
            st.info("请在侧边栏「应用配置」中检查规则文件路径是否正确。")
            return

        if not rules_data:
            st.warning("⚠️ 规则文件为空")
            return

        # 统计信息
        total_rules = len(rules_data) if isinstance(rules_data, list) else 0
        critical_count = sum(1 for r in rules_data if r.get("severity") == "critical") if isinstance(rules_data, list) else 0
        warning_count = sum(1 for r in rules_data if r.get("severity") == "warning") if isinstance(rules_data, list) else 0

        col1, col2, col3 = st.columns(3)
        with col1:
            st.metric("总规则数", total_rules)
        with col2:
            st.metric("🔴 严重规则", critical_count)
        with col3:
            st.metric("🟡 警告规则", warning_count)

        st.divider()

        # 筛选器
        st.markdown("### 🔍 规则筛选")

        col_filter1, col_filter2 = st.columns(2)

        with col_filter1:
            severity_filter = st.multiselect(
                "按严重程度筛选",
                options=["critical", "warning"],
                default=["critical", "warning"],
                format_func=lambda x: "🔴 严重" if x == "critical" else "🟡 警告",
            )

        with col_filter2:
            surgery_filter = st.multiselect(
                "按手术类型筛选",
                options=[
                    "心脏手术", "神经外科手术", "骨科手术", "普外科手术",
                    "泌尿外科手术", "胸外科手术", "妇产科手术", "眼科手术",
                    "耳鼻喉科手术", "口腔颌面手术", "血管外科手术",
                    "肝胆外科手术", "胃肠外科手术", "甲状腺/乳腺手术",
                ],
                default=[],
            )

        # 搜索框
        search_query = st.text_input(
            "🔎 搜索规则",
            placeholder="输入规则名称或描述关键词",
        )

        st.divider()

        # 过滤规则
        filtered_rules = []
        for rule in rules_data:
            if not isinstance(rule, dict):
                continue

            # 严重程度过滤
            if severity_filter and rule.get("severity") not in severity_filter:
                continue

            # 手术类型过滤
            if surgery_filter:
                applicable = rule.get("applicable_surgery_types", [])
                if not isinstance(applicable, list):
                    applicable = [applicable]
                if not any(s in applicable for s in surgery_filter):
                    continue

            # 搜索过滤
            if search_query:
                query_lower = search_query.lower()
                name = rule.get("name", "").lower()
                desc = rule.get("description", "").lower()
                rule_id = rule.get("id", "").lower()
                if query_lower not in name and query_lower not in desc and query_lower not in rule_id:
                    continue

            filtered_rules.append(rule)

        # 显示过滤结果数量
        st.markdown(f"**显示 {len(filtered_rules)} / {total_rules} 条规则**")

        # 渲染规则卡片
        if filtered_rules:
            for i, rule in enumerate(filtered_rules):
                render_rule_card(rule, i)
        else:
            st.info("没有符合条件的规则")

    with tab_edit:
        # 编辑模式
        st.markdown("""
        ### ⚠️ 注意事项
        - 编辑 YAML 时请确保语法正确
        - 保存前建议先在「查看规则」标签页确认规则内容
        - 保存后系统将自动重新加载规则
        - **建议在修改前备份原始文件**
        """)

        # 加载当前规则
        rules_data, error = load_yaml_file(rules_file)

        if error:
            st.error(f"❌ 加载规则文件失败: {error}")
            return

        if not rules_data:
            st.warning("⚠️ 规则文件为空，无法编辑")
            return

        # YAML 编辑器
        render_yaml_editor(rules_data, rules_file)