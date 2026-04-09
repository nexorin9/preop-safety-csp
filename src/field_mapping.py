"""
字段映射模块：支持多种 HIS/LIS 数据格式的字段统一
"""

import csv
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple, Union

import pandas as pd

from src.exceptions import DataLoadError, FieldMappingError, ValidationError


# 标准化的检验指标注册表（别名 → 标准名）
STANDARD_LAB_NAMES = {
    # 血红蛋白/红细胞相关
    "Hb": "Hb",
    "血红蛋白": "Hb",
    "hemoglobin": "Hb",
    "HGB": "Hb",
    "hgb": "Hb",
    "Hct": "Hct",
    "红细胞压积": "Hct",
    "红细胞比容": "Hct",
    "hematocrit": "Hct",
    "HCT": "Hct",
    "PCV": "Hct",
    # 白细胞
    "WBC": "WBC",
    "白细胞": "WBC",
    "白细胞计数": "WBC",
    "leukocyte": "WBC",
    " leukocyte_count": "WBC",
    # 血小板
    "PLT": "PLT",
    "血小板": "PLT",
    "血小板计数": "PLT",
    "thrombocyte": "PLT",
    "PL": "PLT",
    # 凝血功能
    "PT": "PT",
    "凝血酶原时间": "PT",
    "prothrombin_time": "PT",
    "凝血酶原时间(PT)": "PT",
    "APTT": "APTT",
    "活化部分凝血活酶时间": "APTT",
    "aPTT": "APTT",
    "APTT(s)": "APTT",
    "FBG": "FBG",
    "纤维蛋白原": "FBG",
    "Fibrinogen": "FBG",
    "Fg": "FBG",
    # 肾功能
    "Cr": "Cr",
    "肌酐": "Cr",
    "creatinine": "Cr",
    "血肌酐": "Cr",
    "BUN": "BUN",
    "尿素氮": "BUN",
    "urea_nitrogen": "BUN",
    "血尿素氮": "BUN",
    # 血糖
    "GLU": "GLU",
    "血糖": "GLU",
    "glucose": "GLU",
    "GLU空腹": "GLU",
    "FPG": "GLU",
    "空腹血糖": "GLU",
    # 电解质
    "K": "K",
    "K+": "K",
    "血钾": "K",
    "钾": "K",
    "potassium": "K",
    "Na": "Na",
    "Na+": "Na",
    "血钠": "Na",
    "钠": "Na",
    "sodium": "Na",
    "Cl": "Cl",
    "Cl-": "Cl",
    "血氯": "Cl",
    "氯": "Cl",
    "chloride": "Cl",
    # 肝功能
    "Alb": "Alb",
    "白蛋白": "Alb",
    "albumin": "Alb",
    "ALB": "Alb",
    "ALT": "ALT",
    "谷丙转氨酶": "ALT",
    "丙氨酸氨基转移酶": "ALT",
    "alanine_aminotransferase": "ALT",
    "GPT": "ALT",
    "AST": "AST",
    "谷草转氨酶": "AST",
    "天门冬氨酸氨基转移酶": "AST",
    "aspartate_aminotransferase": "AST",
    "GOT": "AST",
    "TBiL": "TBiL",
    "总胆红素": "TBiL",
    "total_bilirubin": "TBiL",
    "TBIL": "TBiL",
    "T-BIL": "TBiL",
    # 心电图/胸片
    "心电图结论": "ECG_conclusion",
    "ECG": "ECG_conclusion",
    "ecg": "ECG_conclusion",
    "心电图": "ECG_conclusion",
    "ECG_conclusion": "ECG_conclusion",
    "胸片结论": "Chest_Xray_conclusion",
    "胸片": "Chest_Xray_conclusion",
    "Chest_Xray": "Chest_Xray_conclusion",
    "chest_xray": "Chest_Xray_conclusion",
    "胸部X线": "Chest_Xray_conclusion",
    "胸部平片": "Chest_Xray_conclusion",
    "CXR": "Chest_Xray_conclusion",
}

# 患者信息字段映射
PATIENT_FIELD_MAPPING = {
    "patient_id": ["patient_id", "患者ID", "住院号", "门诊号", "id", "ID"],
    "name": ["name", "姓名", "患者姓名", "patient_name"],
    "age": ["age", "年龄", "患者年龄"],
    "gender": ["gender", "性别", "患者性别"],
    "surgery_type": ["surgery_type", "手术类型", "拟施手术", "手术名称"],
    "anesthesia_type": ["anesthesia_type", "麻醉方式"],
    "department": ["department", "科室", "拟住院科室"],
    "surgery_urgency": ["surgery_urgency", "手术紧迫性", "urgency"],
    "ASA_class": ["ASA_class", "ASA分级", "ASA"],
    "surgery_duration": ["surgery_duration", "手术时长", "手术持续时间"],
}

# 参考范围（用于判断异常）
REFERENCE_RANGES = {
    "Hb": {"min": 11.0, "max": 17.0, "unit": "g/dL"},
    "Hct": {"min": 33.0, "max": 55.0, "unit": "%"},
    "WBC": {"min": 4.0, "max": 10.0, "unit": "×10⁹/L"},
    "PLT": {"min": 100.0, "max": 300.0, "unit": "×10⁹/L"},
    "PT": {"min": 11.0, "max": 15.0, "unit": "s"},
    "APTT": {"min": 25.0, "max": 45.0, "unit": "s"},
    "FBG": {"min": 2.0, "max": 4.0, "unit": "g/L"},
    "Cr": {"min": 44.0, "max": 133.0, "unit": "μmol/L"},
    "BUN": {"min": 2.6, "max": 7.5, "unit": "mmol/L"},
    "GLU": {"min": 3.9, "max": 6.1, "unit": "mmol/L"},
    "K": {"min": 3.5, "max": 5.3, "unit": "mmol/L"},
    "Na": {"min": 137.0, "max": 147.0, "unit": "mmol/L"},
    "Cl": {"min": 96.0, "max": 106.0, "unit": "mmol/L"},
    "Alb": {"min": 35.0, "max": 51.0, "unit": "g/L"},
    "ALT": {"min": 9.0, "max": 50.0, "unit": "U/L"},
    "AST": {"min": 15.0, "max": 40.0, "unit": "U/L"},
    "TBiL": {"min": 5.1, "max": 19.0, "unit": "μmol/L"},
}


class FieldMapper:
    """
    字段映射器：将各种 HIS/LIS 数据格式统一为标准格式

    支持从以下来源读取数据：
    - CSV 文件
    - Excel 文件
    - Python 字典

    所有字段名都会被规范化为标准名。
    """

    def __init__(self, custom_mappings: Optional[Dict[str, str]] = None):
        """
        初始化字段映射器

        Args:
            custom_mappings: 自定义字段映射表（追加到默认映射表）
        """
        # 合并默认映射和自定义映射
        self._lab_mapping = dict(STANDARD_LAB_NAMES)
        if custom_mappings:
            self._lab_mapping.update(custom_mappings)

        self._patient_mapping = dict(PATIENT_FIELD_MAPPING)
        self._loaded_data: Optional[Dict[str, Any]] = None
        self._unified_data: Optional[Dict[str, Any]] = None

    def load_from_dict(
        self, data: Dict[str, Any], is_patient: bool = True
    ) -> "FieldMapper":
        """
        从字典加载数据

        Args:
            data: 键值对数据
            is_patient: 是否为患者基本信息（True）还是检验结果（False）

        Returns:
            self（支持链式调用）
        """
        self._loaded_data = self._normalize_dict(data, is_patient)
        self._unified_data = None
        return self

    def load_from_csv(
        self,
        file_path: Union[str, Path],
        is_patient: bool = True,
        key_field: Optional[str] = None,
    ) -> "FieldMapper":
        """
        从 CSV 文件加载数据

        Args:
            file_path: CSV 文件路径
            is_patient: 是否为患者基本信息（True）还是检验结果（False）
            key_field: 用于识别记录的主键字段（如 patient_id）

        Returns:
            self（支持链式调用）

        Raises:
            DataLoadError: 文件读取失败时
        """
        try:
            path = Path(file_path)
            if not path.exists():
                raise DataLoadError(
                    f"文件不存在: {file_path}", file_path=str(path)
                )

            df = pd.read_csv(path)
            records = df.to_dict(orient="records")

            if is_patient:
                if len(records) > 0:
                    self._loaded_data = self._normalize_dict(
                        records[0], is_patient=True
                    )
                else:
                    self._loaded_data = {}
            else:
                # 检验结果可能有多个指标，转换为字典格式
                self._loaded_data = {}
                for record in records:
                    normalized = self._normalize_dict(record, is_patient=False)
                    self._loaded_data.update(normalized)

            self._unified_data = None
            return self

        except pd.errors.ParserError as e:
            raise DataLoadError(
                f"CSV 解析失败: {e}", file_path=str(file_path), cause=e
            )
        except Exception as e:
            raise DataLoadError(
                f"读取 CSV 文件失败: {e}",
                file_path=str(file_path),
                cause=e,
            )

    def load_from_excel(
        self,
        file_path: Union[str, Path],
        sheet_name: Union[str, int] = 0,
        is_patient: bool = True,
    ) -> "FieldMapper":
        """
        从 Excel 文件加载数据

        Args:
            file_path: Excel 文件路径
            sheet_name: 工作表名称或索引
            is_patient: 是否为患者基本信息（True）还是检验结果（False）

        Returns:
            self（支持链式调用）

        Raises:
            DataLoadError: 文件读取失败时
        """
        try:
            path = Path(file_path)
            if not path.exists():
                raise DataLoadError(
                    f"文件不存在: {file_path}", file_path=str(path)
                )

            df = pd.read_excel(path, sheet_name=sheet_name)
            records = df.to_dict(orient="records")

            if is_patient:
                if len(records) > 0:
                    self._loaded_data = self._normalize_dict(
                        records[0], is_patient=True
                    )
                else:
                    self._loaded_data = {}
            else:
                self._loaded_data = {}
                for record in records:
                    normalized = self._normalize_dict(record, is_patient=False)
                    self._loaded_data.update(normalized)

            self._unified_data = None
            return self

        except Exception as e:
            raise DataLoadError(
                f"读取 Excel 文件失败: {e}",
                file_path=str(file_path),
                cause=e,
            )

    def _normalize_dict(
        self, data: Dict[str, Any], is_patient: bool
    ) -> Dict[str, Any]:
        """
        规范化字典中的字段名

        Args:
            data: 原始字典
            is_patient: 是否为患者基本信息

        Returns:
            规范化后的字典
        """
        normalized = {}

        if is_patient:
            # 处理患者信息字段
            for standard_name, aliases in self._patient_mapping.items():
                for alias in aliases:
                    if alias in data:
                        normalized[standard_name] = data[alias]
                        break
        else:
            # 处理检验结果字段
            for raw_name, value in data.items():
                if pd.isna(value) or value is None:
                    continue

                # 查找标准名
                std_name = self._find_standard_name(str(raw_name))
                if std_name:
                    normalized[std_name] = self._parse_value(value, std_name)

        return normalized

    def _find_standard_name(self, raw_name: str) -> Optional[str]:
        """
        根据原始字段名查找标准名

        Args:
            raw_name: 原始字段名

        Returns:
            标准名，如果未找到则返回 None
        """
        # 精确匹配
        if raw_name in self._lab_mapping:
            return self._lab_mapping[raw_name]

        # 大小写不敏感匹配
        raw_lower = raw_name.lower().strip()
        for name, std_name in self._lab_mapping.items():
            if name.lower() == raw_lower:
                return std_name

        # 模糊匹配（双向包含检查，但避免短字段名误匹配）
        for name, std_name in self._lab_mapping.items():
            name_lower = name.lower()
            # 情况1：输入包含已知字段（如 "Hemoglobin" 包含 "Hb"）
            # 只在 key 长度 >= 3 时触发，且 key 不能是输入的超集
            if len(name) >= 3 and raw_lower in name_lower:
                return std_name
            # 情况2：已知字段包含于输入中（如 "Chest_Xray" 在 "Chest_Xray_conclusion" 中）
            # 只在 key 长度 >= 4 时触发，避免 "Cl" 匹配 "chest_xray" 等误匹配
            if len(name) >= 4 and name_lower in raw_lower:
                return std_name
                return std_name

        return None

    def _parse_value(self, value: Any, std_name: str) -> Tuple[Any, Optional[str]]:
        """
        解析检验值，处理单位转换等

        Args:
            value: 原始值
            std_name: 标准指标名

        Returns:
            (解析后的值, 单位) 元组
        """
        # 如果已经是数值类型，直接返回
        if isinstance(value, (int, float)):
            return float(value)

        # 尝试转换为数值
        try:
            # 去除常见非数值字符
            str_value = str(value).strip()
            # 去除单位（如 "g/dL" 中的 "g/dL"）
            for unit in ["g/dL", "g/L", "mg/dL", "mmol/L", "μmol/L", "U/L", "s"]:
                str_value = str_value.replace(unit, "")
            str_value = str_value.strip()

            if not str_value:
                return None

            return float(str_value)
        except (ValueError, TypeError):
            # 无法解析为数值，可能是文本结论（如心电图结论）
            return str(value)

    def validate_required_fields(
        self,
        required_fields: Optional[List[str]] = None,
        data: Optional[Dict[str, Any]] = None,
    ) -> Tuple[bool, List[str]]:
        """
        验证必填字段是否存在

        Args:
            required_fields: 必填字段列表（默认为 REQUIRED_LAB_FIELDS）
            data: 要验证的数据（默认为已加载的数据）

        Returns:
            (是否通过, 缺失字段列表) 元组
        """
        if data is None:
            data = self._loaded_data

        if data is None:
            return False, required_fields or []

        missing = []
        for field in (required_fields or []):
            if field not in data or data[field] is None:
                missing.append(field)

        return len(missing) == 0, missing

    def to_unified_schema(self) -> Dict[str, Any]:
        """
        将数据转换为统一格式输出

        Returns:
            统一格式的字典，包含：
            - patient_info: 患者基本信息
            - lab_results: 检验结果（标准化指标名 → 值）
            - abnormal_flags: 异常标志（标准化指标名 → 是否异常）
            - reference_ranges: 参考范围

        Raises:
            FieldMappingError: 未加载数据时
        """
        if self._loaded_data is None:
            raise FieldMappingError("未加载数据，请先调用 load_from_dict/csv/excel")

        # 构建统一格式
        unified = {
            "patient_info": {},
            "lab_results": {},
            "abnormal_flags": {},
            "reference_ranges": dict(REFERENCE_RANGES),
        }

        # 分离患者信息和检验结果
        patient_fields = list(PATIENT_FIELD_MAPPING.keys())
        for field, value in self._loaded_data.items():
            if field in patient_fields:
                unified["patient_info"][field] = value
            else:
                unified["lab_results"][field] = value
                # 判断是否异常
                if field in REFERENCE_RANGES:
                    try:
                        ref = REFERENCE_RANGES[field]
                        num_value = float(value)
                        is_abnormal = (
                            num_value < ref["min"] or num_value > ref["max"]
                        )
                        unified["abnormal_flags"][field] = is_abnormal
                    except (ValueError, TypeError):
                        # 非数值型（如心电图结论），不标记异常
                        unified["abnormal_flags"][field] = False
                else:
                    unified["abnormal_flags"][field] = False

        self._unified_data = unified
        return unified

    def get_field_aliases(self, standard_name: str) -> List[str]:
        """
        获取某标准字段名的所有已知别名

        Args:
            standard_name: 标准字段名

        Returns:
            别名列表
        """
        aliases = []
        for alias, std in self._lab_mapping.items():
            if std == standard_name:
                aliases.append(alias)
        return aliases

    def get_unified_data(self) -> Optional[Dict[str, Any]]:
        """
        获取已转换的统一格式数据

        Returns:
            统一格式数据，如果尚未转换则返回 None
        """
        if self._unified_data is None and self._loaded_data is not None:
            self.to_unified_schema()
        return self._unified_data

    def get_lab_result(self, standard_name: str) -> Optional[Any]:
        """
        获取某检验指标的值

        Args:
            standard_name: 标准指标名

        Returns:
            指标值，如果不存在则返回 None
        """
        if self._unified_data is None:
            self.to_unified_schema()

        if self._unified_data:
            return self._unified_data["lab_results"].get(standard_name)
        return None

    def add_custom_mapping(self, alias: str, standard_name: str) -> "FieldMapper":
        """
        添加自定义字段映射

        Args:
            alias: 别名字段名
            standard_name: 标准字段名

        Returns:
            self（支持链式调用）
        """
        self._lab_mapping[alias] = standard_name
        return self


def load_field_mappings_from_csv(
    csv_path: Union[str, Path],
) -> Dict[str, str]:
    """
    从 CSV 文件加载额外的字段映射

    CSV 格式：alias,standard_name

    Args:
        csv_path: CSV 文件路径

    Returns:
        映射字典

    Raises:
        DataLoadError: 文件读取失败时
    """
    try:
        path = Path(csv_path)
        mappings = {}

        with open(path, "r", encoding="utf-8") as f:
            reader = csv.reader(f)
            next(reader, None)  # 跳过表头
            for row in reader:
                if len(row) >= 2:
                    mappings[row[0].strip()] = row[1].strip()

        return mappings

    except Exception as e:
        raise DataLoadError(
            f"读取字段映射 CSV 失败: {e}",
            file_path=str(csv_path),
            cause=e,
        )