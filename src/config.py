"""
配置文件：路径常量、默认配置
"""
import os
from pathlib import Path

# 项目根目录
PROJECT_ROOT = Path(__file__).parent.parent

# 数据目录
DATA_DIR = PROJECT_ROOT / "data"
DATA_DIR.mkdir(exist_ok=True)

# 默认规则文件路径
DEFAULT_RULES_FILE = DATA_DIR / "contraindication_rules.yaml"

# 默认字段映射文件路径
DEFAULT_FIELD_MAPPING_FILE = DATA_DIR / "field_mappings.csv"

# 示例数据目录
SAMPLE_DATA_DIR = DATA_DIR / "sample_patients.csv"

# 输出目录
OUTPUT_DIR = PROJECT_ROOT / "output"
OUTPUT_DIR.mkdir(exist_ok=True)

# 日志目录
LOG_DIR = PROJECT_ROOT / "logs"
LOG_DIR.mkdir(exist_ok=True)

# CP-SAT 求解器默认配置
DEFAULT_SOLVER_TIMEOUT_SECONDS = 30  # 求解超时（秒）
DEFAULT_LOG_PROBLEM = False  # 是否记录问题模型

# 风险等级阈值
RISK_LEVEL_THRESHOLDS = {
    "GREEN": 0,       # 无冲突
    "YELLOW": 2,      # 2个以下警告级冲突，或1个警告级冲突
    "RED": 999,       # 任何严重冲突，或超过阈值
}

# 严重程度权重
SEVERITY_WEIGHTS = {
    "critical": 3,
    "warning": 1,
}

# 报告输出格式
REPORT_FORMATS = ["text", "csv", "json"]

# CSV 输入默认字段（必填）
REQUIRED_PATIENT_FIELDS = ["patient_id", "name", "age", "gender"]

# CSV 输入默认检验字段（必填）
REQUIRED_LAB_FIELDS = [
    "Hb", "WBC", "PLT", "PT", "APTT",
    "Cr", "BUN", "GLU", "K", "Na",
]

# 可选检验字段
OPTIONAL_LAB_FIELDS = [
    "Hct", "FBG", "Alb", "ALT", "AST",
    "TBiL", "Cl", "ECG_conclusion", "Chest_Xray_conclusion",
]
