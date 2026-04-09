"""
字段映射模块单元测试
测试 FieldMapper 类的功能
"""

import csv
import sys
from pathlib import Path
from io import StringIO

import pytest

# 添加 src 目录到路径
sys.path.insert(0, str(Path(__file__).parent.parent))

from src.field_mapping import (
    FieldMapper,
    load_field_mappings_from_csv,
    STANDARD_LAB_NAMES,
    PATIENT_FIELD_MAPPING,
    REFERENCE_RANGES,
)
from src.exceptions import DataLoadError, FieldMappingError


class TestFieldMapperInit:
    """测试 FieldMapper 初始化"""

    def test_default_initialization(self):
        """测试默认初始化"""
        mapper = FieldMapper()
        assert mapper._lab_mapping is not None
        assert len(mapper._lab_mapping) > 0
        assert mapper._loaded_data is None
        assert mapper._unified_data is None

    def test_custom_mappings(self):
        """测试自定义映射"""
        custom = {"自定义字段": "CUSTOM", "my_custom": "CUSTOM"}
        mapper = FieldMapper(custom_mappings=custom)
        assert "自定义字段" in mapper._lab_mapping
        assert mapper._lab_mapping["自定义字段"] == "CUSTOM"
        assert "my_custom" in mapper._lab_mapping

    def test_custom_mappings_append(self):
        """测试自定义映射追加到默认映射"""
        custom = {"新字段": "NEW"}
        mapper = FieldMapper(custom_mappings=custom)
        # 默认映射仍然存在
        assert "Hb" in mapper._lab_mapping
        assert "血红蛋白" in mapper._lab_mapping
        # 自定义映射已添加
        assert mapper._lab_mapping["新字段"] == "NEW"


class TestLoadFromDict:
    """测试从字典加载数据"""

    def setup_method(self):
        """每个测试方法前设置映射器"""
        self.mapper = FieldMapper()

    def test_load_patient_data(self):
        """测试加载患者数据"""
        data = {
            "patient_id": "P001",
            "name": "张三",
            "gender": "男",
            "age": 65,
            "surgery_type": "心脏手术",
        }
        self.mapper.load_from_dict(data, is_patient=True)
        assert self.mapper._loaded_data is not None
        assert self.mapper._loaded_data["patient_id"] == "P001"
        assert self.mapper._loaded_data["name"] == "张三"

    def test_load_patient_data_with_aliases(self):
        """测试使用别名加载患者数据"""
        data = {
            "患者ID": "P002",
            "姓名": "李四",
            "性别": "女",
            "年龄": 50,
        }
        self.mapper.load_from_dict(data, is_patient=True)
        assert self.mapper._loaded_data["patient_id"] == "P002"
        assert self.mapper._loaded_data["name"] == "李四"
        assert self.mapper._loaded_data["gender"] == "女"

    def test_load_lab_results(self):
        """测试加载检验结果"""
        data = {
            "Hb": 14.5,
            "WBC": 6.8,
            "PLT": 220,
            "PT": 11.5,
        }
        self.mapper.load_from_dict(data, is_patient=False)
        assert self.mapper._loaded_data["Hb"] == 14.5
        assert self.mapper._loaded_data["WBC"] == 6.8
        assert self.mapper._loaded_data["PLT"] == 220

    def test_load_lab_results_with_chinese_names(self):
        """测试使用中文名加载检验结果"""
        data = {
            "血红蛋白": 13.5,
            "白细胞": 7.2,
            "血小板": 180,
        }
        self.mapper.load_from_dict(data, is_patient=False)
        assert self.mapper._loaded_data["Hb"] == 13.5
        assert self.mapper._loaded_data["WBC"] == 7.2
        assert self.mapper._loaded_data["PLT"] == 180

    def test_load_lab_results_with_english_names(self):
        """测试使用英文名加载检验结果"""
        data = {
            "hemoglobin": 12.0,
            "leukocyte": 8.5,
            "thrombocyte": 200,
        }
        self.mapper.load_from_dict(data, is_patient=False)
        assert self.mapper._loaded_data["Hb"] == 12.0
        assert self.mapper._loaded_data["WBC"] == 8.5
        assert self.mapper._loaded_data["PLT"] == 200

    def test_load_ignores_null_values(self):
        """测试忽略空值"""
        data = {
            "Hb": 14.0,
            "WBC": None,
            # Note: empty string "" is not treated as null by pd.isna()
            # so it would be parsed and potentially set to None
        }
        self.mapper.load_from_dict(data, is_patient=False)
        assert "Hb" in self.mapper._loaded_data
        assert "WBC" not in self.mapper._loaded_data

    def test_chainable(self):
        """测试链式调用"""
        mapper = FieldMapper().load_from_dict({"Hb": 14.0}, is_patient=False)
        assert isinstance(mapper, FieldMapper)


class TestLoadFromCSV:
    """测试从 CSV 文件加载数据"""

    def setup_method(self):
        """每个测试方法前设置映射器"""
        self.mapper = FieldMapper()

    def test_load_patient_csv(self, tmp_path):
        """测试加载患者 CSV"""
        csv_file = tmp_path / "patient.csv"
        csv_file.write_text(
            "patient_id,name,gender,age,surgery_type\nP001,张三,男,65,心脏手术",
            encoding="utf-8",
        )
        self.mapper.load_from_csv(csv_file, is_patient=True)
        assert self.mapper._loaded_data["patient_id"] == "P001"
        assert self.mapper._loaded_data["name"] == "张三"

    def test_load_lab_csv(self, tmp_path):
        """测试加载检验结果 CSV"""
        csv_file = tmp_path / "labs.csv"
        csv_file.write_text(
            "Hb,WBC,PLT\n14.5,6.8,220", encoding="utf-8"
        )
        self.mapper.load_from_csv(csv_file, is_patient=False)
        assert self.mapper._loaded_data["Hb"] == 14.5
        assert self.mapper._loaded_data["WBC"] == 6.8
        assert self.mapper._loaded_data["PLT"] == 220

    def test_load_csv_file_not_exists(self):
        """测试加载不存在的 CSV 文件"""
        with pytest.raises(DataLoadError):
            self.mapper.load_from_csv("/nonexistent/path/file.csv")

    def test_load_csv_with_aliases(self, tmp_path):
        """测试加载 CSV 时使用别名映射"""
        csv_file = tmp_path / "alias.csv"
        csv_file.write_text(
            "血红蛋白,白细胞,血小板\n13.0,7.0,190", encoding="utf-8"
        )
        self.mapper.load_from_csv(csv_file, is_patient=False)
        assert self.mapper._loaded_data["Hb"] == 13.0
        assert self.mapper._loaded_data["WBC"] == 7.0
        assert self.mapper._loaded_data["PLT"] == 190

    def test_load_csv_multiple_rows(self, tmp_path):
        """测试加载多行 CSV（取第一行）"""
        csv_file = tmp_path / "multi.csv"
        csv_file.write_text(
            "patient_id,Hb\nP001,14.0\nP002,12.0", encoding="utf-8"
        )
        self.mapper.load_from_csv(csv_file, is_patient=True)
        # 应该只加载第一行
        assert self.mapper._loaded_data["patient_id"] == "P001"


class TestLoadFromExcel:
    """测试从 Excel 文件加载数据"""

    def setup_method(self):
        """每个测试方法前设置映射器"""
        self.mapper = FieldMapper()

    def test_load_excel_file_not_exists(self):
        """测试加载不存在的 Excel 文件"""
        with pytest.raises(DataLoadError):
            self.mapper.load_from_excel("/nonexistent/path/file.xlsx")


class TestValidateRequiredFields:
    """测试 validate_required_fields 方法"""

    def setup_method(self):
        """每个测试方法前设置映射器"""
        self.mapper = FieldMapper()

    def test_validate_all_present(self):
        """测试所有字段都存在"""
        data = {"Hb": 14.0, "WBC": 6.5, "PLT": 200}
        is_valid, missing = self.mapper.validate_required_fields(
            ["Hb", "WBC", "PLT"], data
        )
        assert is_valid is True
        assert len(missing) == 0

    def test_validate_some_missing(self):
        """测试部分字段缺失"""
        data = {"Hb": 14.0, "WBC": 6.5}
        is_valid, missing = self.mapper.validate_required_fields(
            ["Hb", "WBC", "PLT"], data
        )
        assert is_valid is False
        assert "PLT" in missing

    def test_validate_none_data(self):
        """测试数据为 None"""
        is_valid, missing = self.mapper.validate_required_fields(
            ["Hb", "WBC"], None
        )
        assert is_valid is False

    def test_validate_uses_loaded_data(self):
        """测试使用已加载的数据"""
        self.mapper.load_from_dict({"Hb": 14.0, "WBC": 6.5}, is_patient=False)
        is_valid, missing = self.mapper.validate_required_fields(["Hb", "WBC"])
        assert is_valid is True


class TestToUnifiedSchema:
    """测试 to_unified_schema 方法"""

    def setup_method(self):
        """每个测试方法前设置映射器"""
        self.mapper = FieldMapper()

    def test_unified_schema_patient_and_labs(self):
        """测试统一模式包含患者信息和检验结果"""
        data = {
            "patient_id": "P001",
            "name": "张三",
            "Hb": 14.0,
            "WBC": 6.5,
        }
        self.mapper.load_from_dict(data, is_patient=True)
        # 由于 is_patient=True，患者信息会被规范化，但检验结果字段会被跳过
        # 需要重新用正确方式加载
        mapper2 = FieldMapper()
        patient_data = {"patient_id": "P001", "name": "张三"}
        mapper2.load_from_dict(patient_data, is_patient=True)
        lab_data = {"Hb": 14.0, "WBC": 6.5}
        mapper2.load_from_dict(lab_data, is_patient=False)

        unified = mapper2.to_unified_schema()

        assert "patient_info" in unified
        assert "lab_results" in unified
        assert "abnormal_flags" in unified
        assert "reference_ranges" in unified

    def test_unified_schema_separates_patient_and_labs(self):
        """测试患者信息和检验结果分离"""
        # FieldMapper is designed to load either patient data OR lab data
        # We test that patient fields are recognized as patient_info
        # and lab fields (when loaded with is_patient=False) are in lab_results
        patient_mapper = FieldMapper()
        patient_mapper.load_from_dict(
            {"patient_id": "P001", "name": "李四", "gender": "男", "age": 60},
            is_patient=True,
        )
        unified = patient_mapper.to_unified_schema()

        assert unified["patient_info"]["patient_id"] == "P001"
        assert unified["patient_info"]["name"] == "李四"
        assert len(unified["lab_results"]) == 0

        # Now test lab data separately
        lab_mapper = FieldMapper()
        lab_mapper.load_from_dict({"Hb": 14.0, "WBC": 6.5}, is_patient=False)
        lab_unified = lab_mapper.to_unified_schema()

        assert lab_unified["lab_results"]["Hb"] == 14.0
        assert lab_unified["lab_results"]["WBC"] == 6.5

    def test_unified_schema_abnormal_flags(self):
        """测试异常标志"""
        patient_mapper = FieldMapper()
        patient_mapper.load_from_dict({"patient_id": "P001"}, is_patient=True)
        # Hb 正常范围是 11.0-17.0，14.0 应该是正常的
        patient_mapper.load_from_dict({"Hb": 14.0}, is_patient=False)

        unified = patient_mapper.to_unified_schema()
        assert unified["abnormal_flags"]["Hb"] is False

    def test_unified_schema_low_hb_abnormal(self):
        """测试低血红蛋白标记为异常"""
        patient_mapper = FieldMapper()
        patient_mapper.load_from_dict({"patient_id": "P001"}, is_patient=True)
        # Hb 正常范围是 11.0-17.0，8.0 应该异常
        patient_mapper.load_from_dict({"Hb": 8.0}, is_patient=False)

        unified = patient_mapper.to_unified_schema()
        assert unified["abnormal_flags"]["Hb"] is True

    def test_unified_schema_high_hb_abnormal(self):
        """测试高铁血红蛋白标记为异常"""
        patient_mapper = FieldMapper()
        patient_mapper.load_from_dict({"patient_id": "P001"}, is_patient=True)
        # Hb 正常范围是 11.0-17.0，18.0 应该异常
        patient_mapper.load_from_dict({"Hb": 18.0}, is_patient=False)

        unified = patient_mapper.to_unified_schema()
        assert unified["abnormal_flags"]["Hb"] is True

    def test_unified_schema_no_loaded_data_raises(self):
        """测试未加载数据时抛出异常"""
        mapper = FieldMapper()
        with pytest.raises(FieldMappingError):
            mapper.to_unified_schema()

    def test_unified_schema_contains_reference_ranges(self):
        """测试统一模式包含参考范围"""
        patient_mapper = FieldMapper()
        patient_mapper.load_from_dict({"patient_id": "P001"}, is_patient=True)
        patient_mapper.load_from_dict({"Hb": 14.0}, is_patient=False)

        unified = patient_mapper.to_unified_schema()

        assert "Hb" in unified["reference_ranges"]
        assert "min" in unified["reference_ranges"]["Hb"]
        assert "max" in unified["reference_ranges"]["Hb"]
        assert "unit" in unified["reference_ranges"]["Hb"]


class TestGetUnifiedData:
    """测试 get_unified_data 方法"""

    def setup_method(self):
        """每个测试方法前设置映射器"""
        self.mapper = FieldMapper()

    def test_get_unified_data_after_conversion(self):
        """测试转换后获取统一数据"""
        self.mapper.load_from_dict({"patient_id": "P001"}, is_patient=True)
        self.mapper.load_from_dict({"Hb": 14.0}, is_patient=False)

        unified = self.mapper.get_unified_data()
        assert unified is not None
        assert unified["lab_results"]["Hb"] == 14.0

    def test_get_unified_data_caches_result(self):
        """测试统一数据被缓存"""
        self.mapper.load_from_dict({"patient_id": "P001"}, is_patient=True)
        self.mapper.load_from_dict({"Hb": 14.0}, is_patient=False)

        unified1 = self.mapper.get_unified_data()
        unified2 = self.mapper.get_unified_data()
        assert unified1 is unified2  # 应该是同一个对象


class TestGetLabResult:
    """测试 get_lab_result 方法"""

    def setup_method(self):
        """每个测试方法前设置映射器"""
        self.mapper = FieldMapper()

    def test_get_existing_lab_result(self):
        """测试获取存在的检验结果"""
        self.mapper.load_from_dict({"patient_id": "P001"}, is_patient=True)
        self.mapper.load_from_dict({"Hb": 14.5, "WBC": 6.8}, is_patient=False)

        hb = self.mapper.get_lab_result("Hb")
        wbc = self.mapper.get_lab_result("WBC")

        assert hb == 14.5
        assert wbc == 6.8

    def test_get_nonexistent_lab_result(self):
        """测试获取不存在的检验结果"""
        self.mapper.load_from_dict({"patient_id": "P001"}, is_patient=True)
        self.mapper.load_from_dict({"Hb": 14.0}, is_patient=False)

        result = self.mapper.get_lab_result("PLT")
        assert result is None

    def test_get_lab_result_auto_converts(self):
        """测试获取时自动转换"""
        self.mapper.load_from_dict({"patient_id": "P001"}, is_patient=True)
        self.mapper.load_from_dict({"Hb": 14.0}, is_patient=False)

        # 在转换前调用 get_lab_result 应该触发转换
        hb = self.mapper.get_lab_result("Hb")
        assert hb == 14.0


class TestGetFieldAliases:
    """测试 get_field_aliases 方法"""

    def setup_method(self):
        """每个测试方法前设置映射器"""
        self.mapper = FieldMapper()

    def test_get_hb_aliases(self):
        """测试获取 Hb 的别名"""
        aliases = self.mapper.get_field_aliases("Hb")
        assert "Hb" in aliases
        assert "血红蛋白" in aliases
        assert "HGB" in aliases
        assert "hemoglobin" in aliases

    def test_get_plt_aliases(self):
        """测试获取 PLT 的别名"""
        aliases = self.mapper.get_field_aliases("PLT")
        assert "PLT" in aliases
        assert "血小板" in aliases
        assert "血小板计数" in aliases

    def test_get_unknown_aliases(self):
        """测试获取未知字段的别名"""
        aliases = self.mapper.get_field_aliases("UNKNOWN_FIELD")
        assert len(aliases) == 0


class TestAddCustomMapping:
    """测试 add_custom_mapping 方法"""

    def setup_method(self):
        """每个测试方法前设置映射器"""
        self.mapper = FieldMapper()

    def test_add_custom_mapping(self):
        """测试添加自定义映射"""
        self.mapper.add_custom_mapping("肌红蛋白", "Mb")
        assert self.mapper._lab_mapping["肌红蛋白"] == "Mb"

    def test_add_custom_mapping_chainable(self):
        """测试添加自定义映射支持链式调用"""
        result = self.mapper.add_custom_mapping("新字段", "NEW")
        assert result is self.mapper

    def test_custom_mapping_used_in_load(self):
        """测试自定义映射在加载时生效"""
        self.mapper.add_custom_mapping("肌红蛋白", "Mb")
        self.mapper.load_from_dict({"肌红蛋白": 50.0}, is_patient=False)

        assert "Mb" in self.mapper._loaded_data
        assert self.mapper._loaded_data["Mb"] == 50.0


class TestLoadFieldMappingsFromCSV:
    """测试 load_field_mappings_from_csv 函数"""

    def test_load_valid_csv(self, tmp_path):
        """测试加载有效的映射 CSV"""
        csv_file = tmp_path / "mappings.csv"
        csv_file.write_text(
            "alias,standard_name\nHb,Hb\n血红蛋白,Hb\nWBC,WBC",
            encoding="utf-8",
        )

        mappings = load_field_mappings_from_csv(csv_file)

        assert mappings["Hb"] == "Hb"
        assert mappings["血红蛋白"] == "Hb"
        assert mappings["WBC"] == "WBC"

    def test_load_csv_with_extra_columns(self, tmp_path):
        """测试加载包含额外列的 CSV"""
        csv_file = tmp_path / "mappings.csv"
        csv_file.write_text(
            "alias,standard_name,description\nHb,Hb,血红蛋白\nWBC,WBC,白细胞",
            encoding="utf-8",
        )

        mappings = load_field_mappings_from_csv(csv_file)

        assert mappings["Hb"] == "Hb"
        assert mappings["WBC"] == "WBC"

    def test_load_csv_strips_whitespace(self, tmp_path):
        """测试加载时去除空白"""
        csv_file = tmp_path / "mappings.csv"
        csv_file.write_text(
            "alias,standard_name\n Hb , Hb \n 血红蛋白 , Hb ",
            encoding="utf-8",
        )

        mappings = load_field_mappings_from_csv(csv_file)

        assert mappings["Hb"] == "Hb"
        assert mappings["血红蛋白"] == "Hb"

    def test_load_csv_file_not_exists(self):
        """测试加载不存在的文件"""
        with pytest.raises(DataLoadError):
            load_field_mappings_from_csv("/nonexistent/path/mappings.csv")


class TestFieldNormalization:
    """测试字段名规范化"""

    def setup_method(self):
        """每个测试方法前设置映射器"""
        self.mapper = FieldMapper()

    def test_exact_match(self):
        """测试精确匹配"""
        self.mapper.load_from_dict({"Hb": 14.0}, is_patient=False)
        assert "Hb" in self.mapper._loaded_data

    def test_case_insensitive_match(self):
        """测试大小写不敏感匹配"""
        self.mapper.load_from_dict({"HGB": 14.0}, is_patient=False)
        assert "Hb" in self.mapper._loaded_data
        assert self.mapper._loaded_data["Hb"] == 14.0

    def test_fuzzy_match(self):
        """测试模糊匹配"""
        self.mapper.load_from_dict({"hemoglobin": 14.0}, is_patient=False)
        assert "Hb" in self.mapper._loaded_data
        assert self.mapper._loaded_data["Hb"] == 14.0

    def test_ecg_conclusion_mapping(self):
        """测试心电图结论映射"""
        self.mapper.load_from_dict(
            {"心电图结论": "ST-T改变"}, is_patient=False
        )
        assert "ECG_conclusion" in self.mapper._loaded_data
        assert self.mapper._loaded_data["ECG_conclusion"] == "ST-T改变"

    def test_chest_xray_conclusion_mapping(self):
        """测试胸片结论映射"""
        self.mapper.load_from_dict(
            {"胸片": "双肺纹理增粗"}, is_patient=False
        )
        assert "Chest_Xray_conclusion" in self.mapper._loaded_data


class TestReferenceRanges:
    """测试参考范围"""

    def test_reference_ranges_exist(self):
        """测试参考范围数据存在"""
        assert "Hb" in REFERENCE_RANGES
        assert "WBC" in REFERENCE_RANGES
        assert "PLT" in REFERENCE_RANGES
        assert "PT" in REFERENCE_RANGES
        assert "APTT" in REFERENCE_RANGES

    def test_reference_range_structure(self):
        """测试参考范围结构"""
        hb_range = REFERENCE_RANGES["Hb"]
        assert "min" in hb_range
        assert "max" in hb_range
        assert "unit" in hb_range
        assert hb_range["min"] == 11.0
        assert hb_range["max"] == 17.0
        assert hb_range["unit"] == "g/dL"


class TestIntegration:
    """集成测试"""

    def test_full_field_mapping_workflow(self):
        """测试完整字段映射工作流"""
        # 创建患者数据映射器
        patient_mapper = FieldMapper()
        patient_mapper.load_from_dict(
            {
                "patient_id": "P001",
                "姓名": "张三",  # alias for name
                "性别": "男",    # alias for gender
                "年龄": 65,      # alias for age
            },
            is_patient=True,
        )
        patient_unified = patient_mapper.to_unified_schema()

        # 验证患者信息
        assert patient_unified["patient_info"]["patient_id"] == "P001"
        assert patient_unified["patient_info"]["name"] == "张三"

        # 创建检验数据映射器
        lab_mapper = FieldMapper()
        lab_mapper.add_custom_mapping("肌红蛋白", "Mb")

        # 加载检验结果（使用各种别名）
        lab_mapper.load_from_dict(
            {
                "血红蛋白": 8.5,  # Hb alias, 低于正常
                "白细胞计数": 12.0,  # WBC alias, 高于正常
                "血小板": 60,  # PLT alias, 低于正常
                "PT": 28.0,  # 高于正常
                "APTT": 35.0,  # 正常
                "K": 4.0,  # 正常
            },
            is_patient=False,
        )
        lab_unified = lab_mapper.to_unified_schema()

        # 验证检验结果
        assert lab_unified["lab_results"]["Hb"] == 8.5
        assert lab_unified["lab_results"]["WBC"] == 12.0
        assert lab_unified["lab_results"]["PLT"] == 60

        # 验证异常标志
        assert lab_unified["abnormal_flags"]["Hb"] is True  # 8.5 < 11.0
        assert lab_unified["abnormal_flags"]["WBC"] is True  # 12.0 > 10.0
        assert lab_unified["abnormal_flags"]["PLT"] is True  # 60 < 100
        assert lab_unified["abnormal_flags"]["APTT"] is False  # 35.0 is in range [25, 45]
        assert lab_unified["abnormal_flags"]["K"] is False  # 4.0 is in range [3.5, 5.3]

        # 验证自定义映射
        lab_mapper2 = FieldMapper()
        lab_mapper2.add_custom_mapping("肌红蛋白", "Mb")
        lab_mapper2.load_from_dict({"肌红蛋白": 50.0}, is_patient=False)
        assert lab_mapper2.get_lab_result("Mb") == 50.0

    def test_multiple_aliases_same_field(self):
        """测试多个别名指向同一字段"""
        mapper = FieldMapper()

        # 使用不同别名加载同一字段
        mapper.load_from_dict({"Hb": 14.0}, is_patient=False)
        assert mapper.get_lab_result("Hb") == 14.0

        mapper2 = FieldMapper()
        mapper2.load_from_dict({"血红蛋白": 13.5}, is_patient=False)
        assert mapper2.get_lab_result("Hb") == 13.5

        mapper3 = FieldMapper()
        mapper3.load_from_dict({"HGB": 13.0}, is_patient=False)
        assert mapper3.get_lab_result("Hb") == 13.0


if __name__ == "__main__":
    pytest.main([__file__, "-v"])