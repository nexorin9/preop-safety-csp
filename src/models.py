"""
术前安全约束求解预警系统 - 数据模型
定义患者术前检验、手术信息、风险等级等核心数据结构
"""

from dataclasses import dataclass, field
from enum import Enum
from typing import Optional, Dict, Any, List


class RiskLevel(Enum):
    """风险等级枚举"""
    GREEN = "green"   # 安全，可进行手术
    YELLOW = "yellow" # 存在禁忌风险，需要关注
    RED = "red"       # 存在严重禁忌，暂缓手术


@dataclass
class LabResult:
    """
    检验结果数据类

    Attributes:
        name: 指标名称（标准名）
        value: 检验值（数值或文本字符串）
        unit: 单位
        reference_range: 参考范围（字符串形式，如 "120-160"）
        is_abnormal: 是否异常
        original_name: 原始字段名（来自 HIS/LIS）
    """
    name: str
    value: Any  # Union[float, str] - numeric values or text strings for conclusion fields
    unit: str = ""
    reference_range: str = ""
    is_abnormal: bool = False
    original_name: Optional[str] = None

    # 文本字段名称列表（这些字段的值保留为字符串）
    TEXT_FIELD_NAMES = {'ECG_conclusion', 'Chest_Xray_conclusion'}

    def __post_init__(self):
        """类型转换：数值转为 float，文本字段保留字符串"""
        # 如果已经是数值类型，直接转换
        if isinstance(self.value, (int, float)):
            self.value = float(self.value)
            return

        # 如果是字符串且是文本字段，保留为字符串
        if isinstance(self.value, str):
            if self.name in self.TEXT_FIELD_NAMES:
                return  # 保留原始字符串
            # 尝试转换为数值
            try:
                self.value = float(self.value)
            except (ValueError, TypeError):
                # 无法转换，保留为字符串
                pass
            return

        # 其他类型，尝试转换为 float
        try:
            self.value = float(self.value)
        except (ValueError, TypeError):
            self.value = 0.0

    def to_dict(self) -> Dict[str, Any]:
        """转为字典格式"""
        return {
            "name": self.name,
            "value": self.value,
            "unit": self.unit,
            "reference_range": self.reference_range,
            "is_abnormal": self.is_abnormal,
            "original_name": self.original_name,
        }


@dataclass
class PatientData:
    """
    患者术前检验数据结构

    Attributes:
        patient_id: 患者ID
        name: 姓名
        gender: 性别
        age: 年龄
        surgery_type: 拟施手术类型
        lab_results: 检验结果字典 {指标名: LabResult}
    """
    patient_id: str
    name: str = ""
    gender: str = ""
    age: int = 0
    surgery_type: str = ""
    lab_results: Dict[str, LabResult] = field(default_factory=dict)

    def get_lab_value(self, name: str) -> Optional[float]:
        """获取某项检验的值"""
        if name in self.lab_results:
            return self.lab_results[name].value
        return None

    def has_lab(self, name: str) -> bool:
        """检查是否有某项检验结果"""
        return name in self.lab_results

    def add_lab_result(self, lab: LabResult) -> None:
        """添加检验结果"""
        self.lab_results[lab.name] = lab

    def get_all_labs(self) -> List[LabResult]:
        """获取所有检验结果列表"""
        return list(self.lab_results.values())

    def to_dict(self) -> Dict[str, Any]:
        """转为字典格式"""
        return {
            "patient_id": self.patient_id,
            "name": self.name,
            "gender": self.gender,
            "age": self.age,
            "surgery_type": self.surgery_type,
            "lab_results": {k: v.to_dict() for k, v in self.lab_results.items()},
        }


@dataclass
class SurgeryCase:
    """
    手术信息数据类

    Attributes:
        surgery_name: 手术名称
        surgery_grade: 手术分级（如 I/II/III/IV，对应不同麻醉风险）
        anesthesia_type: 麻醉方式（全身麻醉、椎管内麻醉、神经阻滞等）
        department: 科室
        urgency: 手术紧迫性（择期/限期/急诊）
    """
    surgery_name: str
    surgery_grade: str = ""
    anesthesia_type: str = ""
    department: str = ""
    urgency: str = "择期"  # 择期/限期/急诊

    def to_dict(self) -> Dict[str, Any]:
        """转为字典格式"""
        return {
            "surgery_name": self.surgery_name,
            "surgery_grade": self.surgery_grade,
            "anesthesia_type": self.anesthesia_type,
            "department": self.department,
            "urgency": self.urgency,
        }


@dataclass
class ViolationDetail:
    """
    冲突详情数据类

    Attributes:
        rule_id: 冲突对应的规则ID
        rule_name: 规则名称
        indicator: 冲突指标名
        current_value: 当前检验值
        threshold: 阈值/参考值
        severity: 严重程度（critical/warning）
        description: 冲突描述
        suggested_action: 建议措施
    """
    rule_id: str
    rule_name: str
    indicator: str
    current_value: float
    threshold: str
    severity: str
    description: str = ""
    suggested_action: str = ""

    def to_dict(self) -> Dict[str, Any]:
        """转为字典格式"""
        return {
            "rule_id": self.rule_id,
            "rule_name": self.rule_name,
            "indicator": self.indicator,
            "current_value": self.current_value,
            "threshold": self.threshold,
            "severity": self.severity,
            "description": self.description,
            "suggested_action": self.suggested_action,
        }


@dataclass
class AnalysisResult:
    """
    完整分析结果数据类

    Attributes:
        patient_id: 患者ID
        risk_level: 风险等级
        violations: 冲突列表
        surgery_case: 手术信息
        solver_stats: 求解器统计信息
        analysis_time: 分析时间戳
    """
    patient_id: str
    risk_level: RiskLevel
    violations: List[ViolationDetail] = field(default_factory=list)
    surgery_case: Optional[SurgeryCase] = None
    solver_stats: Dict[str, Any] = field(default_factory=dict)
    analysis_time: str = ""

    def has_violations(self) -> bool:
        """是否有冲突"""
        return len(self.violations) > 0

    def get_critical_count(self) -> int:
        """获取严重（critical）冲突数量"""
        return sum(1 for v in self.violations if v.severity == "critical")

    def get_warning_count(self) -> int:
        """获取警告（warning）冲突数量"""
        return sum(1 for v in self.violations if v.severity == "warning")

    def to_dict(self) -> Dict[str, Any]:
        """转为字典格式"""
        return {
            "patient_id": self.patient_id,
            "risk_level": self.risk_level.value,
            "violations": [v.to_dict() for v in self.violations],
            "surgery_case": self.surgery_case.to_dict() if self.surgery_case else None,
            "solver_stats": self.solver_stats,
            "analysis_time": self.analysis_time,
        }
