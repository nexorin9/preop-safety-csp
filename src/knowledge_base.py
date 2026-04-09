"""
术前安全约束求解预警系统 - 禁忌知识库
负责加载和管理手术禁忌规则 YAML 文件
"""

import yaml
from dataclasses import dataclass, field as dc_field
from typing import Optional, Dict, List, Any, Callable
from pathlib import Path

from src.exceptions import DataLoadError, ConstraintParseError


@dataclass
class Condition:
    """
    单个条件数据类

    Attributes:
        type: 条件类型（lab/text/composite）
        field_name: 检验指标名
        operator: 比较运算符（lt/gt/le/ge/eq/contains/not_contains）
        value: 阈值
        unit: 单位（可选）
        severity: 该条件的严重程度
        logic: 逻辑运算符（AND/OR），仅用于 composite 类型
        conditions: 嵌套条件列表，仅用于 composite 类型
    """
    type: str
    field_name: str = ""
    operator: str = ""
    value: Any = None
    unit: str = ""
    severity: str = "warning"
    logic: str = "AND"
    conditions: list = dc_field(default_factory=list)

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'Condition':
        """从字典创建 Condition 对象"""
        if data.get("type") == "composite":
            nested_conditions = [
                cls.from_dict(c) for c in data.get("conditions", [])
            ]
            return cls(
                type="composite",
                logic=data.get("logic", "AND"),
                conditions=nested_conditions,
                severity=data.get("severity", "warning"),
            )
        return cls(
            type=data.get("type", "lab"),
            field_name=data.get("field", ""),
            operator=data.get("operator", ""),
            value=data.get("value"),
            unit=data.get("unit", ""),
            severity=data.get("severity", "warning"),
        )

    def to_dict(self) -> Dict[str, Any]:
        """转为字典格式"""
        if self.type == "composite":
            return {
                "type": "composite",
                "logic": self.logic,
                "conditions": [c.to_dict() for c in self.conditions],
                "severity": self.severity,
            }
        return {
            "type": self.type,
            "field": self.field_name,
            "operator": self.operator,
            "value": self.value,
            "unit": self.unit,
            "severity": self.severity,
        }


@dataclass
class ContraindicationRule:
    """
    禁忌规则数据类

    Attributes:
        id: 规则唯一标识符
        name: 规则名称
        description: 规则描述
        category: 规则类别
        applicable_surgery_types: 适用手术类型列表（空=全部适用）
        severity: 严重程度（critical/warning）
        urgency: 适用紧迫性（择期/限期/急诊/all）
        conditions: 触发条件列表
        suggested_action: 建议措施
        references: 参考依据
        tags: 标签列表
    """
    id: str
    name: str
    description: str
    category: str
    applicable_surgery_types: list = dc_field(default_factory=list)
    severity: str = "warning"
    urgency: list = dc_field(default_factory=lambda: ["all"])
    conditions: list = dc_field(default_factory=list)
    suggested_action: str = ""
    references: str = ""
    tags: list = dc_field(default_factory=list)

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'ContraindicationRule':
        """从字典创建 ContraindicationRule 对象"""
        conditions = [
            Condition.from_dict(c) for c in data.get("conditions", [])
        ]
        return cls(
            id=data.get("id", ""),
            name=data.get("name", ""),
            description=data.get("description", ""),
            category=data.get("category", "general"),
            applicable_surgery_types=data.get("applicable_surgery_types", []),
            severity=data.get("severity", "warning"),
            urgency=data.get("urgency", ["all"]),
            conditions=conditions,
            suggested_action=data.get("suggested_action", ""),
            references=data.get("references", ""),
            tags=data.get("tags", []),
        )

    def to_dict(self) -> Dict[str, Any]:
        """转为字典格式"""
        return {
            "id": self.id,
            "name": self.name,
            "description": self.description,
            "category": self.category,
            "applicable_surgery_types": self.applicable_surgery_types,
            "severity": self.severity,
            "urgency": self.urgency,
            "conditions": [c.to_dict() for c in self.conditions],
            "suggested_action": self.suggested_action,
            "references": self.references,
            "tags": self.tags,
        }

    def is_applicable_to_surgery(self, surgery_type: str, urgency: str = "择期") -> bool:
        """
        检查规则是否适用于给定手术类型和紧迫性

        Args:
            surgery_type: 手术类型
            urgency: 手术紧迫性（择期/限期/急诊）

        Returns:
            是否适用
        """
        # 检查紧迫性
        if "all" not in self.urgency and urgency not in self.urgency:
            return False

        # 空列表表示适用于所有手术类型
        if not self.applicable_surgery_types:
            return True

        # 检查手术类型是否匹配
        return surgery_type in self.applicable_surgery_types


class KnowledgeBase:
    """
    禁忌知识库类

    负责加载、查询和管理手术禁忌规则
    """

    def __init__(self, yaml_path: Optional[str] = None):
        """
        初始化知识库

        Args:
            yaml_path: YAML 文件路径（可选）
        """
        self._yaml_path: Optional[str] = yaml_path
        self._rules: Dict[str, ContraindicationRule] = {}
        self._rules_by_category: Dict[str, List[ContraindicationRule]] = {}
        self._version: str = ""
        self._last_updated: str = ""
        self._loaded: bool = False

        if yaml_path:
            self.load(yaml_path)

    def load(self, yaml_path: str) -> None:
        """
        加载 YAML 文件

        Args:
            yaml_path: YAML 文件路径

        Raises:
            DataLoadError: 文件加载失败
            ConstraintParseError: YAML 格式错误
        """
        try:
            path = Path(yaml_path)
            if not path.exists():
                raise DataLoadError(f"文件不存在: {yaml_path}", file_path=yaml_path)

            with open(path, "r", encoding="utf-8") as f:
                data = yaml.safe_load(f)

            if not data:
                raise ConstraintParseError("YAML 文件为空", yaml_line=0)

            # 解析版本信息
            self._version = data.get("version", "1.0")
            self._last_updated = data.get("last_updated", "")

            # 解析禁忌规则
            contraindications = data.get("contraindications", [])
            if not isinstance(contraindications, list):
                raise ConstraintParseError(
                    "contraindications 应为列表", yaml_line=0
                )

            self._rules.clear()
            self._rules_by_category.clear()

            for idx, rule_data in enumerate(contraindications):
                try:
                    rule = ContraindicationRule.from_dict(rule_data)
                    if not rule.id:
                        raise ConstraintParseError(
                            f"规则缺少 id 字段", yaml_line=idx + 1
                        )
                    self._rules[rule.id] = rule

                    # 按类别分组
                    category = rule.category
                    if category not in self._rules_by_category:
                        self._rules_by_category[category] = []
                    self._rules_by_category[category].append(rule)

                except Exception as e:
                    if isinstance(e, ConstraintParseError):
                        raise
                    raise ConstraintParseError(
                        f"规则解析失败: {str(e)}",
                        rule_id=rule_data.get("id", "unknown"),
                        yaml_line=idx + 1,
                    )

            self._yaml_path = yaml_path
            self._loaded = True

        except DataLoadError:
            raise
        except ConstraintParseError:
            raise
        except yaml.YAMLError as e:
            raise ConstraintParseError(f"YAML 语法错误: {str(e)}", yaml_line=0)
        except Exception as e:
            raise DataLoadError(f"加载失败: {str(e)}", file_path=yaml_path, cause=e)

    def reload(self) -> None:
        """
        热重载：重新加载 YAML 文件

        Raises:
            DataLoadError: 文件不存在或加载失败
        """
        if not self._yaml_path:
            raise DataLoadError("未设置 YAML 文件路径，无法重载")
        self.load(self._yaml_path)

    def get_rule_by_id(self, rule_id: str) -> Optional[ContraindicationRule]:
        """
        根据 ID 获取规则

        Args:
            rule_id: 规则ID

        Returns:
            规则对象，不存在则返回 None
        """
        return self._rules.get(rule_id)

    def get_applicable_rules(
        self,
        surgery_type: str,
        urgency: str = "择期",
        category: Optional[str] = None,
    ) -> List[ContraindicationRule]:
        """
        获取适用于给定手术的规则列表

        Args:
            surgery_type: 手术类型
            urgency: 手术紧迫性（择期/限期/急诊）
            category: 可选，按类别过滤

        Returns:
            适用的规则列表
        """
        applicable = []

        rules_to_check = (
            self._rules_by_category.get(category, [])
            if category
            else list(self._rules.values())
        )

        for rule in rules_to_check:
            if rule.is_applicable_to_surgery(surgery_type, urgency):
                applicable.append(rule)

        return applicable

    def get_all_rules(self) -> List[ContraindicationRule]:
        """
        获取所有规则

        Returns:
            所有规则列表
        """
        return list(self._rules.values())

    def get_categories(self) -> List[str]:
        """
        获取所有规则类别

        Returns:
            类别列表
        """
        return list(self._rules_by_category.keys())

    def get_rules_by_category(self, category: str) -> List[ContraindicationRule]:
        """
        获取指定类别的所有规则

        Args:
            category: 规则类别

        Returns:
            该类别的所有规则列表
        """
        return self._rules_by_category.get(category, [])

    def search_by_tag(self, tag: str) -> List[ContraindicationRule]:
        """
        根据标签搜索规则

        Args:
            tag: 标签名

        Returns:
            匹配的规则列表
        """
        return [rule for rule in self._rules.values() if tag in rule.tags]

    def search_by_keyword(self, keyword: str) -> List[ContraindicationRule]:
        """
        根据关键词搜索规则（搜索名称和描述）

        Args:
            keyword: 关键词

        Returns:
            匹配的规则列表
        """
        keyword_lower = keyword.lower()
        return [
            rule
            for rule in self._rules.values()
            if keyword_lower in rule.name.lower()
            or keyword_lower in rule.description.lower()
        ]

    @property
    def version(self) -> str:
        """获取知识库版本"""
        return self._version

    @property
    def last_updated(self) -> str:
        """获取最后更新时间"""
        return self._last_updated

    @property
    def rule_count(self) -> int:
        """获取规则总数"""
        return len(self._rules)

    @property
    def is_loaded(self) -> bool:
        """检查是否已加载"""
        return self._loaded

    def __len__(self) -> int:
        """获取规则总数"""
        return len(self._rules)

    def __contains__(self, rule_id: str) -> bool:
        """检查规则是否存在"""
        return rule_id in self._rules

    def __repr__(self) -> str:
        return (
            f"KnowledgeBase(rules={len(self._rules)}, "
            f"version={self._version}, loaded={self._loaded})"
        )