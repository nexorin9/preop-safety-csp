"""
术前安全约束求解预警系统 - Streamlit Web 应用
提供可视化界面进行术前检验结果的禁忌规则分析
"""

import sys
from pathlib import Path

# 将项目根目录添加到 Python 路径（必须在其他导入之前）  # noqa: E402
PROJECT_ROOT = Path(__file__).parent
sys.path.insert(0, str(PROJECT_ROOT))

import streamlit as st  # noqa: E402

# 导入配置（在路径设置之后）
from src.config import (  # noqa: E402
    DEFAULT_RULES_FILE,
    DEFAULT_FIELD_MAPPING_FILE,
    DEFAULT_SOLVER_TIMEOUT_SECONDS,
)

# 页面配置
st.set_page_config(
    page_title="术前安全预警系统",
    page_icon="🏥",
    layout="wide",
    initial_sidebar_state="expanded",
)

# 风险等级颜色配置
RISK_COLORS = {
    "green": "#28a745",  # 安全
    "yellow": "#ffc107",  # 警告
    "red": "#dc3545",     # 危险
    "neutral": "#6c757d", # 无数据/未知
}

RISK_EMOJI = {
    "green": "✅",
    "yellow": "⚠️",
    "red": "🚨",
    "neutral": "❓",
}


def get_risk_color(risk_level: str) -> str:
    """获取风险等级对应的颜色"""
    return RISK_COLORS.get(risk_level.lower(), RISK_COLORS["neutral"])


def get_risk_emoji(risk_level: str) -> str:
    """获取风险等级对应的 emoji"""
    return RISK_EMOJI.get(risk_level.lower(), RISK_EMOJI["neutral"])


def load_engine_settings():
    """
    从 session_state 加载引擎设置
    如果不存在则初始化默认值
    """
    if "rules_file" not in st.session_state:
        st.session_state.rules_file = str(DEFAULT_RULES_FILE)
    if "field_mapping_file" not in st.session_state:
        st.session_state.field_mapping_file = str(DEFAULT_FIELD_MAPPING_FILE)
    if "solver_timeout" not in st.session_state:
        st.session_state.solver_timeout = DEFAULT_SOLVER_TIMEOUT_SECONDS
    if "engine" not in st.session_state:
        st.session_state.engine = None


def init_engine():
    """
    初始化分析引擎
    使用侧边栏配置的参数
    """
    try:
        from src.engine import PreopSafetyEngine

        engine = PreopSafetyEngine(
            rules_file=st.session_state.rules_file,
            field_mapping_file=st.session_state.field_mapping_file,
            solver_timeout=st.session_state.solver_timeout,
            use_color=False,  # Web 环境不使用 ANSI 颜色
        )
        st.session_state.engine = engine
        return engine
    except Exception as e:
        st.error(f"引擎初始化失败: {e}")
        return None


def render_sidebar():
    """
    渲染侧边栏配置区域
    返回用户配置的参数
    """
    with st.sidebar:
        st.markdown("## ⚙️ 系统配置")

        # 规则文件配置
        st.markdown("### 📋 禁忌规则文件")
        rules_file = st.text_input(
            "规则文件路径",
            value=st.session_state.rules_file,
            help="禁忌规则 YAML 文件的路径",
        )

        # 字段映射文件配置
        st.markdown("### 🗂️ 字段映射文件")
        field_mapping_file = st.text_input(
            "字段映射文件",
            value=st.session_state.field_mapping_file,
            help="字段映射 CSV 文件的路径",
        )

        # 求解器超时配置
        st.markdown("### ⏱️ 求解器配置")
        solver_timeout = st.number_input(
            "求解超时（秒）",
            min_value=1,
            max_value=300,
            value=st.session_state.solver_timeout,
            help="CP-SAT 求解器的最大运行时间",
        )

        # 应用配置按钮
        if st.button("应用配置", type="primary", use_container_width=True):
            st.session_state.rules_file = rules_file
            st.session_state.field_mapping_file = field_mapping_file
            st.session_state.solver_timeout = solver_timeout
            st.session_state.engine = None  # 重置引擎
            st.rerun()

        st.divider()

        # 系统信息
        st.markdown("### ℹ️ 系统信息")
        st.markdown(f"**规则文件**: `{Path(st.session_state.rules_file).name}`")
        st.markdown(f"**映射文件**: `{Path(st.session_state.field_mapping_file).name}`")
        st.markdown(f"**超时设置**: {st.session_state.solver_timeout}秒")

        # 引擎状态
        if st.session_state.engine is not None:
            st.success("✅ 引擎已就绪")
        else:
            st.info("ℹ️ 点击「应用配置」初始化引擎")

        st.divider()

        # 帮助信息
        st.markdown("### ❓ 使用帮助")
        with st.expander("查看帮助"):
            st.markdown("""
            **术前安全约束求解预警系统**

            本系统基于 ASA 指南和国内《麻醉质量控制标准》，
            对术前检验检查结果进行禁忌规则分析。

            **风险等级说明：**
            - 🟢 **绿色 (GREEN)**: 安全，可进行手术
            - 🟡 **黄色 (YELLOW)**: 存在禁忌风险，需关注
            - 🔴 **红色 (RED)**: 存在严重禁忌，暂缓手术

            **支持的分析指标：**
            - 血常规（Hb、WBC、PLT 等）
            - 凝血功能（PT、APTT、FBG）
            - 生化指标（Cr、BUN、GLU、K、Na 等）
            - 肝功能（ALT、AST、Alb、TBiL）
            - 心电图、胸片结论
            """)

    return rules_file, field_mapping_file, solver_timeout


def render_header():
    """渲染页面头部"""
    st.markdown(
        """
        <style>
        .main-header {
            font-size: 2rem;
            font-weight: bold;
            color: #2c3e50;
            margin-bottom: 0.5rem;
        }
        .sub-header {
            font-size: 1rem;
            color: #7f8c8d;
            margin-bottom: 1.5rem;
        }
        .risk-badge {
            display: inline-block;
            padding: 0.25rem 0.75rem;
            border-radius: 1rem;
            font-weight: bold;
            font-size: 0.9rem;
        }
        .risk-green { background-color: #d4edda; color: #155724; }
        .risk-yellow { background-color: #fff3cd; color: #856404; }
        .risk-red { background-color: #f8d7da; color: #721c24; }
        .stButton > button {
            width: 100%;
        }
        </style>
        """,
        unsafe_allow_html=True,
    )

    st.markdown('<p class="main-header">🏥 术前安全约束求解预警系统</p>', unsafe_allow_html=True)
    st.markdown(
        '<p class="sub-header">基于 ASA 指南和《麻醉质量控制标准》的术前检验禁忌规则分析</p>',
        unsafe_allow_html=True,
    )


def main():
    """主函数"""
    # 初始化 session_state
    load_engine_settings()

    # 渲染侧边栏
    render_sidebar()

    # 渲染头部
    render_header()

    # 页面导航
    page_names_to_titles = {
        "单患者预审": "👤 单患者预审",
        "批量分析": "📊 批量分析",
        "规则配置": "⚙️ 规则配置",
        "数据仪表盘": "📈 数据仪表盘",
        "使用文档": "📖 使用文档",
    }

    # 尝试导入各页面模块
    pages_modules = {}
    try:
        from pages import single_patient
        pages_modules["单患者预审"] = single_patient
    except ImportError:
        pages_modules["单患者预审"] = None

    try:
        from pages import batch_analysis
        pages_modules["批量分析"] = batch_analysis
    except ImportError:
        pages_modules["批量分析"] = None

    try:
        from pages import rules_config
        pages_modules["规则配置"] = rules_config
    except ImportError:
        pages_modules["规则配置"] = None

    try:
        from pages import dashboard
        pages_modules["数据仪表盘"] = dashboard
    except ImportError:
        pages_modules["数据仪表盘"] = None

    try:
        from pages import documentation
        pages_modules["使用文档"] = documentation
    except ImportError:
        pages_modules["使用文档"] = None

    # 使用 radio 按钮进行页面选择
    st.markdown("---")
    selected_page = st.radio(
        "选择功能页面",
        options=list(page_names_to_titles.keys()),
        format_func=lambda x: page_names_to_titles[x],
        horizontal=True,
        label_visibility="collapsed",
    )

    # 根据选择的页面渲染内容
    if selected_page == "单患者预审":
        if pages_modules["单患者预审"]:
            pages_modules["单患者预审"].render()
        else:
            st.info("单患者预审页面正在开发中...")
            st.markdown("""
            ### 功能说明
            输入单个患者的术前检验数据，系统将分析并返回：
            - **风险等级**：绿/黄/红三档
            - **冲突清单**：违反的具体禁忌规则
            - **建议措施**：针对冲突的处置建议

            ### 输入指标
            - 血常规：Hb（血红蛋白）、WBC（白细胞）、PLT（血小板）
            - 凝血功能：PT（凝血酶原时间）、APTT（活化部分凝血活酶时间）
            - 肾功能：Cr（肌酐）、BUN（尿素氮）
            - 电解质：K（血钾）、Na（血钠）
            - 血糖：GLU
            - 肝功能：ALT、AST、Alb、TBiL
            - 心电图结论、胸片结论
            """)

    elif selected_page == "批量分析":
        if pages_modules["批量分析"]:
            pages_modules["批量分析"].render()
        else:
            st.info("批量分析页面正在开发中...")
            st.markdown("""
            ### 功能说明
            上传包含多个患者数据的 CSV 文件，系统将：
            - 批量分析所有患者
            - 生成统计摘要（红黄绿灯分布）
            - 列出高频禁忌项 TOP 10
            - 支持下载批量结果（JSON Lines 格式）

            ### CSV 格式要求
            | 字段名 | 说明 | 必填 |
            |--------|------|------|
            | patient_id | 患者ID | ✅ |
            | name | 姓名 | 否 |
            | gender | 性别 | 否 |
            | age | 年龄 | 否 |
            | Hb | 血红蛋白 | 建议 |
            | WBC | 白细胞 | 建议 |
            | PLT | 血小板 | 建议 |
            | ... | 其他检验指标 | 否 |
            """)

    elif selected_page == "规则配置":
        if pages_modules["规则配置"]:
            pages_modules["规则配置"].render()
        else:
            st.info("规则配置页面正在开发中...")
            st.markdown("""
            ### 功能说明
            查看和编辑禁忌规则配置：
            - 查看所有禁忌规则的详细信息
            - 按手术类型筛选规则
            - 查看规则对应的严重程度
            - YAML 格式编辑（语法高亮）

            ### 规则结构
            ```yaml
            - id: rule_id
              name: 规则名称
              description: 规则描述
              applicable_surgery_types:
                - 心脏手术
                - 神经外科手术
              severity: critical  # critical 或 warning
              conditions:
                - indicator: Hb
                  operator: <
                  value: 7
              suggested_action: 建议措施
            ```
            """)

    elif selected_page == "数据仪表盘":
        if pages_modules["数据仪表盘"]:
            pages_modules["数据仪表盘"].render()
        else:
            st.info("数据仪表盘页面正在开发中...")
            st.markdown("""
            ### 功能说明
            展示历史分析数据的统计仪表盘：
            - **红黄绿灯分布饼图**：总体风险分布
            - **高频禁忌项柱状图**：TOP 10 常见禁忌
            - **科室/手术类型分组**：按科室的风险分布
            - **时间趋势折线图**：风险等级随时间变化

            ### 数据来源
            仪表盘数据来自历史批量分析结果文件（JSON Lines 格式）。
            """)

    elif selected_page == "使用文档":
        if pages_modules["使用文档"]:
            pages_modules["使用文档"].render()
        else:
            st.info("使用文档页面正在开发中...")
            st.markdown("""
            # 术前安全约束求解预警系统 - 使用文档

            ## 系统简介

            本系统是一款基于约束求解技术的术前安全预警工具，
            用于检测患者术前检验结果中的潜在禁忌项。

            ## 核心概念

            ### 风险等级

            | 等级 | 颜色 | 含义 | 建议 |
            |------|------|------|------|
            | GREEN | 🟢 绿色 | 安全 | 可按计划进行手术 |
            | YELLOW | 🟡 黄色 | 存在风险 | 需关注，可能需要调整方案 |
            | RED | 🔴 红色 | 严重禁忌 | 暂缓手术，需进一步处理 |

            ### 支持的检验指标

            **血常规**
            - Hb（血红蛋白）：正常 120-160 g/L
            - WBC（白细胞）：正常 4-10 ×10⁹/L
            - PLT（血小板）：正常 100-300 ×10⁹/L

            **凝血功能**
            - PT（凝血酶原时间）：正常 11-13 秒
            - APTT（活化部分凝血活酶时间）：正常 25-35 秒

            **肾功能**
            - Cr（肌酐）：正常 44-97 μmol/L
            - BUN（尿素氮）：正常 2.6-7.5 mmol/L

            **电解质**
            - K⁺（血钾）：正常 3.5-5.3 mmol/L
            - Na⁺（血钠）：正常 137-147 mmol/L

            **其他**
            - GLU（血糖）：正常 3.9-6.1 mmol/L
            - ALT、AST、Alb、TBiL 等肝功能指标

            ## 使用流程

            1. **配置侧边栏**：设置规则文件和字段映射文件路径
            2. **单患者预审**：输入患者检验数据，获取风险评估
            3. **批量分析**：上传 CSV 文件，批量分析多个患者
            4. **查看报告**：下载 Text/CSV/JSON 格式的报告

            ## 联系方式

            如有问题或建议，请联系开发团队。
            """)


if __name__ == "__main__":
    main()
