"""
术前安全约束求解预警系统 - 主分析引擎
协调 FieldMapper + KnowledgeBase + PreopSolver + ReportGenerator
"""

import logging
from datetime import datetime
from pathlib import Path
from typing import Optional, Dict, Any, List, Union

from src.config import (
    DEFAULT_RULES_FILE,
    DEFAULT_FIELD_MAPPING_FILE,
    DEFAULT_SOLVER_TIMEOUT_SECONDS,
)
from src.exceptions import (
    PreopSafetyError,
    DataLoadError,
    ConstraintParseError,
    SolverError,
    FieldMappingError,
    ValidationError,
)
from src.field_mapping import FieldMapper, load_field_mappings_from_csv
from src.knowledge_base import KnowledgeBase
from src.cpsat_solver import PreopSolver
from src.cpsat_variables import LabVariable, VariableSet, SurgeryContext, discretize_value
from src.models import (
    PatientData,
    SurgeryCase,
    LabResult,
    RiskLevel,
    ViolationDetail,
    AnalysisResult,
)
from src.report_generator import ReportGenerator


# 配置日志
def _setup_logger(name: str) -> logging.Logger:
    """设置模块日志器"""
    logger = logging.getLogger(name)
    if not logger.handlers:
        handler = logging.StreamHandler()
        formatter = logging.Formatter(
            "%(asctime)s - %(name)s - %(levelname)s - %(message)s"
        )
        handler.setFormatter(formatter)
        logger.addHandler(handler)
        logger.setLevel(logging.INFO)
    return logger


logger = _setup_logger(__name__)


class PreopSafetyEngine:
    """
    术前安全分析引擎

    协调各个模块完成术前检验结果的禁忌规则分析：
    1. FieldMapper: 字段映射和数据加载
    2. KnowledgeBase: 禁忌知识库
    3. PreopSolver: CP-SAT 约束求解器
    4. ReportGenerator: 报告生成

    Attributes:
        rules_file: 禁忌规则 YAML 文件路径
        field_mapping_file: 字段映射 CSV 文件路径
        solver_timeout: 求解器超时时间（秒）
        use_color: 报告中是否使用彩色输出
    """

    def __init__(
        self,
        rules_file: Optional[str] = None,
        field_mapping_file: Optional[str] = None,
        solver_timeout: int = DEFAULT_SOLVER_TIMEOUT_SECONDS,
        use_color: bool = True,
    ):
        """
        初始化术前安全分析引擎

        Args:
            rules_file: 禁忌规则 YAML 文件路径（默认使用 config 中的 DEFAULT_RULES_FILE）
            field_mapping_file: 字段映射 CSV 文件路径（默认使用 DEFAULT_FIELD_MAPPING_FILE）
            solver_timeout: 求解器超时时间（秒），默认 30 秒
            use_color: 报告中是否使用彩色输出，默认 True
        """
        self.rules_file = rules_file or str(DEFAULT_RULES_FILE)
        self.field_mapping_file = field_mapping_file or str(DEFAULT_FIELD_MAPPING_FILE)
        self.solver_timeout = solver_timeout
        self.use_color = use_color

        # 初始化各组件
        self._field_mapper: Optional[FieldMapper] = None
        self._knowledge_base: Optional[KnowledgeBase] = None
        self._report_generator: Optional[ReportGenerator] = None

        # 当前分析上下文
        self._current_patient: Optional[PatientData] = None
        self._current_surgery_case: Optional[SurgeryCase] = None
        self._current_result: Optional[AnalysisResult] = None

        # 加载知识库
        self._load_knowledge_base()

        logger.info(f"PreopSafetyEngine 初始化完成，规则文件: {self.rules_file}")

    def _load_knowledge_base(self) -> None:
        """
        加载禁忌知识库

        Raises:
            PreopSafetyError: 知识库加载失败
        """
        try:
            self._knowledge_base = KnowledgeBase(self.rules_file)
            logger.info(f"知识库加载成功，共 {self._knowledge_base.rule_count} 条规则")
        except DataLoadError as e:
            logger.error(f"知识库加载失败: {e}")
            raise PreopSafetyError(f"知识库加载失败: {e}") from e
        except ConstraintParseError as e:
            logger.error(f"知识库解析失败: {e}")
            raise PreopSafetyError(f"知识库解析失败: {e}") from e

    def reload_knowledge_base(self) -> None:
        """
        热重载禁忌知识库

        Raises:
            PreopSafetyError: 重载失败
        """
        logger.info("开始热重载知识库...")
        try:
            if self._knowledge_base:
                self._knowledge_base.reload()
                logger.info(f"知识库热重载成功，共 {self._knowledge_base.rule_count} 条规则")
        except DataLoadError as e:
            logger.error(f"知识库热重载失败: {e}")
            raise PreopSafetyError(f"知识库热重载失败: {e}") from e

    def get_field_mapper(self) -> FieldMapper:
        """
        获取字段映射器

        Returns:
            FieldMapper 实例
        """
        if self._field_mapper is None:
            # 加载额外的字段映射
            custom_mappings = {}
            try:
                if Path(self.field_mapping_file).exists():
                    custom_mappings = load_field_mappings_from_csv(self.field_mapping_file)
                    logger.info(f"加载额外字段映射 {len(custom_mappings)} 条")
            except DataLoadError as e:
                logger.warning(f"加载额外字段映射失败: {e}，使用默认映射")

            self._field_mapper = FieldMapper(custom_mappings)

        return self._field_mapper

    def set_field_mapping(self, custom_mappings: Dict[str, str]) -> None:
        """
        设置自定义字段映射

        Args:
            custom_mappings: 自定义字段映射字典
        """
        self._field_mapper = FieldMapper(custom_mappings)
        logger.info(f"设置自定义字段映射 {len(custom_mappings)} 条")

    def get_report_generator(self) -> ReportGenerator:
        """
        获取报告生成器

        Returns:
            ReportGenerator 实例
        """
        if self._report_generator is None:
            self._report_generator = ReportGenerator(use_color=self.use_color)
        return self._report_generator

    def load_patient_data(
        self,
        data: Union[Dict[str, Any], PatientData],
        surgery_type: Optional[str] = None,
        anesthesia_type: str = "",
        department: str = "",
        urgency: str = "择期",
    ) -> PatientData:
        """
        加载并验证患者数据

        Args:
            data: 患者数据（字典或 PatientData 对象）
            surgery_type: 拟施手术类型
            anesthesia_type: 麻醉方式
            department: 科室
            urgency: 手术紧迫性（择期/限期/急诊）

        Returns:
            PatientData 对象

        Raises:
            PreopSafetyError: 数据加载或验证失败
        """
        try:
            # 如果是字典，进行字段映射
            if isinstance(data, dict):
                mapper = self.get_field_mapper()

                # 分离患者信息和检验结果
                patient_info = {}
                lab_data = {}

                for key, value in data.items():
                    if value is None:
                        continue
                    # 检查是否是患者信息字段
                    is_patient_field = False
                    for standard_name, aliases in mapper._patient_mapping.items():
                        if key in aliases:
                            patient_info[standard_name] = value
                            is_patient_field = True
                            break
                    # 否则当作检验结果字段处理
                    if not is_patient_field:
                        std_name = mapper._find_standard_name(str(key))
                        if std_name:
                            lab_data[std_name] = value

                # 创建 PatientData
                patient = PatientData(
                    patient_id=patient_info.get("patient_id", ""),
                    name=patient_info.get("name", ""),
                    gender=patient_info.get("gender", ""),
                    age=int(patient_info.get("age", 0)) if patient_info.get("age") else 0,
                    surgery_type=surgery_type or patient_info.get("surgery_type", ""),
                )

                # 添加检验结果
                # 文本字段（如心电图结论、胸片结论）保留原始字符串
                TEXT_FIELDS = {'ECG_conclusion', 'Chest_Xray_conclusion'}
                for lab_name, lab_value in lab_data.items():
                    if lab_value is not None:
                        # 对于文本字段，保留原始字符串值
                        if isinstance(lab_value, str) and lab_name in TEXT_FIELDS:
                            lab = LabResult(
                                name=lab_name,
                                value=lab_value,  # type: ignore
                            )
                        else:
                            try:
                                num_value = float(lab_value) if not isinstance(lab_value, str) else 0.0
                            except (ValueError, TypeError):
                                num_value = 0.0
                            lab = LabResult(
                                name=lab_name,
                                value=num_value,
                            )
                        patient.add_lab_result(lab)

            elif isinstance(data, PatientData):
                patient = data
                if surgery_type:
                    patient.surgery_type = surgery_type
                patient_info = {}  # PatientData对象没有提取的patient_info

            else:
                raise ValidationError(f"不支持的数据类型: {type(data)}")

            # 验证必填字段
            if not patient.patient_id:
                raise ValidationError("患者ID不能为空")

            self._current_patient = patient

            # 创建手术案例
            # 优先使用患者数据中的手术紧迫性，其次使用函数参数
            effective_urgency = patient_info.get("surgery_urgency", urgency)
            self._current_surgery_case = SurgeryCase(
                surgery_name=patient.surgery_type or surgery_type or "",
                surgery_grade="",
                anesthesia_type=anesthesia_type or patient_info.get("anesthesia_type", ""),
                department=department or patient_info.get("department", ""),
                urgency=effective_urgency,
            )

            logger.info(f"患者数据加载成功: {patient.patient_id}")
            return patient

        except (DataLoadError, FieldMappingError, ValidationError) as e:
            logger.error(f"患者数据加载失败: {e}")
            raise PreopSafetyError(f"患者数据加载失败: {e}") from e

    def load_patient_data_from_csv(
        self,
        csv_path: Union[str, Path],
        patient_id: Optional[str] = None,
        surgery_type: Optional[str] = None,
        anesthesia_type: str = "",
        department: str = "",
        urgency: str = "择期",
    ) -> PatientData:
        """
        从 CSV 文件加载患者数据

        Args:
            csv_path: CSV 文件路径
            patient_id: 患者ID（用于从 CSV 中筛选特定患者）
            surgery_type: 拟施手术类型
            anesthesia_type: 麻醉方式
            department: 科室
            urgency: 手术紧迫性

        Returns:
            PatientData 对象

        Raises:
            PreopSafetyError: 数据加载失败
        """
        try:
            import pandas as pd

            # 直接读取 CSV 文件
            df = pd.read_csv(csv_path)

            if len(df) == 0:
                raise ValidationError("CSV 文件为空")

            # 获取第一行数据作为患者信息
            first_row = df.iloc[0].to_dict()

            # 分离患者信息和检验结果
            mapper = self.get_field_mapper()
            patient_info = {}
            lab_data = {}

            for key, value in first_row.items():
                if pd.isna(value) or value is None:
                    continue
                # 检查是否是患者信息字段
                is_patient_field = False
                for standard_name, aliases in mapper._patient_mapping.items():
                    if key in aliases:
                        patient_info[standard_name] = value
                        is_patient_field = True
                        break
                # 否则当作检验结果字段处理
                if not is_patient_field:
                    std_name = mapper._find_standard_name(str(key))
                    if std_name:
                        lab_data[std_name] = value

            # 创建 PatientData
            patient = PatientData(
                patient_id=patient_info.get("patient_id", ""),
                name=patient_info.get("name", ""),
                gender=patient_info.get("gender", ""),
                age=int(patient_info.get("age", 0)) if patient_info.get("age") else 0,
                surgery_type=surgery_type or patient_info.get("surgery_type", ""),
            )

            # 添加检验结果
            # 文本字段（如心电图结论、胸片结论）保留原始字符串
            TEXT_FIELDS = {'ECG_conclusion', 'Chest_Xray_conclusion'}
            for lab_name, lab_value in lab_data.items():
                if lab_value is not None:
                    # 对于文本字段，保留原始字符串值
                    if isinstance(lab_value, str) and lab_name in TEXT_FIELDS:
                        lab = LabResult(
                            name=lab_name,
                            value=lab_value,  # type: ignore
                        )
                    else:
                        try:
                            num_value = float(lab_value) if not isinstance(lab_value, str) else 0.0
                        except (ValueError, TypeError):
                            num_value = 0.0
                        lab = LabResult(
                            name=lab_name,
                            value=num_value,
                        )
                    patient.add_lab_result(lab)

            # 验证必填字段
            if not patient.patient_id:
                raise ValidationError("患者ID不能为空")

            self._current_patient = patient

            # 创建手术案例
            self._current_surgery_case = SurgeryCase(
                surgery_name=patient.surgery_type or surgery_type or "",
                surgery_grade="",
                anesthesia_type=anesthesia_type,
                department=department,
                urgency=urgency,
            )

            logger.info(f"患者数据从 CSV 加载成功: {patient.patient_id}")
            return patient

        except (DataLoadError, FieldMappingError, ValidationError) as e:
            logger.error(f"从 CSV 加载患者数据失败: {e}")
            raise PreopSafetyError(f"从 CSV 加载患者数据失败: {e}") from e

    def analyze(
        self,
        patient_data: Optional[Union[Dict[str, Any], PatientData]] = None,
        surgery_type: Optional[str] = None,
        anesthesia_type: str = "",
        department: str = "",
        urgency: str = "择期",
    ) -> AnalysisResult:
        """
        执行完整术前安全分析

        Args:
            patient_data: 患者数据（字典或 PatientData 对象）
            surgery_type: 拟施手术类型
            anesthesia_type: 麻醉方式
            department: 科室
            urgency: 手术紧迫性（择期/限期/急诊）

        Returns:
            AnalysisResult 分析结果

        Raises:
            PreopSafetyError: 分析过程出错
        """
        try:
            # 1. 加载患者数据
            if patient_data is not None:
                self.load_patient_data(
                    patient_data,
                    surgery_type=surgery_type,
                    anesthesia_type=anesthesia_type,
                    department=department,
                    urgency=urgency,
                )
            elif self._current_patient is None:
                raise PreopSafetyError("未提供患者数据")

            patient = self._current_patient
            surgery_case = self._current_surgery_case

            logger.info(f"开始分析患者 {patient.patient_id}，手术类型: {surgery_case.surgery_name}")

            # 2. 构建 CP-SAT 变量
            variable_set = self._build_variable_set(patient)

            # 3. 构建手术上下文
            surgery_context = SurgeryContext(
                surgery_type=surgery_case.surgery_name,
                anesthesia_type=surgery_case.anesthesia_type,
                department=surgery_case.department,
                urgency=surgery_case.urgency,
            )

            # 4. 创建并运行求解器
            solver = PreopSolver(
                variable_set=variable_set,
                surgery_context=surgery_context,
                knowledge_base=self._knowledge_base,
                solver_timeout=self.solver_timeout,
            )

            solver_result = solver.solve_and_analyze()

            # 5. 构建 AnalysisResult
            result = AnalysisResult(
                patient_id=patient.patient_id,
                risk_level=solver_result.risk_level,
                violations=solver_result.violations,
                surgery_case=surgery_case,
                solver_stats={
                    "solve_time_seconds": solver_result.stats.solve_time_seconds,
                    "status": solver_result.stats.status,
                    "num_rules": len(solver_result.constraint_result.constraints) if solver_result.constraint_result else 0,
                    "num_violations": len(solver_result.violations),
                    "total_weight": solver_result.constraint_result.total_weight if solver_result.constraint_result else 0,
                },
                analysis_time=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            )

            self._current_result = result

            # 6. 记录日志
            risk_text = {
                RiskLevel.GREEN: "安全",
                RiskLevel.YELLOW: "存在禁忌风险",
                RiskLevel.RED: "存在严重禁忌",
            }.get(result.risk_level, "未知")

            logger.info(
                f"分析完成: 患者 {patient.patient_id}，"
                f"风险等级: {result.risk_level.value} ({risk_text})，"
                f"冲突数量: {len(result.violations)}"
            )

            return result

        except (DataLoadError, ConstraintParseError, SolverError, ValidationError) as e:
            logger.error(f"分析过程出错: {e}")
            raise PreopSafetyError(f"分析过程出错: {e}") from e

    def _build_variable_set(self, patient: PatientData) -> VariableSet:
        """
        为患者构建 CP-SAT 变量集合

        Args:
            patient: 患者数据

        Returns:
            VariableSet 对象
        """
        variable_set = VariableSet()

        # 从 field_mapper 获取参考范围
        mapper = self.get_field_mapper()

        for lab_name, lab_result in patient.lab_results.items():
            # 获取参考范围
            ref_range = None
            if hasattr(mapper, 'REFERENCE_RANGES'):
                ref_range = mapper.REFERENCE_RANGES.get(lab_name)

            ref_low = ref_range.get("min") if ref_range else None
            ref_high = ref_range.get("max") if ref_range else None
            unit = ref_range.get("unit", "") if ref_range else lab_result.unit

            variable = LabVariable(
                name=lab_name,
                current_value=lab_result.value,
                ref_low=ref_low,
                ref_high=ref_high,
                unit=unit,
            )
            variable_set.add_variable(variable)

        return variable_set

    def generate_report(
        self,
        result: Optional[AnalysisResult] = None,
        output_format: str = "text",
        output_file: Optional[Path] = None,
    ) -> str:
        """
        生成分析报告

        Args:
            result: 分析结果（默认使用最近一次分析结果）
            output_format: 输出格式（text/csv/json）
            output_file: 输出文件路径（可选）

        Returns:
            报告内容字符串

        Raises:
            PreopSafetyError: 报告生成失败
        """
        try:
            if result is None:
                result = self._current_result

            if result is None:
                raise PreopSafetyError("没有可用的分析结果")

            generator = self.get_report_generator()

            if output_format == "text":
                return generator.generate_text_report(
                    result, self._current_patient, output_file
                )
            elif output_format == "csv":
                return generator.generate_csv_report(
                    result, self._current_patient, output_file
                )
            elif output_format == "json":
                return generator.generate_json_report(
                    result, self._current_patient, output_file
                )
            else:
                raise ValidationError(f"不支持的报告格式: {output_format}")

        except (ValidationError, PreopSafetyError) as e:
            logger.error(f"报告生成失败: {e}")
            raise

    def get_last_result(self) -> Optional[AnalysisResult]:
        """
        获取最近一次分析结果

        Returns:
            最近一次 AnalysisResult，如果没有则返回 None
        """
        return self._current_result

    def get_knowledge_base(self) -> KnowledgeBase:
        """
        获取禁忌知识库

        Returns:
            KnowledgeBase 实例
        """
        return self._knowledge_base

    def __repr__(self) -> str:
        return (
            f"PreopSafetyEngine("
            f"rules={self.rules_file}, "
            f"field_mapping={self.field_mapping_file}, "
            f"timeout={self.solver_timeout}s)"
        )

    def analyze_batch(
        self,
        csv_path: Union[str, Path],
        output_file: Optional[Path] = None,
        surgery_type: Optional[str] = None,
        anesthesia_type: str = "",
        department: str = "",
        urgency: str = "择期",
        show_progress: bool = True,
    ) -> Dict[str, Any]:
        """
        批量分析 CSV 中的所有患者

        Args:
            csv_path: CSV 文件路径
            output_file: JSON Lines 输出文件路径（可选）
            surgery_type: 默认手术类型（CSV 中无手术类型时使用）
            anesthesia_type: 默认麻醉方式
            department: 默认科室
            urgency: 默认手术紧迫性
            show_progress: 是否显示进度

        Returns:
            包含分析结果和聚合统计的字典

        Raises:
            PreopSafetyError: 批量分析过程出错
        """
        import pandas as pd
        from collections import Counter

        try:
            # 1. 读取 CSV 文件
            if show_progress:
                logger.info(f"开始读取 CSV 文件: {csv_path}")

            df = pd.read_csv(csv_path)

            if len(df) == 0:
                raise DataLoadError("CSV 文件为空")

            total_patients = len(df)
            if show_progress:
                logger.info(f"共 {total_patients} 条患者记录待分析")

            # 2. 初始化结果收集
            results: List[AnalysisResult] = []
            patient_ids: List[str] = []
            errors: List[Dict[str, Any]] = []

            # 3. 逐患者分析
            for idx, row in df.iterrows():
                try:
                    # 转换行为字典
                    row_dict = row.to_dict()

                    # 跳过空行
                    if all(pd.isna(v) for v in row_dict.values()):
                        continue

                    # 获取患者ID
                    patient_id = None
                    for key in ["patient_id", "患者ID", "住院号", "门诊号"]:
                        if key in row_dict and not pd.isna(row_dict[key]):
                            patient_id = str(row_dict[key])
                            break

                    if not patient_id:
                        patient_id = f"P{idx+1}"

                    patient_ids.append(patient_id)

                    if show_progress:
                        logger.info(f"[{idx+1}/{total_patients}] 正在分析患者: {patient_id}")

                    # 提取患者信息和检验数据
                    mapper = self.get_field_mapper()
                    patient_info = {}
                    lab_data = {}

                    for key, value in row_dict.items():
                        if pd.isna(value) or value is None:
                            continue

                        # 检查是否是患者信息字段
                        is_patient_field = False
                        for std_name, aliases in mapper._patient_mapping.items():
                            if key in aliases:
                                patient_info[std_name] = value
                                is_patient_field = True
                                break

                        # 否则当作检验结果字段处理
                        if not is_patient_field:
                            std_name = mapper._find_standard_name(str(key))
                            if std_name:
                                lab_data[std_name] = value

                    # 构建 PatientData
                    patient = PatientData(
                        patient_id=patient_id,
                        name=str(patient_info.get("name", "")),
                        gender=str(patient_info.get("gender", "")),
                        age=int(patient_info.get("age", 0)) if patient_info.get("age") and not pd.isna(patient_info.get("age")) else 0,
                        surgery_type=str(surgery_type or patient_info.get("surgery_type", "")),
                    )

                    # 添加检验结果
                    # 文本字段（如心电图结论、胸片结论）保留原始字符串
                    TEXT_FIELDS = {'ECG_conclusion', 'Chest_Xray_conclusion'}
                    for lab_name, lab_value in lab_data.items():
                        if lab_value is not None and not pd.isna(lab_value):
                            # 对于文本字段，保留原始字符串值
                            if isinstance(lab_value, str) and lab_name in TEXT_FIELDS:
                                lab = LabResult(
                                    name=lab_name,
                                    value=lab_value,  # type: ignore
                                )
                            else:
                                try:
                                    num_value = float(lab_value) if not isinstance(lab_value, str) else 0.0
                                except (ValueError, TypeError):
                                    num_value = 0.0
                                lab = LabResult(name=lab_name, value=num_value)
                            patient.add_lab_result(lab)

                    # 设置手术案例
                    current_surgery_type = surgery_type or patient_info.get("surgery_type", "")
                    surgery_case = SurgeryCase(
                        surgery_name=current_surgery_type,
                        surgery_grade="",
                        anesthesia_type=anesthesia_type or str(patient_info.get("anesthesia_type", "")),
                        department=department or str(patient_info.get("department", "")),
                        urgency=urgency,
                    )

                    # 构建 CP-SAT 变量
                    variable_set = self._build_variable_set(patient)

                    # 构建手术上下文
                    surgery_context = SurgeryContext(
                        surgery_type=surgery_case.surgery_name,
                        anesthesia_type=surgery_case.anesthesia_type,
                        department=surgery_case.department,
                        urgency=surgery_case.urgency,
                    )

                    # 运行求解器
                    solver = PreopSolver(
                        variable_set=variable_set,
                        surgery_context=surgery_context,
                        knowledge_base=self._knowledge_base,
                        solver_timeout=self.solver_timeout,
                    )

                    solver_result = solver.solve_and_analyze()

                    # 构建分析结果
                    result = AnalysisResult(
                        patient_id=patient_id,
                        risk_level=solver_result.risk_level,
                        violations=solver_result.violations,
                        surgery_case=surgery_case,
                        solver_stats={
                            "solve_time_seconds": solver_result.stats.solve_time_seconds,
                            "status": solver_result.stats.status,
                            "num_rules": len(solver_result.constraint_result.constraints) if solver_result.constraint_result else 0,
                            "num_violations": len(solver_result.violations),
                            "total_weight": solver_result.constraint_result.total_weight if solver_result.constraint_result else 0,
                        },
                        analysis_time=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                    )

                    results.append(result)

                except Exception as e:
                    error_msg = f"分析患者 {patient_ids[-1] if patient_ids else idx} 时出错: {str(e)}"
                    logger.warning(error_msg)
                    errors.append({
                        "index": idx,
                        "patient_id": patient_ids[-1] if patient_ids else f"Row{idx}",
                        "error": str(e),
                    })

            # 4. 聚合统计
            risk_counts = Counter(r.risk_level.value for r in results)
            green_count = risk_counts.get("green", 0)
            yellow_count = risk_counts.get("yellow", 0)
            red_count = risk_counts.get("red", 0)

            # 高频禁忌项统计
            violation_counter = Counter()
            for result in results:
                for violation in result.violations:
                    violation_counter[(violation.rule_id, violation.rule_name)] += 1

            top_violations = [
                {
                    "rule_id": rule_id,
                    "rule_name": rule_name,
                    "count": count,
                }
                for (rule_id, rule_name), count in violation_counter.most_common(10)
            ]

            # 5. 导出 JSON Lines 格式
            if output_file:
                output_path = Path(output_file)
                output_path.parent.mkdir(parents=True, exist_ok=True)

                with open(output_path, "w", encoding="utf-8") as f:
                    for result in results:
                        import json
                        f.write(json.dumps(result.to_dict(), ensure_ascii=False) + "\n")

                if show_progress:
                    logger.info(f"批量结果已导出至: {output_path}")

            # 6. 返回汇总结果
            summary = {
                "total_patients": total_patients,
                "analyzed_count": len(results),
                "error_count": len(errors),
                "risk_distribution": {
                    "green": green_count,
                    "yellow": yellow_count,
                    "red": red_count,
                },
                "top_violations": top_violations,
                "results": [r.to_dict() for r in results],
                "errors": errors,
            }

            if show_progress:
                logger.info(
                    f"批量分析完成: 共 {len(results)} 个患者, "
                    f"绿{green_count}/黄{yellow_count}/红{red_count}, "
                    f"异常 {len(errors)} 条"
                )

            return summary

        except (DataLoadError, FieldMappingError, ValidationError) as e:
            logger.error(f"批量分析失败: {e}")
            raise PreopSafetyError(f"批量分析失败: {e}") from e
