"""
术前安全约束求解预警系统 - CP-SAT 变量定义模块
定义检验指标的 CP-SAT 变量结构、离散化方法和手术上下文
"""

from dataclasses import dataclass, field
from enum import Enum
from typing import Optional, Dict, List, Any, Tuple

from src.exceptions import ValidationError


class ValueRange(Enum):
    """检验值相对于参考范围的区间枚举"""
    UNKNOWN = "unknown"      # 值未知或缺失
    VERY_LOW = "very_low"    # 远低于参考范围
    LOW = "low"              # 低于参考范围
    NORMAL = "normal"        # 在参考范围内
    HIGH = "high"            # 高于参考范围
    VERY_HIGH = "very_high"  # 远高于参考范围


# 默认离散化区间边界（相对于参考范围的比例）
# 这些因子用于判断值是否在"边缘"地带
DEFAULT_DISCRETE_BOUNDS = {
    # 用于区分边界与核心正常值的因子
    # 例如 LOW_EDGE = 0.9 意味着 value < ref_low * 0.9 属于 LOW_EDGE
    "low_edge_factor": 0.9,      # ref_low 的这个比例以下算边缘低值
    "high_edge_factor": 1.1,     # ref_high 的这个比例以上算边缘高值
    # 用于区分 VERY 级别的因子
    "very_low_factor": 0.7,      # < ref_low * 此因子 算 VERY_LOW
    "very_high_factor": 1.5,     # > ref_high * 此因子 算 VERY_HIGH
}

# CP-SAT 域值映射
DOMAIN_VALUES = {
    ValueRange.VERY_LOW: -2,
    ValueRange.LOW: -1,
    ValueRange.NORMAL: 0,
    ValueRange.HIGH: 1,
    ValueRange.VERY_HIGH: 2,
    ValueRange.UNKNOWN: 0,  # 缺失值默认当作正常处理，避免过度报警
}


@dataclass
class LabVariable:
    """
    检验指标 CP-SAT 变量

    表示一个检验指标在 CP-SAT 约束求解模型中的变量，
    包含指标名、当前值、参考范围和离散化区间信息。

    Attributes:
        name: 指标标准名（如 Hb、Cr、K）
        current_value: 当前检验值（None 表示缺失）
        unit: 单位
        ref_low: 参考范围下限
        ref_high: 参考范围上限
        ref_unit: 参考范围单位
        discretization_bounds: 离散化边界配置
        is_unknown: 是否为缺失值
        original_name: 原始字段名（来自 HIS/LIS）
    """
    name: str
    current_value: Optional[float] = None
    unit: str = ""
    ref_low: Optional[float] = None
    ref_high: Optional[float] = None
    ref_unit: str = ""
    discretization_bounds: Dict[ValueRange, float] = field(
        default_factory=lambda: DEFAULT_DISCRETE_BOUNDS.copy()
    )
    is_unknown: bool = False
    original_name: Optional[str] = None

    def __post_init__(self):
        """初始化后处理：自动检测缺失值"""
        if self.current_value is None:
            self.is_unknown = True

    def get_value_range(self) -> ValueRange:
        """
        获取当前值相对于参考范围的区间

        Returns:
            ValueRange 枚举值
        """
        if self.is_unknown or self.current_value is None:
            return ValueRange.UNKNOWN

        value = self.current_value

        # 如果没有参考范围，假设在正常范围
        if self.ref_low is None and self.ref_high is None:
            return ValueRange.NORMAL

        bounds = self.discretization_bounds

        # 从 bounds 中提取因子
        low_edge = bounds.get("low_edge_factor", 0.9)
        high_edge = bounds.get("high_edge_factor", 1.1)
        very_low_factor = bounds.get("very_low_factor", 0.7)
        very_high_factor = bounds.get("very_high_factor", 1.5)

        # 计算各种阈值
        low_edge_threshold = self.ref_low * low_edge if self.ref_low else None
        very_low_threshold = self.ref_low * very_low_factor if self.ref_low else None
        high_edge_threshold = self.ref_high * high_edge if self.ref_high else None
        very_high_threshold = self.ref_high * very_high_factor if self.ref_high else None

        # 只有下限的情况（如 Cr 只有上限有意义）
        if self.ref_low is not None and self.ref_high is None:
            if value < very_low_threshold:
                return ValueRange.VERY_LOW
            elif value < self.ref_low:
                return ValueRange.LOW
            else:
                return ValueRange.NORMAL

        # 只有上限的情况（如某些酶只有上限有意义）
        if self.ref_low is None and self.ref_high is not None:
            if value > very_high_threshold:
                return ValueRange.VERY_HIGH
            elif value > self.ref_high:
                return ValueRange.HIGH
            else:
                return ValueRange.NORMAL

        # 完整范围（ref_low 和 ref_high 都有）
        if self.ref_low is not None and self.ref_high is not None:
            # 先检查 LOW 侧
            if value < very_low_threshold:
                return ValueRange.VERY_LOW
            elif value < self.ref_low:
                return ValueRange.LOW
            # 再检查 HIGH 侧
            elif value > very_high_threshold:
                return ValueRange.VERY_HIGH
            elif value > self.ref_high:
                return ValueRange.HIGH
            else:
                return ValueRange.NORMAL

        return ValueRange.NORMAL

    def get_domain_values(self) -> List[int]:
        """
        获取该变量在 CP-SAT 中的可行域值列表

        Returns:
            可行域值列表，如 [-2, -1, 0, 1, 2]
        """
        if self.is_unknown:
            # 缺失值可以是任何值
            return list(DOMAIN_VALUES.values())

        value_range = self.get_value_range()

        # 如果是 VERY_LOW 或 VERY_HIGH，返回扩展域
        if value_range in (ValueRange.VERY_LOW, ValueRange.VERY_HIGH):
            return list(DOMAIN_VALUES.values())

        # 正常情况，返回紧凑域
        return [DOMAIN_VALUES[ValueRange.VERY_LOW], DOMAIN_VALUES[ValueRange.NORMAL], DOMAIN_VALUES[ValueRange.VERY_HIGH]]

    def get_discrete_value(self) -> int:
        """
        获取当前值的离散化 CP-SAT 域值

        Returns:
            离散域值（-2 到 2）
        """
        if self.is_unknown:
            return DOMAIN_VALUES[ValueRange.UNKNOWN]
        return DOMAIN_VALUES[self.get_value_range()]

    def get_threshold_for_comparison(self, operator: str) -> Tuple[float, float]:
        """
        获取用于比较的阈值边界

        Args:
            operator: 比较运算符（lt/gt/le/ge）

        Returns:
            (下限, 上限) 元组
        """
        if self.ref_low is None:
            ref_low = float('-inf')
        else:
            ref_low = self.ref_low

        if self.ref_high is None:
            ref_high = float('inf')
        else:
            ref_high = self.ref_high

        return (ref_low, ref_high)

    def to_dict(self) -> Dict[str, Any]:
        """转为字典格式"""
        return {
            "name": self.name,
            "current_value": self.current_value,
            "unit": self.unit,
            "ref_low": self.ref_low,
            "ref_high": self.ref_high,
            "ref_unit": self.ref_unit,
            "is_unknown": self.is_unknown,
            "original_name": self.original_name,
            "value_range": self.get_value_range().value,
            "discrete_value": self.get_discrete_value(),
            "domain": self.get_domain_values(),
        }


@dataclass
class SurgeryContext:
    """
    手术上下文信息

    保存 CP-SAT 模型所需的手术相关信息

    Attributes:
        surgery_type: 手术类型（如 腹腔镜胆囊切除术）
        surgery_grade: 手术分级（I/II/III/IV）
        anesthesia_type: 麻醉方式（全身麻醉/椎管内麻醉/神经阻滞等）
        department: 科室
        urgency: 手术紧迫性（择期/限期/急诊）
        is_cardiac_surgery: 是否为心脏手术
        is_neuraxial_anesthesia: 是否为椎管内麻醉
    """
    surgery_type: str = ""
    surgery_grade: str = ""
    anesthesia_type: str = ""
    department: str = ""
    urgency: str = "择期"
    is_cardiac_surgery: bool = False
    is_neuraxial_anesthesia: bool = False

    # 椎管内麻醉相关关键词
    NEURAXIAL_KEYWORDS = ["椎管内", "硬膜外", "腰麻", "硬膜外麻醉", "蛛网膜下腔"]

    # 心脏手术相关关键词
    CARDIAC_KEYWORDS = ["心脏", "冠脉", "搭桥", "瓣膜", "心包", "体外循环"]

    def __post_init__(self):
        """自动检测手术特征"""
        self._detect_cardiac()
        self._detect_neuraxial()

    def _detect_cardiac(self) -> None:
        """检测是否为心脏手术"""
        search_text = f"{self.surgery_type} {self.department}".lower()
        self.is_cardiac_surgery = any(
            kw in search_text for kw in self.CARDIAC_KEYWORDS
        )

    def _detect_neuraxial(self) -> None:
        """检测是否为椎管内麻醉"""
        search_text = self.anesthesia_type.lower()
        self.is_neuraxial_anesthesia = any(
            kw in search_text for kw in self.NEURAXIAL_KEYWORDS
        )

    def is_surgery_grade(self, grade: str) -> bool:
        """
        检查是否为指定手术分级

        Args:
            grade: 手术分级（I/II/III/IV）

        Returns:
            是否匹配
        """
        if not self.surgery_grade:
            return False
        return self.surgery_grade.upper() == grade.upper()

    def is_emergency(self) -> bool:
        """是否为急诊手术"""
        return self.urgency in ["急诊", "限期"]

    def to_dict(self) -> Dict[str, Any]:
        """转为字典格式"""
        return {
            "surgery_type": self.surgery_type,
            "surgery_grade": self.surgery_grade,
            "anesthesia_type": self.anesthesia_type,
            "department": self.department,
            "urgency": self.urgency,
            "is_cardiac_surgery": self.is_cardiac_surgery,
            "is_neuraxial_anesthesia": self.is_neuraxial_anesthesia,
        }


class VariableSet:
    """
    CP-SAT 变量集合

    管理所有检验指标的 CP-SAT 变量，提供添加、查询和聚合操作

    Attributes:
        variables: 变量字典 {指标名: LabVariable}
    """

    def __init__(self):
        """初始化变量集合"""
        self.variables: Dict[str, LabVariable] = {}

    def add_variable(self, variable: LabVariable) -> None:
        """
        添加变量到集合

        Args:
            variable: LabVariable 实例
        """
        self.variables[variable.name] = variable

    def get_variable(self, name: str) -> Optional[LabVariable]:
        """
        根据名称获取变量

        Args:
            name: 指标名称

        Returns:
            LabVariable 实例，不存在则返回 None
        """
        return self.variables.get(name)

    def get_all_variables(self) -> List[LabVariable]:
        """
        获取所有变量列表

        Returns:
            LabVariable 列表
        """
        return list(self.variables.values())

    def get_unknown_variables(self) -> List[LabVariable]:
        """
        获取所有缺失值的变量（用于处理数据缺失情况）

        Returns:
          缺失值变量列表
        """
        return [v for v in self.variables.values() if v.is_unknown]

    def get_known_variables(self) -> List[LabVariable]:
        """
        获取所有有值的变量

        Returns:
            有值变量列表
        """
        return [v for v in self.variables.values() if not v.is_unknown]

    def has_variable(self, name: str) -> bool:
        """
        检查变量是否存在

        Args:
            name: 指标名称

        Returns:
            是否存在
        """
        return name in self.variables

    def get_variables_by_prefix(self, prefix: str) -> List[LabVariable]:
        """
        获取以指定前缀开头的所有变量

        Args:
            prefix: 名称前缀

        Returns:
            匹配的变量列表
        """
        return [v for v in self.variables.values() if v.name.startswith(prefix)]

    def get_critical_labs(self) -> List[str]:
        """
        获取所有关键检验指标名称列表

        Returns:
            关键指标名列表
        """
        return list(self.variables.keys())

    def to_dict(self) -> Dict[str, Any]:
        """转为字典格式"""
        return {
            "total_count": len(self.variables),
            "unknown_count": len(self.get_unknown_variables()),
            "known_count": len(self.get_known_variables()),
            "variables": {name: var.to_dict() for name, var in self.variables.items()},
        }

    def __len__(self) -> int:
        """获取变量总数"""
        return len(self.variables)

    def __contains__(self, name: str) -> bool:
        """检查变量是否存在"""
        return name in self.variables

    def __repr__(self) -> str:
        unknown = len(self.get_unknown_variables())
        return f"VariableSet(total={len(self.variables)}, unknown={unknown})"


def discretize_value(
    value: Optional[float],
    ref_low: Optional[float] = None,
    ref_high: Optional[float] = None,
    bounds: Optional[Dict[ValueRange, float]] = None,
) -> Tuple[int, ValueRange]:
    """
    将连续检验值离散化为 CP-SAT 域值

    这是一个独立的工具函数，用于将检验值映射到离散的 CP-SAT 域。

    Args:
        value: 检验值（None 表示缺失）
        ref_low: 参考范围下限
        ref_high: 参考范围上限
        bounds: 离散化边界配置（可选）

    Returns:
        (离散域值, ValueRange) 元组

    Example:
        >>> discretize_value(180, ref_low=120, ref_high=160)
        (1, ValueRange.HIGH)
        >>> discretize_value(140, ref_low=120, ref_high=160)
        (0, ValueRange.NORMAL)
        >>> discretize_value(None)
        (0, ValueRange.UNKNOWN)
    """
    if value is None:
        return (DOMAIN_VALUES[ValueRange.UNKNOWN], ValueRange.UNKNOWN)

    if bounds is None:
        bounds = DEFAULT_DISCRETE_BOUNDS

    # 创建临时 LabVariable 来计算区间
    temp_var = LabVariable(
        name="_temp",
        current_value=value,
        ref_low=ref_low,
        ref_high=ref_high,
        discretization_bounds=bounds,
    )

    return (temp_var.get_discrete_value(), temp_var.get_value_range())


def create_variable_from_lab_result(
    name: str,
    value: float,
    unit: str = "",
    ref_low: Optional[float] = None,
    ref_high: Optional[float] = None,
    original_name: Optional[str] = None,
) -> LabVariable:
    """
    从检验结果创建 CP-SAT 变量

    便捷构造函数，用于从原始检验数据创建 LabVariable

    Args:
        name: 指标标准名
        value: 检验值
        unit: 单位
        ref_low: 参考范围下限
        ref_high: 参考范围上限
        original_name: 原始字段名

    Returns:
        LabVariable 实例
    """
    return LabVariable(
        name=name,
        current_value=value,
        unit=unit,
        ref_low=ref_low,
        ref_high=ref_high,
        ref_unit=unit,
        original_name=original_name or name,
    )
