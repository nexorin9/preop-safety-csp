"""
术前安全约束求解预警系统 - CLI 入口模块
提供命令行界面进行术前检验结果分析和批量查询
"""

import sys
import click
from pathlib import Path
from typing import Optional, Dict, Any

# 确保从项目根目录导入
sys.path.insert(0, str(Path(__file__).parent.parent))

from src import __version__
from src.config import DEFAULT_RULES_FILE, DEFAULT_FIELD_MAPPING_FILE, REPORT_FORMATS
from src.engine import PreopSafetyEngine
from src.exceptions import PreopSafetyError, ValidationError
from src.report_generator import ReportGenerator


# 全局参数
_global_engine: Optional[PreopSafetyEngine] = None
_global_options: Dict[str, Any] = {}


def get_engine(rules_file: str, field_mapping_file: str, solver_timeout: int, use_color: bool) -> PreopSafetyEngine:
    """获取或创建引擎实例"""
    global _global_engine
    if _global_engine is None:
        _global_engine = PreopSafetyEngine(
            rules_file=rules_file,
            field_mapping_file=field_mapping_file,
            solver_timeout=solver_timeout,
            use_color=use_color,
        )
    return _global_engine


@click.group()
@click.version_option(version=__version__, prog_name="preop-safety-csp")
@click.option(
    "--rules",
    type=str,
    default=str(DEFAULT_RULES_FILE),
    help="禁忌规则 YAML 文件路径",
)
@click.option(
    "--field-mapping",
    type=str,
    default=str(DEFAULT_FIELD_MAPPING_FILE),
    help="字段映射 CSV 文件路径",
)
@click.option(
    "--solver-timeout",
    type=int,
    default=30,
    help="CP-SAT 求解器超时时间（秒）",
)
@click.option(
    "--verbose",
    "-v",
    is_flag=True,
    help="显示详细日志",
)
@click.pass_context
def cli(
    ctx: click.Context,
    rules: str,
    field_mapping: str,
    solver_timeout: int,
    verbose: bool,
) -> None:
    """
    术前安全约束求解预警系统 CLI

    读取术前检验检查结果，基于 ASA 指南和国内《麻醉质量控制标准》
    构建手术禁忌约束知识库，自动检测疑似矛盾项，
    输出风险等级（绿/黄/红）+ 冲突清单 + 建议措施。
    """
    ctx.ensure_object(dict)
    ctx.obj["rules_file"] = rules
    ctx.obj["field_mapping_file"] = field_mapping
    ctx.obj["solver_timeout"] = solver_timeout
    ctx.obj["verbose"] = verbose

    # 初始化全局配置
    _global_options["rules_file"] = rules
    _global_options["field_mapping_file"] = field_mapping
    _global_options["solver_timeout"] = solver_timeout
    _global_options["verbose"] = verbose


@cli.command()
@click.option(
    "--input",
    "-i",
    "input_data",
    type=str,
    help="患者数据 JSON 文件路径（可选，不指定时进入交互模式）",
)
@click.option(
    "--surgery-type",
    "-s",
    type=str,
    default="",
    help="拟施手术类型",
)
@click.option(
    "--anesthesia-type",
    "-a",
    type=str,
    default="",
    help="麻醉方式",
)
@click.option(
    "--department",
    "-d",
    type=str,
    default="",
    help="科室",
)
@click.option(
    "--urgency",
    type=click.Choice(["择期", "限期", "急诊"]),
    default="择期",
    help="手术紧迫性",
)
@click.option(
    "--output",
    "-o",
    type=str,
    help="输出报告文件路径（可选）",
)
@click.option(
    "--format",
    "-f",
    "output_format",
    type=click.Choice(REPORT_FORMATS),
    default="text",
    help="输出报告格式",
)
@click.pass_context
def single(
    ctx: click.Context,
    input_data: Optional[str],
    surgery_type: str,
    anesthesia_type: str,
    department: str,
    urgency: str,
    output: Optional[str],
    output_format: str,
) -> None:
    """
    单患者术前检验预审

    支持两种模式：
    1. 交互式输入：通过命令行逐项输入患者检验数据
    2. 文件输入：指定 JSON 文件读取患者数据
    """
    rules_file = ctx.obj["rules_file"]
    field_mapping_file = ctx.obj["field_mapping_file"]
    solver_timeout = ctx.obj["solver_timeout"]
    verbose = ctx.obj["verbose"]

    try:
        # 确定输出文件
        output_file = Path(output) if output else None

        # 如果指定了输入文件，从文件读取
        if input_data:
            import json
            input_path = Path(input_data)
            if not input_path.exists():
                click.echo(f"错误：输入文件不存在: {input_path}", err=True)
                sys.exit(1)

            with open(input_path, "r", encoding="utf-8") as f:
                patient_data = json.load(f)

            # 创建引擎并分析
            engine = get_engine(rules_file, field_mapping_file, solver_timeout, True)
            result = engine.analyze(
                patient_data=patient_data,
                surgery_type=surgery_type,
                anesthesia_type=anesthesia_type,
                department=department,
                urgency=urgency,
            )

            # 生成报告
            report = engine.generate_report(result, output_format, output_file)
            click.echo(report)

        else:
            # 交互式输入模式
            click.echo("=" * 60)
            click.echo("单患者术前检验预审 - 交互式输入模式")
            click.echo("=" * 60)
            click.echo()

            # 收集患者信息
            patient_id = click.prompt("患者ID", type=str)
            name = click.prompt("姓名", type=str, default="")
            gender = click.prompt("性别（男/女）", type=str, default="")
            age = click.prompt("年龄", type=int, default=0)

            if not surgery_type:
                surgery_type = click.prompt("拟施手术类型", type=str, default="")
            if not anesthesia_type:
                anesthesia_type = click.prompt("麻醉方式", type=str, default="")
            if not department:
                department = click.prompt("科室", type=str, default="")

            click.echo()
            click.echo("-" * 40)
            click.echo("请输入检验结果（直接回车跳过）：")
            click.echo("-" * 40)

            # 检验指标输入
            lab_data: Dict[str, Any] = {}

            # 必填检验指标
            lab_fields = [
                ("Hb", "血红蛋白 (g/L)"),
                ("WBC", "白细胞计数 (×10⁹/L)"),
                ("PLT", "血小板计数 (×10⁹/L)"),
                ("PT", "凝血酶原时间 (秒)"),
                ("APTT", "活化部分凝血活酶时间 (秒)"),
                ("Cr", "肌酐 (μmol/L)"),
                ("BUN", "尿素氮 (mmol/L)"),
                ("GLU", "血糖 (mmol/L)"),
                ("K", "血钾 (mmol/L)"),
                ("Na", "血钠 (mmol/L)"),
            ]

            # 可选检验指标
            optional_lab_fields = [
                ("Hct", "红细胞压积 (%)"),
                ("FBG", "纤维蛋白原 (g/L)"),
                ("Alb", "白蛋白 (g/L)"),
                ("ALT", "谷丙转氨酶 (U/L)"),
                ("AST", "谷草转氨酶 (U/L)"),
                ("TBiL", "总胆红素 (μmol/L)"),
                ("Cl", "血氯 (mmol/L)"),
                ("ECG", "心电图结论"),
                ("Chest_Xray", "胸片结论"),
            ]

            for field, prompt_text in lab_fields:
                value = click.prompt(f"  {prompt_text}", type=str, default="")
                if value:
                    try:
                        lab_data[field] = float(value)
                    except ValueError:
                        lab_data[field] = value

            click.echo()
            click.echo("可选指标：")
            for field, prompt_text in optional_lab_fields:
                value = click.prompt(f"  {prompt_text}", type=str, default="")
                if value:
                    lab_data[field] = value

            click.echo()
            click.echo("正在分析，请稍候...")

            # 构建患者数据
            patient_data = {
                "patient_id": patient_id,
                "name": name,
                "gender": gender,
                "age": age,
                "surgery_type": surgery_type,
                **lab_data,
            }

            # 创建引擎并分析
            engine = get_engine(rules_file, field_mapping_file, solver_timeout, True)
            result = engine.analyze(
                patient_data=patient_data,
                surgery_type=surgery_type,
                anesthesia_type=anesthesia_type,
                department=department,
                urgency=urgency,
            )

            # 生成报告
            click.echo()
            report = engine.generate_report(result, output_format, output_file)
            click.echo(report)

            if output_file:
                click.echo(f"\n报告已保存至: {output_file}")

    except PreopSafetyError as e:
        click.echo(f"错误：{e}", err=True)
        if verbose:
            import traceback
            traceback.print_exc()
        sys.exit(1)
    except Exception as e:
        click.echo(f"未知错误：{e}", err=True)
        if verbose:
            import traceback
            traceback.print_exc()
        sys.exit(1)


@cli.command("batch")
@click.option(
    "--input",
    "-i",
    "input_csv",
    type=str,
    required=True,
    help="患者数据 CSV 文件路径",
)
@click.option(
    "--surgery-type",
    "-s",
    type=str,
    default="",
    help="默认手术类型（CSV 中无手术类型时使用）",
)
@click.option(
    "--anesthesia-type",
    "-a",
    type=str,
    default="",
    help="默认麻醉方式",
)
@click.option(
    "--department",
    "-d",
    type=str,
    default="",
    help="默认科室",
)
@click.option(
    "--urgency",
    type=click.Choice(["择期", "限期", "急诊"]),
    default="择期",
    help="默认手术紧迫性",
)
@click.option(
    "--output",
    "-o",
    "output_file",
    type=str,
    required=True,
    help="输出 JSON Lines 文件路径",
)
@click.pass_context
def batch(
    ctx: click.Context,
    input_csv: str,
    surgery_type: str,
    anesthesia_type: str,
    department: str,
    urgency: str,
    output_file: str,
) -> None:
    """
    批量分析 CSV 文件中的所有患者

    CSV 文件格式：
    - 必须包含 patient_id 列
    - 其他列为检验指标名称或患者信息
    - 支持的字段：Hb, WBC, PLT, PT, APTT, Cr, BUN, GLU, K, Na 等
    """
    rules_file = ctx.obj["rules_file"]
    field_mapping_file = ctx.obj["field_mapping_file"]
    solver_timeout = ctx.obj["solver_timeout"]
    verbose = ctx.obj["verbose"]

    try:
        input_path = Path(input_csv)
        if not input_path.exists():
            click.echo(f"错误：输入文件不存在: {input_path}", err=True)
            sys.exit(1)

        output_path = Path(output_file)

        click.echo("=" * 60)
        click.echo("批量患者术前检验分析")
        click.echo("=" * 60)
        click.echo(f"输入文件: {input_path}")
        click.echo(f"输出文件: {output_path}")
        click.echo()

        # 创建引擎并批量分析
        engine = get_engine(rules_file, field_mapping_file, solver_timeout, True)
        summary = engine.analyze_batch(
            csv_path=input_path,
            output_file=output_path,
            surgery_type=surgery_type,
            anesthesia_type=anesthesia_type,
            department=department,
            urgency=urgency,
            show_progress=True,
        )

        # 显示汇总结果
        click.echo()
        click.echo("=" * 60)
        click.echo("批量分析完成")
        click.echo("=" * 60)
        click.echo(f"总患者数: {summary['total_patients']}")
        click.echo(f"成功分析: {summary['analyzed_count']}")
        click.echo(f"分析异常: {summary['error_count']}")
        click.echo()
        click.echo("风险分布:")
        rd = summary["risk_distribution"]
        click.echo(f"  绿灯 (安全):     {rd['green']} 人")
        click.echo(f"  黄灯 (需关注):   {rd['yellow']} 人")
        click.echo(f"  红灯 (需谨慎):   {rd['red']} 人")

        if summary["top_violations"]:
            click.echo()
            click.echo("高频禁忌项 TOP 10:")
            for i, v in enumerate(summary["top_violations"], 1):
                click.echo(f"  {i}. [{v['rule_id']}] {v['rule_name']}: {v['count']} 次")

        click.echo()
        click.echo(f"详细结果已保存至: {output_path}")

    except PreopSafetyError as e:
        click.echo(f"错误：{e}", err=True)
        if verbose:
            import traceback
            traceback.print_exc()
        sys.exit(1)
    except Exception as e:
        click.echo(f"未知错误：{e}", err=True)
        if verbose:
            import traceback
            traceback.print_exc()
        sys.exit(1)


@cli.command("check-config")
@click.pass_context
def check_config(ctx: click.Context) -> None:
    """
    验证规则文件和字段映射配置是否有效
    """
    rules_file = ctx.obj["rules_file"]
    field_mapping_file = ctx.obj["field_mapping_file"]
    verbose = ctx.obj["verbose"]

    try:
        click.echo("正在验证配置...")

        errors = []

        # 检查规则文件
        rules_path = Path(rules_file)
        if not rules_path.exists():
            errors.append(f"规则文件不存在: {rules_file}")
        else:
            try:
                engine = get_engine(rules_file, field_mapping_file, 30, False)
                kb = engine.get_knowledge_base()
                click.echo(f"✓ 规则文件有效: {rules_file}")
                click.echo(f"  规则数量: {kb.rule_count}")
            except Exception as e:
                errors.append(f"规则文件解析错误: {e}")

        # 检查字段映射文件
        mapping_path = Path(field_mapping_file)
        if not mapping_path.exists():
            errors.append(f"字段映射文件不存在: {field_mapping_file}")
        else:
            try:
                from src.field_mapping import load_field_mappings_from_csv
                mappings = load_field_mappings_from_csv(field_mapping_file)
                click.echo(f"✓ 字段映射文件有效: {field_mapping_file}")
                click.echo(f"  映射数量: {len(mappings)}")
            except Exception as e:
                errors.append(f"字段映射文件解析错误: {e}")

        # 输出错误
        if errors:
            click.echo()
            click.echo("配置错误：")
            for error in errors:
                click.echo(f"  ✗ {error}")
            sys.exit(1)
        else:
            click.echo()
            click.echo("所有配置验证通过！")

    except Exception as e:
        click.echo(f"验证过程出错：{e}", err=True)
        if verbose:
            import traceback
            traceback.print_exc()
        sys.exit(1)


@cli.command("doctor-report")
@click.option(
    "--input",
    "-i",
    "input_data",
    type=str,
    required=True,
    help="患者数据 JSON 文件路径",
)
@click.option(
    "--surgery-type",
    "-s",
    type=str,
    default="",
    help="拟施手术类型",
)
@click.option(
    "--output",
    "-o",
    type=str,
    help="输出报告文件路径（可选）",
)
@click.pass_context
def doctor_report(
    ctx: click.Context,
    input_data: str,
    surgery_type: str,
    output: Optional[str],
) -> None:
    """
    生成医生友好的简洁预审报告

    相比完整报告，去除技术细节，保留核心信息：
    - 风险等级（明确）
    - 核心禁忌项（简要）
    - 处置建议（明确）
    """
    rules_file = ctx.obj["rules_file"]
    field_mapping_file = ctx.obj["field_mapping_file"]
    solver_timeout = ctx.obj["solver_timeout"]
    verbose = ctx.obj["verbose"]

    try:
        import json
        input_path = Path(input_data)
        if not input_path.exists():
            click.echo(f"错误：输入文件不存在: {input_path}", err=True)
            sys.exit(1)

        with open(input_path, "r", encoding="utf-8") as f:
            patient_data = json.load(f)

        # 创建引擎并分析
        engine = get_engine(rules_file, field_mapping_file, solver_timeout, True)
        result = engine.analyze(
            patient_data=patient_data,
            surgery_type=surgery_type,
        )

        # 生成简洁报告
        output_file = Path(output) if output else None

        patient_id = patient_data.get("patient_id", "未知")
        risk_level = result.risk_level.value.upper()
        violations = result.violations

        # 输出简洁报告
        click.echo()
        click.echo("=" * 50)
        click.echo("术前检验预审报告（简明版）")
        click.echo("=" * 50)
        click.echo()
        click.echo(f"患者ID: {patient_id}")
        click.echo(f"风险等级: {risk_level}")

        if risk_level == "GREEN":
            click.echo()
            click.echo("✓ 检验结果无明显禁忌，可按计划进行手术。")
        elif risk_level == "YELLOW":
            click.echo()
            click.echo("⚠ 注意：存在以下需要关注的问题：")
            for v in violations:
                click.echo(f"  - {v.indicator}: {v.current_value} ({v.threshold})")
                click.echo(f"    建议: {v.suggested_action}")
        else:  # RED
            click.echo()
            click.echo("✗ 存在手术禁忌，建议暂缓手术：")
            for v in violations:
                click.echo(f"  - {v.indicator}: {v.current_value} ({v.threshold})")
                click.echo(f"    {v.description}")
                click.echo(f"    建议: {v.suggested_action}")

        click.echo()
        click.echo(f"报告生成时间: {result.analysis_time}")

        if output_file:
            with open(output_file, "w", encoding="utf-8") as f:
                f.write(f"术前检验预审报告（简明版）\n")
                f.write(f"患者ID: {patient_id}\n")
                f.write(f"风险等级: {risk_level}\n")
                if violations:
                    f.write(f"禁忌项数量: {len(violations)}\n")
                f.write(f"报告生成时间: {result.analysis_time}\n")
            click.echo(f"\n报告已保存至: {output_file}")

    except PreopSafetyError as e:
        click.echo(f"错误：{e}", err=True)
        if verbose:
            import traceback
            traceback.print_exc()
        sys.exit(1)
    except Exception as e:
        click.echo(f"未知错误：{e}", err=True)
        if verbose:
            import traceback
            traceback.print_exc()
        sys.exit(1)


def main():
    """CLI 入口函数"""
    cli(obj={})


if __name__ == "__main__":
    main()