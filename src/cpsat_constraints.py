"""
术前安全约束求解预警系统 - CP-SAT 约束条件构建模块
将禁忌规则转换为 OR-Tools CP-SAT 约束条件
"""

from dataclasses import dataclass, field
from typing import Optional, Dict, List, Any, Tuple
from ortools.sat.python import cp_model

from src.knowledge_base import ContraindicationRule, Condition
from src.cpsat_variables import LabVariable, VariableSet, SurgeryContext, ValueRange, DOMAIN_VALUES


# 严重程度权重映射
SEVERITY_WEIGHTS = {
    "critical": 3,
    "warning": 1,
}


@dataclass
class EncodedConstraint:
    """
    编码后的单个约束

    Attributes:
        constraint: OR-Tools CP-SAT 约束对象
        rule_id: 对应的规则ID
        severity: 严重程度
        weight: 权重
        description: 约束描述
    """
    constraint: Any  # cp_model.BoolVar or cp_model.IntVar
    rule_id: str
    severity: str
    weight: int
    description: str


@dataclass
class ConstraintResult:
    """
    约束构建结果

    Attributes:
        constraints: 编码后的约束列表
        violations: 违反的规则列表
        total_weight: 总权重
    """
    constraints: List[EncodedConstraint] = field(default_factory=list)
    violations: List[str] = field(default_factory=list)  # rule_ids
    total_weight: int = 0


class ConstraintBuilder:
    """
    约束条件构建器

    遍历禁忌规则，将其转换为 CP-SAT 约束条件
    """

    def __init__(self, variable_set: VariableSet, surgery_context: SurgeryContext):
        """
        初始化约束构建器

        Args:
            variable_set: CP-SAT 变量集合
            surgery_context: 手术上下文
        """
        self.variable_set = variable_set
        self.surgery_context = surgery_context
        self._model: Optional[cp_model.CpModel] = None

    def set_model(self, model: cp_model.CpModel) -> None:
        """设置 CP-SAT 模型"""
        self._model = model

    def severity_to_weight(self, severity: str) -> int:
        """
        将严重程度转换为权重

        Args:
            severity: 严重程度（critical/warning）

        Returns:
            权重值（critical=3, warning=1）
        """
        return SEVERITY_WEIGHTS.get(severity, 1)

    def encode_lab_condition(
        self,
        condition: Condition,
        model: cp_model.CpModel,
    ) -> Tuple[Any, bool]:
        """
        将检验指标 lab 类型条件转换为 CP-SAT 表达式

        Args:
            condition: 条件对象（type=lab）
            model: CP-SAT 模型

        Returns:
            (CP-SAT 表达式, 是否满足条件)
        """
        field_name = condition.field_name
        operator = condition.operator
        threshold = condition.value

        variable = self.variable_set.get_variable(field_name)

        # 如果变量不存在（数据缺失），无法评估
        if variable is None or variable.is_unknown:
            return (None, False)

        current_value = variable.current_value

        # 创建 CP-SAT 整数变量表示该检验指标的域值
        var_expr = model.new_int_var(
            -2, 2, f"lab_{field_name}"
        )

        # 根据操作符判断条件是否满足
        # 对于禁忌规则：satisfied = 当前值触发了禁忌条件
        satisfied = self._check_lab_satisfied(
            current_value, operator, threshold
        )

        # 构建 CP-SAT 布尔变量约束
        # violated_var = 是否违反该条件
        violated_var = model.new_bool_var(f"violated_{field_name}")

        # 告知求解器：如果域变量不是"未知"，则 violated_var 的值
        # Using AddHint to guide the solver - when it explores this variable assignment,
        # it will prioritize the hint values
        if operator == "lt":
            model.AddHint(violated_var, int(current_value < threshold))
        elif operator == "gt":
            model.AddHint(violated_var, int(current_value > threshold))
        elif operator == "le":
            model.AddHint(violated_var, int(current_value <= threshold))
        elif operator == "ge":
            model.AddHint(violated_var, int(current_value >= threshold))
        elif operator == "eq":
            model.AddHint(violated_var, int(abs(current_value - threshold) < 1e-9))

        return (violated_var, satisfied)

    def _check_lab_satisfied(
        self, current_value: Any, operator: str, threshold: Any
    ) -> bool:
        """检查 lab 条件是否满足（当前值触发了禁忌）"""
        # Handle string equality comparison (e.g., surgery_urgency == "限期")
        if isinstance(threshold, str):
            current_str = str(current_value) if current_value is not None else ""
            if operator == "eq":
                return current_str == threshold
            elif operator == "ne":
                return current_str != threshold
            return False

        # Numeric comparison
        if operator == "lt":
            return current_value < threshold
        elif operator == "gt":
            return current_value > threshold
        elif operator == "le":
            return current_value <= threshold
        elif operator == "ge":
            return current_value >= threshold
        elif operator == "eq":
            return abs(current_value - threshold) < 1e-9
        return False

    def encode_text_condition(
        self,
        condition: Condition,
        model: cp_model.CpModel,
    ) -> Tuple[Any, bool]:
        """
        将文本条件转换为 CP-SAT 表达式

        用于 ECG 结论、胸片结论等文本字段的 contains/not_contains 检查

        Args:
            condition: 条件对象（type=text）
            model: CP-SAT 模型

        Returns:
            (CP-SAT 表达式, 是否满足条件)
        """
        field_name = condition.field_name
        operator = condition.operator
        target_text = str(condition.value)

        variable = self.variable_set.get_variable(field_name)

        if variable is None or variable.is_unknown:
            return (None, False)

        current_text = str(variable.current_value) if variable.current_value else ""

        # 创建布尔变量表示该禁忌条件是否被触发
        violated_var = model.new_bool_var(f"violated_text_{field_name}")

        if operator == "contains":
            satisfied = target_text in current_text
            model.AddHint(violated_var, int(satisfied))
        elif operator == "not_contains":
            satisfied = target_text not in current_text
            model.AddHint(violated_var, int(satisfied))
        else:
            return (None, False)

        return (violated_var, satisfied)

    def encode_composite(
        self,
        condition: Condition,
        model: cp_model.CpModel,
    ) -> Tuple[Any, bool]:
        """
        将复合条件（AND/OR）转换为 CP-SAT 表达式

        Args:
            condition: 复合条件对象（type=composite）
            model: CP-SAT 模型

        Returns:
            (CP-SAT 表达式, 是否满足条件)
        """
        logic = condition.logic.upper()
        nested = condition.conditions

        if not nested:
            return (None, False)

        child_vars = []
        child_satisfied = []
        can_evaluate = True

        for nested_cond in nested:
            if nested_cond.type == "composite":
                expr, sat = self.encode_composite(nested_cond, model)
            elif nested_cond.type == "text":
                expr, sat = self.encode_text_condition(nested_cond, model)
            else:
                expr, sat = self.encode_lab_condition(nested_cond, model)

            if expr is None:
                can_evaluate = False
            else:
                child_vars.append(expr)
                child_satisfied.append(sat)

        if not can_evaluate or not child_vars:
            return (None, False)

        if logic == "AND":
            all_sat = all(child_satisfied)
            # 复合 AND 的违反变量
            and_var = model.new_bool_var(f"composite_and_{id(condition)}")
            model.AddHint(and_var, int(all_sat))
            return (and_var, all_sat)
        else:  # OR
            any_sat = any(child_satisfied)
            or_var = model.new_bool_var(f"composite_or_{id(condition)}")
            model.AddHint(or_var, int(any_sat))
            return (or_var, any_sat)

    def encode_condition(
        self,
        condition: Condition,
        model: cp_model.CpModel,
    ) -> Tuple[Any, bool]:
        """
        将单个条件转换为 CP-SAT 表达式（公共入口）

        Args:
            condition: 条件对象
            model: CP-SAT 模型

        Returns:
            (CP-SAT 表达式, 是否满足条件)
        """
        if condition.type == "composite":
            return self.encode_composite(condition, model)
        if condition.type == "text":
            return self.encode_text_condition(condition, model)
        return self.encode_lab_condition(condition, model)

    def build_constraints(
        self,
        rules: List[ContraindicationRule],
        model: cp_model.CpModel,
    ) -> ConstraintResult:
        """
        将禁忌规则列表转换为 CP-SAT 约束

        Args:
            rules: 禁忌规则列表
            model: CP-SAT 模型

        Returns:
            ConstraintResult：包含约束列表、违反规则ID列表、总权重
        """
        result = ConstraintResult()
        self._model = model

        for rule in rules:
            try:
                encoded = self._build_rule_constraints(rule, model)
                if encoded is not None:
                    result.constraints.append(encoded)

                    # 评估该规则是否被违反
                    if self._is_rule_violated(rule):
                        result.violations.append(rule.id)
                        result.total_weight += encoded.weight
            except Exception:
                continue

        return result

    def _build_rule_constraints(
        self,
        rule: ContraindicationRule,
        model: cp_model.CpModel,
    ) -> Optional[EncodedConstraint]:
        """
        将单个规则转换为 CP-SAT 约束

        Args:
            rule: 禁忌规则
            model: CP-SAT 模型

        Returns:
            EncodedConstraint 或 None
        """
        if not rule.conditions:
            return None

        # 为该规则创建一个目标函数项（惩罚项）
        severity = rule.severity
        weight = self.severity_to_weight(severity)
        rule_var = model.new_int_var(0, weight, f"rule_penalty_{rule.id}")

        # 评估所有条件是否都满足（禁忌条件触发）
        all_satisfied = self._are_all_conditions_satisfied(rule.conditions)

        if all_satisfied:
            # 所有条件都满足 = 禁忌条件被触发 = 规则违反
            model.add(rule_var == weight)
        else:
            # 有条件不满足 = 禁忌条件未触发 = 规则未违反
            model.add(rule_var == 0)

        # 创建伪约束（始终满足），用于携带规则元数据
        true_var = model.new_bool_var(f"rule_{rule.id}")
        model.add(true_var == True)

        return EncodedConstraint(
            constraint=true_var,
            rule_id=rule.id,
            severity=severity,
            weight=weight,
            description=rule.description,
        )

    def _is_rule_violated(self, rule: ContraindicationRule) -> bool:
        """
        检查规则是否被违反

        Args:
            rule: 禁忌规则

        Returns:
            是否违反（禁忌条件被触发 = True）
        """
        return self._are_all_conditions_satisfied(rule.conditions)

    def _are_all_conditions_satisfied(self, conditions: List[Condition]) -> bool:
        """
        检查所有条件是否都满足

        Args:
            conditions: 条件列表

        Returns:
            是否全部满足
        """
        for cond in conditions:
            if not self._evaluate_condition(cond):
                return False
        return True

    def _evaluate_condition(self, condition: Condition) -> bool:
        """
        评估条件是否满足（基于当前值）

        Args:
            condition: 条件对象

        Returns:
            是否满足（禁忌条件被触发 = True）
        """
        if condition.type == "composite":
            return self._evaluate_composite(condition)
        if condition.type == "text":
            return self._evaluate_text_condition(condition)
        return self._evaluate_lab_condition(condition)

    def _get_context_value(self, field_name: str) -> Any:
        """
        从手术上下文获取字段值

        Args:
            field_name: 字段名

        Returns:
            字段值，如果字段不在上下文中则返回 None
        """
        context_field_map = {
            "surgery_urgency": self.surgery_context.urgency,
            "surgery_type": self.surgery_context.surgery_type,
            "surgery_grade": self.surgery_context.surgery_grade,
            "anesthesia_type": self.surgery_context.anesthesia_type,
            "department": self.surgery_context.department,
            "ASA_class": getattr(self.surgery_context, 'asa_class', None),
            "surgery_duration": getattr(self.surgery_context, 'surgery_duration', None),
        }
        return context_field_map.get(field_name)

    def _evaluate_lab_condition(self, condition: Condition) -> bool:
        """评估检验指标条件是否满足"""
        field_name = condition.field_name
        operator = condition.operator
        threshold = condition.value

        variable = self.variable_set.get_variable(field_name)

        # 优先从 variable_set 获取值（lab results）
        if variable is not None and not variable.is_unknown:
            current_value = variable.current_value
        else:
            # 回退到手术上下文（patient fields like surgery_urgency）
            context_value = self._get_context_value(field_name)
            if context_value is None:
                return False
            current_value = context_value

        # Handle string equality comparison (e.g., surgery_urgency == "限期")
        if isinstance(threshold, str):
            current_str = str(current_value) if current_value is not None else ""
            if operator == "eq":
                return current_str == threshold
            elif operator == "ne":
                return current_str != threshold
            # Other string operators not supported for lab conditions
            return False

        # Numeric comparison
        if operator == "lt":
            return current_value < threshold
        elif operator == "gt":
            return current_value > threshold
        elif operator == "le":
            return current_value <= threshold
        elif operator == "ge":
            return current_value >= threshold
        elif operator == "eq":
            return abs(current_value - threshold) < 1e-9
        return False

    def _evaluate_text_condition(self, condition: Condition) -> bool:
        """评估文本条件是否满足"""
        field_name = condition.field_name
        operator = condition.operator
        target_text = str(condition.value)

        variable = self.variable_set.get_variable(field_name)

        if variable is None or variable.is_unknown:
            return False

        current_text = str(variable.current_value) if variable.current_value else ""

        if operator == "contains":
            return target_text in current_text
        elif operator == "not_contains":
            return target_text not in current_text
        return False

    def _evaluate_composite(self, condition: Condition) -> bool:
        """评估复合条件是否满足"""
        logic = condition.logic.upper()
        nested = condition.conditions

        if not nested:
            return True

        results = [self._evaluate_condition(c) for c in nested]

        if logic == "AND":
            return all(results)
        return any(results)
