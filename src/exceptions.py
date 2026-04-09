"""
自定义异常类
"""


class PreopSafetyError(Exception):
    """术前安全检查的通用异常基类"""
    pass


class DataLoadError(PreopSafetyError):
    """数据加载异常（CSV/Excel/YAML 读取失败）"""

    def __init__(self, message: str, file_path: str = None, cause: Exception = None):
        self.file_path = file_path
        self.cause = cause
        detail = f"文件加载失败: {message}" if file_path else f"数据加载失败: {message}"
        super().__init__(detail)
        if cause:
            self.__cause__ = cause


class ConstraintParseError(PreopSafetyError):
    """约束规则解析异常（YAML 格式错误、规则语法错误）"""

    def __init__(self, message: str, rule_id: str = None, yaml_line: int = None):
        self.rule_id = rule_id
        self.yaml_line = yaml_line
        parts = ["约束规则解析失败"]
        if rule_id:
            parts.append(f"规则ID: {rule_id}")
        if yaml_line:
            parts.append(f"YAML行号: {yaml_line}")
        parts.append(message)
        super().__init__(" - ".join(parts))


class SolverError(PreopSafetyError):
    """CP-SAT 求解器异常（求解失败、超时、模型构建错误）"""

    def __init__(
        self,
        message: str,
        solver_status: str = None,
        solve_time_ms: int = None,
    ):
        self.solver_status = solver_status
        self.solve_time_ms = solve_time_ms
        parts = ["CP-SAT 求解失败"]
        if solver_status:
            parts.append(f"状态: {solver_status}")
        if solve_time_ms is not None:
            parts.append(f"耗时: {solve_time_ms}ms")
        parts.append(message)
        super().__init__(" - ".join(parts))


class FieldMappingError(PreopSafetyError):
    """字段映射异常（字段名不存在、类型错误）"""

    def __init__(self, message: str, field_name: str = None):
        self.field_name = field_name
        detail = f"字段映射错误: {message}"
        if field_name:
            detail += f" (字段: {field_name})"
        super().__init__(detail)


class ValidationError(PreopSafetyError):
    """数据验证异常（缺少必填字段、数据类型错误）"""

    def __init__(self, message: str, missing_fields: list = None):
        self.missing_fields = missing_fields or []
        detail = f"数据验证失败: {message}"
        if missing_fields:
            detail += f" 缺少字段: {', '.join(missing_fields)}"
        super().__init__(detail)
