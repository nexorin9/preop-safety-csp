# 数据文件说明

本目录包含术前安全约束求解预警系统的示例数据和配置文件。

## 文件说明

### 1. `sample_patients.csv` - 示例患者数据

包含 **10 名模拟患者**的术前检验检查数据，用于测试和演示系统功能：

| 患者ID | 场景类型 | 风险等级 | 说明 |
|--------|----------|----------|------|
| P001 | 正常案例 | GREEN | 所有指标正常，可按计划手术 |
| P002 | 轻度贫血 | YELLOW | Hb 9.2g/dL，中度贫血（心脏手术需关注） |
| P003 | 重度贫血+感染 | RED | Hb 6.2g/dL + 肺部感染，多项异常 |
| P004 | 凝血障碍 | RED | PT 28.5s > 25s，椎管内麻醉禁忌 |
| P005 | 血小板减少 | RED | PLT 42×10⁹/L < 50，椎管内麻醉禁忌 |
| P006 | 高血糖 | RED | GLU 15.2mmol/L > 13.9，择期手术需延期 |
| P007 | 肾功能不全 | RED | Cr 520μmol/L > 450，重度肾功能不全 |
| P008 | 急性心梗 | RED | ECG 显示急性心肌梗死，择期手术极高风险 |
| P009 | 肺部感染 | RED | 胸片显示肺部感染，择期手术暂缓 |
| P010 | 高龄多异常 | RED | 78岁 + 多项异常，高龄多系统疾病风险 |

**CSV 字段说明**：

| 字段名 | 类型 | 说明 |
|--------|------|------|
| patient_id | 字符串 | 患者唯一标识符 |
| name | 字符串 | 患者姓名 |
| gender | 字符串 | 性别（男/女） |
| age | 整数 | 年龄（岁） |
| surgery_type | 字符串 | 拟施手术类型 |
| anesthesia_type | 字符串 | 麻醉方式 |
| department | 字符串 | 科室 |
| surgery_urgency | 字符串 | 手术紧迫性（择期/限期/急诊） |
| ASA_class | 整数 | ASA 麻醉分级（I-VI） |
| surgery_duration | 整数 | 预计手术时长（分钟） |
| Hb | 浮点数 | 血红蛋白（g/dL） |
| WBC | 浮点数 | 白细胞计数（×10⁹/L） |
| PLT | 浮点数 | 血小板计数（×10⁹/L） |
| PT | 浮点数 | 凝血酶原时间（秒） |
| APTT | 浮点数 | 活化部分凝血活酶时间（秒） |
| FBG | 浮点数 | 纤维蛋白原（g/L） |
| Cr | 浮点数 | 血肌酐（μmol/L） |
| BUN | 浮点数 | 血尿素氮（mmol/L） |
| GLU | 浮点数 | 空腹血糖（mmol/L） |
| K | 浮点数 | 血钾（mmol/L） |
| Na | 浮点数 | 血钠（mmol/L） |
| Cl | 浮点数 | 血氯（mmol/L） |
| Alb | 浮点数 | 白蛋白（g/L） |
| ALT | 浮点数 | 谷丙转氨酶（U/L） |
| AST | 浮点数 | 谷草转氨酶（U/L） |
| TBiL | 浮点数 | 总胆红素（μmol/L） |
| ECG_conclusion | 字符串 | 心电图结论 |
| Chest_Xray_conclusion | 字符串 | 胸片结论 |
| abnormal_count | 整数 | 异常指标数量（仅供参考） |

### 2. `sample_field_mapping.csv` - 示例自定义字段映射

展示如何为不同的 HIS/LIS 系统配置字段别名映射。

**格式说明**：
- 第一列：原始字段名（来自各系统的实际字段名）
- 第二列：标准字段名（系统内部使用的统一字段名）
- 第三列：字段描述（可选）

**使用示例**：
```python
from src.field_mapping import FieldMapper

mapper = FieldMapper()
mapper.load_field_mappings_from_csv("data/sample_field_mapping.csv")
```

### 3. `contraindication_rules.yaml` - 手术禁忌规则知识库

基于 ASA 指南和国内《麻醉质量控制标准》构建的禁忌规则库。

**规则分类**：
- `asa_class`: ASA 分级相关禁忌
- `cardiac`: 心脏相关禁忌
- `coagulation`: 凝血功能相关禁忌
- `metabolic`: 代谢相关禁忌（血糖、电解质）
- `renal`: 肾功能相关禁忌
- `respiratory`: 呼吸功能相关禁忌
- `general`: 综合风险评估

**规则严重程度**：
- `critical`: 红色警戒，必须处理后方可手术
- `warning`: 黄色关注，需评估后谨慎手术

### 4. `field_mappings.csv` - 标准字段映射表

系统内置的标准字段别名注册表，定义了常用检验指标的多种表示方式。

---

## 使用示例

### 使用 CLI 分析示例数据

```bash
# 批量分析示例患者数据
python -m src.cli batch -i data/sample_patients.csv -o results.jsonl

# 单患者查询（交互式）
python -m src.cli single

# 单患者查询（JSON 文件）
python -m src.cli single -i patient.json

# 验证配置
python -m src.cli check-config
```

### 使用 Streamlit Web 界面

```bash
streamlit run app.py
```

在 "单患者预审" 页面手动输入患者数据，或在 "批量分析" 页面上传 `sample_patients.csv` 进行批量分析。

### 使用 Python API

```python
from src.engine import PreopSafetyEngine

# 初始化引擎
engine = PreopSafetyEngine()

# 加载示例数据
result = engine.analyze_from_csv(
    csv_path="data/sample_patients.csv",
    surgery_type="胆囊切除术",
    surgery_urgency="择期"
)

# 获取风险等级
print(f"风险等级: {result['risk_level']}")
print(f"冲突数量: {result['violation_count']}")
```

---

## 注意事项

1. 示例数据为**模拟数据**，仅用于测试和演示目的
2. 实际使用时，请替换为真实的患者检验数据
3. CSV 文件应使用 **UTF-8** 编码
4. 字段名大小写不敏感，系统会自动处理
