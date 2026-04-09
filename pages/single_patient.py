"""
单患者预审页面 - 输入单个患者的术前检验数据，获取风险评估
"""

import sys
from pathlib import Path

# 将项目根目录添加到 Python 路径
PROJECT_ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

import streamlit as st
from datetime import datetime

from src.engine import PreopSafetyEngine
from src.models import RiskLevel
from src.report_generator import ReportGenerator


# 参考范围（用于表单输入提示）
REFERENCE_RANGES = {
    "Hb": {"min": 11.0, "max": 17.0, "unit": "g/dL", "name": "血红蛋白"},
    "Hct": {"min": 33.0, "max": 55.0, "unit": "%", "name": "红细胞压积"},
    "WBC": {"min": 4.0, "max": 10.0, "unit": "×10⁹/L", "name": "白细胞"},
    "PLT": {"min": 100.0, "max": 300.0, "unit": "×10⁹/L", "name": "血小板"},
    "PT": {"min": 11.0, "max": 15.0, "unit": "s", "name": "凝血酶原时间"},
    "APTT": {"min": 25.0, "max": 45.0, "unit": "s", "name": "活化部分凝血活酶时间"},
    "FBG": {"min": 2.0, "max": 4.0, "unit": "g/L", "name": "纤维蛋白原"},
    "Cr": {"min": 44.0, "max": 133.0, "unit": "μmol/L", "name": "肌酐"},
    "BUN": {"min": 2.6, "max": 7.5, "unit": "mmol/L", "name": "尿素氮"},
    "GLU": {"min": 3.9, "max": 6.1, "unit": "mmol/L", "name": "血糖"},
    "K": {"min": 3.5, "max": 5.3, "unit": "mmol/L", "name": "血钾"},
    "Na": {"min": 137.0, "max": 147.0, "unit": "mmol/L", "name": "血钠"},
    "Cl": {"min": 96.0, "max": 106.0, "unit": "mmol/L", "name": "血氯"},
    "Alb": {"min": 35.0, "max": 51.0, "unit": "g/L", "name": "白蛋白"},
    "ALT": {"min": 9.0, "max": 50.0, "unit": "U/L", "name": "谷丙转氨酶"},
    "AST": {"min": 15.0, "max": 40.0, "unit": "U/L", "name": "谷草转氨酶"},
    "TBiL": {"min": 5.1, "max": 19.0, "unit": "μmol/L", "name": "总胆红素"},
}

# 常用手术类型
SURGERY_TYPES = [
    "心脏手术",
    "神经外科手术",
    "骨科手术",
    "普外科手术",
    "泌尿外科手术",
    "胸外科手术",
    "妇产科手术",
    "眼科手术",
    "耳鼻喉科手术",
    "口腔颌面手术",
    "血管外科手术",
    "肝胆外科手术",
    "胃肠外科手术",
    "甲状腺/乳腺手术",
    "其他手术",
]

# 麻醉方式
ANESTHESIA_TYPES = [
    "全身麻醉",
    "椎管内麻醉",
    "神经阻滞麻醉",
    "局部麻醉",
    "复合麻醉",
    "其他",
]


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


def render_risk_card(risk_level: RiskLevel, result):
    """渲染风险等级彩色卡片"""
    colors = {
        RiskLevel.GREEN: {"bg": "#d4edda", "border": "#28a745", "text": "#155724"},
        RiskLevel.YELLOW: {"bg": "#fff3cd", "border": "#ffc107", "text": "#856404"},
        RiskLevel.RED: {"bg": "#f8d7da", "border": "#dc3545", "text": "#721c24"},
    }

    labels = {
        RiskLevel.GREEN: ("✅ 安全", "可进行手术"),
        RiskLevel.YELLOW: ("⚠️ 警告", "存在禁忌风险，需关注"),
        RiskLevel.RED: ("🚨 危险", "存在严重禁忌，建议暂缓"),
    }

    color = colors.get(risk_level, colors[RiskLevel.YELLOW])
    label, desc = labels.get(risk_level, ("❓ 未知", "状态未知"))

    critical_count = result.get_critical_count() if result else 0
    warning_count = result.get_warning_count() if result else 0

    st.markdown(
        f"""
        <div style="
            background-color: {color['bg']};
            border: 2px solid {color['border']};
            border-radius: 8px;
            padding: 20px;
            margin: 10px 0;
            text-align: center;
        ">
            <h2 style="color: {color['text']}; margin: 0;">{label}</h2>
            <p style="color: {color['text']}; font-size: 1.1em; margin: 10px 0 0 0;">
                {desc}
            </p>
            <div style="margin-top: 15px; font-size: 0.95em; color: {color['text']};">
                <span style="margin-right: 20px;">🔴 严重冲突: <strong>{critical_count}</strong> 项</span>
                <span>🟡 警告项: <strong>{warning_count}</strong> 项</span>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_violations_table(violations):
    """渲染冲突清单表格"""
    if not violations:
        st.success("✅ 未检测到禁忌冲突")
        return

    data = []
    for v in violations:
        severity_emoji = "🔴" if v.severity == "critical" else "🟡"
        data.append({
            "严重程度": severity_emoji,
            "规则名称": v.rule_name,
            "冲突指标": v.indicator,
            "当前值": f"{v.current_value}",
            "阈值": v.threshold,
            "规则描述": v.description[:50] + "..." if len(v.description) > 50 else v.description,
        })

    st.dataframe(
        data,
        use_container_width=True,
        hide_index=True,
    )


def render_suggested_actions(violations):
    """渲染建议措施列表"""
    if not violations:
        st.info("✅ 无需特殊处理措施")
        return

    # 按规则 ID 去重
    seen_rules = set()
    unique_violations = []
    for v in violations:
        if v.rule_id not in seen_rules:
            seen_rules.add(v.rule_id)
            unique_violations.append(v)

    st.markdown("### 💊 建议措施")

    for i, v in enumerate(unique_violations, 1):
        severity_color = "#dc3545" if v.severity == "critical" else "#ffc107"
        st.markdown(
            f"""
            <div style="
                border-left: 4px solid {severity_color};
                padding: 10px 15px;
                margin: 10px 0;
                background-color: #f8f9fa;
                border-radius: 4px;
            ">
                <strong>{i}. {v.rule_name}</strong>
                <p style="margin: 5px 0 0 0; color: #666;">
                    {v.suggested_action}
                </p>
            </div>
            """,
            unsafe_allow_html=True,
        )


def render_solver_stats(stats):
    """渲染求解器统计信息"""
    if not stats:
        return

    with st.expander("📊 求解器统计信息"):
        col1, col2, col3, col4 = st.columns(4)
        with col1:
            st.metric("求解时间", f"{stats.get('solve_time_seconds', 0):.3f}s")
        with col2:
            st.metric("约束数量", stats.get("num_rules", 0))
        with col3:
            st.metric("冲突数量", stats.get("num_violations", 0))
        with col4:
            st.metric("总权重", stats.get("total_weight", 0))


def export_report_csv(result, patient):
    """生成 CSV 格式报告"""
    import csv
    import io

    output = io.StringIO()
    writer = csv.writer(output)

    # 写入基本信息
    writer.writerow(["术前安全分析报告"])
    writer.writerow(["患者ID", result.patient_id])
    writer.writerow(["分析时间", result.analysis_time])
    writer.writerow(["风险等级", result.risk_level.value])
    writer.writerow([])

    # 写入冲突列表
    writer.writerow(["禁忌冲突列表"])
    writer.writerow(["规则ID", "规则名称", "冲突指标", "当前值", "阈值", "严重程度", "建议措施"])
    for v in result.violations:
        writer.writerow([
            v.rule_id,
            v.rule_name,
            v.indicator,
            v.current_value,
            v.threshold,
            v.severity,
            v.suggested_action,
        ])

    return output.getvalue()


def export_report_json(result, patient):
    """生成 JSON 格式报告"""
    import json
    return json.dumps(result.to_dict(), ensure_ascii=False, indent=2)


def render():
    """渲染单患者预审页面"""
    st.markdown("## 👤 单患者预审")
    st.markdown("输入患者的术前检验数据，系统将分析并返回风险等级、冲突清单和建议措施。")
    st.divider()

    # 获取引擎
    try:
        engine = get_engine()
    except Exception as e:
        st.error(f"引擎初始化失败: {e}")
        st.info("请在侧边栏「应用配置」中检查规则文件和字段映射文件路径是否正确。")
        return

    # 使用 st.form 创建输入表单
    with st.form(key="single_patient_form", clear_on_submit=False):
        st.markdown("### 📋 患者信息")

        col1, col2, col3 = st.columns(3)
        with col1:
            patient_id = st.text_input(
                "患者ID",
                value="",
                placeholder="请输入患者ID",
                help="必填项，用于标识患者",
            )
        with col2:
            name = st.text_input(
                "姓名",
                value="",
                placeholder="请输入姓名（可选）",
            )
        with col3:
            age = st.number_input(
                "年龄",
                min_value=0,
                max_value=120,
                value=0,
                help="患者年龄",
            )

        col4, col5, col6 = st.columns(3)
        with col4:
            gender = st.selectbox(
                "性别",
                options=["", "男", "女"],
                index=0,
            )
        with col5:
            surgery_type = st.selectbox(
                "拟施手术类型",
                options=SURGERY_TYPES,
                index=0,
            )
        with col6:
            anesthesia_type = st.selectbox(
                "麻醉方式",
                options=ANESTHESIA_TYPES,
                index=0,
            )

        st.divider()
        st.markdown("### 🩸 检验结果输入")

        # 血常规
        st.markdown("**血常规**")
        col_hb, col_wbc, col_plt = st.columns(3)
        with col_hb:
            hb = st.number_input(
                "Hb 血红蛋白 (g/dL)",
                min_value=0.0,
                max_value=30.0,
                value=13.0,
                step=0.1,
                format="%.1f",
                help=f"参考范围: {REFERENCE_RANGES['Hb']['min']}-{REFERENCE_RANGES['Hb']['max']} g/dL",
            )
        with col_wbc:
            wbc = st.number_input(
                "WBC 白细胞 (×10⁹/L)",
                min_value=0.0,
                max_value=50.0,
                value=7.0,
                step=0.1,
                format="%.1f",
                help=f"参考范围: {REFERENCE_RANGES['WBC']['min']}-{REFERENCE_RANGES['WBC']['max']} ×10⁹/L",
            )
        with col_plt:
            plt = st.number_input(
                "PLT 血小板 (×10⁹/L)",
                min_value=0.0,
                max_value=1000.0,
                value=200.0,
                step=1.0,
                format="%.0f",
                help=f"参考范围: {REFERENCE_RANGES['PLT']['min']}-{REFERENCE_RANGES['PLT']['max']} ×10⁹/L",
            )

        # 凝血功能
        st.markdown("**凝血功能**")
        col_pt, col_aptt, col_fbg = st.columns(3)
        with col_pt:
            pt = st.number_input(
                "PT 凝血酶原时间 (s)",
                min_value=0.0,
                max_value=100.0,
                value=12.0,
                step=0.1,
                format="%.1f",
                help=f"参考范围: {REFERENCE_RANGES['PT']['min']}-{REFERENCE_RANGES['PT']['max']} s",
            )
        with col_aptt:
            aptt = st.number_input(
                "APTT (s)",
                min_value=0.0,
                max_value=200.0,
                value=30.0,
                step=0.1,
                format="%.1f",
                help=f"参考范围: {REFERENCE_RANGES['APTT']['min']}-{REFERENCE_RANGES['APTT']['max']} s",
            )
        with col_fbg:
            fbg = st.number_input(
                "FBG 纤维蛋白原 (g/L)",
                min_value=0.0,
                max_value=10.0,
                value=3.0,
                step=0.1,
                format="%.1f",
                help=f"参考范围: {REFERENCE_RANGES['FBG']['min']}-{REFERENCE_RANGES['FBG']['max']} g/L",
            )

        # 肾功能
        st.markdown("**肾功能**")
        col_cr, col_bun = st.columns(2)
        with col_cr:
            cr = st.number_input(
                "Cr 肌酐 (μmol/L)",
                min_value=0.0,
                max_value=2000.0,
                value=80.0,
                step=1.0,
                format="%.0f",
                help=f"参考范围: {REFERENCE_RANGES['Cr']['min']}-{REFERENCE_RANGES['Cr']['max']} μmol/L",
            )
        with col_bun:
            bun = st.number_input(
                "BUN 尿素氮 (mmol/L)",
                min_value=0.0,
                max_value=50.0,
                value=5.0,
                step=0.1,
                format="%.1f",
                help=f"参考范围: {REFERENCE_RANGES['BUN']['min']}-{REFERENCE_RANGES['BUN']['max']} mmol/L",
            )

        # 电解质
        st.markdown("**电解质**")
        col_k, col_na, col_cl = st.columns(3)
        with col_k:
            k = st.number_input(
                "K⁺ 血钾 (mmol/L)",
                min_value=0.0,
                max_value=10.0,
                value=4.0,
                step=0.1,
                format="%.1f",
                help=f"参考范围: {REFERENCE_RANGES['K']['min']}-{REFERENCE_RANGES['K']['max']} mmol/L",
            )
        with col_na:
            na = st.number_input(
                "Na⁺ 血钠 (mmol/L)",
                min_value=0.0,
                max_value=200.0,
                value=140.0,
                step=1.0,
                format="%.0f",
                help=f"参考范围: {REFERENCE_RANGES['Na']['min']}-{REFERENCE_RANGES['Na']['max']} mmol/L",
            )
        with col_cl:
            cl = st.number_input(
                "Cl⁻ 血氯 (mmol/L)",
                min_value=0.0,
                max_value=150.0,
                value=100.0,
                step=1.0,
                format="%.0f",
                help=f"参考范围: {REFERENCE_RANGES['Cl']['min']}-{REFERENCE_RANGES['Cl']['max']} mmol/L",
            )

        # 血糖和肝功能
        st.markdown("**血糖 & 肝功能**")
        col_glu, col_alt, col_ast, col_alb = st.columns(4)
        with col_glu:
            glu = st.number_input(
                "GLU 血糖 (mmol/L)",
                min_value=0.0,
                max_value=50.0,
                value=5.0,
                step=0.1,
                format="%.1f",
                help=f"参考范围: {REFERENCE_RANGES['GLU']['min']}-{REFERENCE_RANGES['GLU']['max']} mmol/L",
            )
        with col_alt:
            alt = st.number_input(
                "ALT 谷丙 (U/L)",
                min_value=0.0,
                max_value=500.0,
                value=25.0,
                step=1.0,
                format="%.0f",
                help=f"参考范围: {REFERENCE_RANGES['ALT']['min']}-{REFERENCE_RANGES['ALT']['max']} U/L",
            )
        with col_ast:
            ast = st.number_input(
                "AST 谷草 (U/L)",
                min_value=0.0,
                max_value=500.0,
                value=25.0,
                step=1.0,
                format="%.0f",
                help=f"参考范围: {REFERENCE_RANGES['AST']['min']}-{REFERENCE_RANGES['AST']['max']} U/L",
            )
        with col_alb:
            alb = st.number_input(
                "Alb 白蛋白 (g/L)",
                min_value=0.0,
                max_value=60.0,
                value=40.0,
                step=1.0,
                format="%.0f",
                help=f"参考范围: {REFERENCE_RANGES['Alb']['min']}-{REFERENCE_RANGES['Alb']['max']} g/L",
            )

        # 其他指标
        st.markdown("**其他**")
        col_tbil = st.columns(1)[0]
        with col_tbil:
            tbil = st.number_input(
                "TBiL 总胆红素 (μmol/L)",
                min_value=0.0,
                max_value=300.0,
                value=15.0,
                step=0.1,
                format="%.1f",
                help=f"参考范围: {REFERENCE_RANGES['TBiL']['min']}-{REFERENCE_RANGES['TBiL']['max']} μmol/L",
            )

        # 文本结论
        st.markdown("**影像/文字结论**")
        col_ecg, col_cxr = st.columns(2)
        with col_ecg:
            ecg_conclusion = st.text_input(
                "心电图结论",
                value="",
                placeholder="正常 / 异常（请描述）",
            )
        with col_cxr:
            chest_xray_conclusion = st.text_input(
                "胸片结论",
                value="",
                placeholder="正常 / 肺部感染 / 心影增大等",
            )

        st.divider()

        # 提交按钮
        col_submit1, col_submit2, col_submit3 = st.columns([2, 1, 1])
        with col_submit1:
            submitted = st.form_submit_button(
                "🔍 开始分析",
                type="primary",
                use_container_width=True,
            )
        with col_submit2:
            analyzed = st.form_submit_button(
                "📋 提交分析结果",
                type="secondary",
                use_container_width=True,
            )
        with col_submit3:
            analyzed = st.form_submit_button(
                "📋 提交并导出",
                type="secondary",
                use_container_width=True,
            )

    # 处理表单提交
    if submitted:
        if not patient_id:
            st.error("⚠️ 请输入患者ID")
            return

        if not surgery_type:
            st.warning("⚠️ 请选择拟施手术类型（当前为空将影响规则匹配）")

        # 构建患者数据字典
        patient_data = {
            "patient_id": patient_id,
            "name": name,
            "age": age,
            "gender": gender,
            "surgery_type": surgery_type,
            "Hb": hb,
            "WBC": wbc,
            "PLT": plt,
            "PT": pt,
            "APTT": aptt,
            "FBG": fbg,
            "Cr": cr,
            "BUN": bun,
            "K": k,
            "Na": na,
            "Cl": cl,
            "GLU": glu,
            "ALT": alt,
            "AST": ast,
            "Alb": alb,
            "TBiL": tbil,
        }

        # 添加文字结论（如果有）
        if ecg_conclusion:
            patient_data["ECG_conclusion"] = ecg_conclusion
        if chest_xray_conclusion:
            patient_data["Chest_Xray_conclusion"] = chest_xray_conclusion

        with st.spinner("正在分析患者数据..."):
            try:
                result = engine.analyze(
                    patient_data=patient_data,
                    surgery_type=surgery_type,
                    anesthesia_type=anesthesia_type,
                )

                # 存储结果到 session_state
                st.session_state.last_result = result
                st.session_state.last_patient_data = patient_data

                # 显示分析结果
                st.divider()
                st.markdown("## 📊 分析结果")

                # 风险等级卡片
                render_risk_card(result.risk_level, result)

                # 求解器统计
                render_solver_stats(result.solver_stats)

                st.divider()

                # 冲突清单
                st.markdown("### ⚠️ 禁忌冲突清单")
                render_violations_table(result.violations)

                # 建议措施
                render_suggested_actions(result.violations)

                # 导出按钮
                st.divider()
                st.markdown("### 📥 导出报告")

                col_csv, col_json = st.columns(2)
                with col_csv:
                    csv_data = export_report_csv(result, patient_data)
                    st.download_button(
                        label="📊 下载 CSV 报告",
                        data=csv_data,
                        file_name=f"preop_report_{patient_id}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv",
                        mime="text/csv",
                        use_container_width=True,
                    )
                with col_json:
                    json_data = export_report_json(result, patient_data)
                    st.download_button(
                        label="📋 下载 JSON 报告",
                        data=json_data,
                        file_name=f"preop_report_{patient_id}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json",
                        mime="application/json",
                        use_container_width=True,
                    )

            except Exception as e:
                st.error(f"❌ 分析失败: {e}")
                st.info("请检查输入数据是否正确，或在侧边栏调整配置后重试。")

    # 显示上次分析结果（如果存在）
    elif hasattr(st.session_state, "last_result") and st.session_state.last_result:
        st.divider()
        st.markdown("## 📊 上次分析结果")

        result = st.session_state.last_result
        patient_data = st.session_state.last_patient_data

        # 风险等级卡片
        render_risk_card(result.risk_level, result)

        # 求解器统计
        render_solver_stats(result.solver_stats)

        st.divider()

        # 冲突清单
        st.markdown("### ⚠️ 禁忌冲突清单")
        render_violations_table(result.violations)

        # 建议措施
        render_suggested_actions(result.violations)

        # 导出按钮
        st.divider()
        st.markdown("### 📥 导出报告")

        col_csv, col_json = st.columns(2)
        with col_csv:
            csv_data = export_report_csv(result, patient_data)
            st.download_button(
                label="📊 下载 CSV 报告",
                data=csv_data,
                file_name=f"preop_report_{result.patient_id}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv",
                mime="text/csv",
                use_container_width=True,
            )
        with col_json:
            json_data = export_report_json(result, patient_data)
            st.download_button(
                label="📋 下载 JSON 报告",
                data=json_data,
                file_name=f"preop_report_{result.patient_id}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json",
                mime="application/json",
                use_container_width=True,
            )
