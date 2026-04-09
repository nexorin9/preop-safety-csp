# Preop-Safety-CSP（术前安全约束求解预警系统）

基于 OR-Tools CP-SAT 约束求解器的术前安全检查预警系统，辅助麻醉医生和外科医生在手术前快速识别潜在的禁忌证风险。

## 项目背景

术前评估是保障手术安全的关键环节。麻醉医生需要在有限时间内综合分析患者的检验检查结果，判断是否存在手术禁忌。然而：
- 禁忌规则来源分散（ASA指南、国内麻醉质量控制标准、各医院内部规定）
- 规则之间可能存在冲突或重叠
- 手工核对耗时且容易遗漏

本工具通过**约束求解**的方式，将禁忌规则形式化，利用 CP-SAT 自动检测疑似矛盾项，输出风险等级和冲突清单。

## 功能特性

### 核心功能

- **智能冲突检测**：基于 OR-Tools CP-SAT 约束求解器，自动检测检验结果与禁忌规则之间的冲突
- **多数据源适配**：支持多种 HIS/LIS 数据格式，自动统一字段名
- **可解释的决策**：输出详细的冲突清单和建议措施，便于医生复核
- **灵活的规则引擎**：禁忌规则以 YAML 格式管理，支持热重载

### 风险等级

| 等级 | 颜色 | 含义 |
|------|------|------|
| GREEN | 绿色 | 检验结果在安全范围内，未发现明显禁忌 |
| YELLOW | 黄色 | 存在轻度异常或需要关注的指标，建议进一步评估 |
| RED | 红色 | 存在严重禁忌或矛盾项，需麻醉/外科会诊 |

### 接口方式

- **CLI 批量查询**：支持 CSV 批量导入，快速筛选高风险患者
- **Streamlit 单患者预审**：Web 界面，适合门诊或住院单患者预审
- **医生报告**：生成简洁的医生友好报告格式

## 技术栈

- **约束求解**：OR-Tools CP-SAT
- **Web 界面**：Streamlit
- **数据处理**：Pandas
- **配置管理**：PyYAML
- **CLI 框架**：Click
- **测试**：Pytest

## 安装使用

### 环境要求

- Python 3.9+
- pip

### 安装步骤

```bash
# 克隆仓库
git clone <repository-url>
cd preop-safety-csp

# 安装依赖
pip install -r requirements.txt
```

### CLI 使用

```bash
# 单患者查询（交互式）
python run_cli.py single

# 批量 CSV 分析
python run_cli.py batch --input data/sample_patients.csv --output results/

# 验证规则配置
python run_cli.py check-config --rules data/contraindication_rules.yaml

# 生成医生报告
python run_cli.py doctor-report --input patient_data.json
```

### Streamlit Web 应用

```bash
streamlit run app.py
```

然后在浏览器中打开 `http://localhost:8501`

### 输入数据格式

CSV 文件应包含以下字段（字段名支持别名，详见 `data/field_mappings.csv`）：

| 字段名 | 说明 | 示例 |
|--------|------|------|
| patient_id | 患者ID | P001 |
| name | 姓名 | 张三 |
| gender | 性别 | 男/女 |
| age | 年龄 | 65 |
| surgery_type | 拟施手术类型 | 腹腔镜胆囊切除术 |
| Hb | 血红蛋白 (g/dL) | 11.5 |
| PLT | 血小板 (×10⁹/L) | 150 |
| PT | 凝血酶原时间 (s) | 12.5 |
| GLU | 血糖 (mmol/L) | 5.6 |
| Cr | 肌酐 (μmol/L) | 85 |

## 禁忌规则

系统内置以下类型的禁忌规则（详见 `data/contraindication_rules.yaml`）：

- **ASA 分级相关**：根据患者全身状况评估手术风险
- **心脏手术禁忌**：Hb、血糖、心肌梗死时间窗等
- **凝血功能**：PT、APTT、PLT 异常对椎管内麻醉的影响
- **呼吸功能**：胸片显示肺部感染对择期手术的影响
- **肾功能**：Cr 异常增加麻醉风险

### 禁忌规则 YAML 编写指南

规则文件位于 `data/contraindication_rules.yaml`，采用 YAML 格式存储。

#### 规则结构

```yaml
version: "1.0"
last_updated: "2026-04-09"

contraindications:
  - id: "规则ID"                    # 唯一标识，格式：类别-序号
    name: "规则名称"                # 简洁的中文名称
    description: "规则描述"         # 详细说明
    category: "asa_class"           # 类别：asa_class/cardiac/coagulation/respiratory/renal/metabolic/general
    applicable_surgery_types: []    # 适用手术类型列表，空列表表示全部适用
    severity: "critical"            # 严重程度：critical/warning
    urgency: ["择期"]               # 适用手术紧迫性：择期/限期/急诊/all
    conditions:                     # 触发条件（支持 AND/OR 组合）
      - type: "lab"                # 条件类型：lab（检验值）/text（文本匹配）/composite（复合条件）
        field: "Hb"                # 字段名（与输入 CSV 列名对应）
        operator: "lt"             # 比较运算符
        value: 7                   # 阈值
        unit: "g/dL"               # 单位（可选，用于显示）
        severity: "critical"       # 该条件的严重程度
    suggested_action: "建议措施"   # 违反规则后的处理建议
    references: "参考依据"         # 规则来源依据
    tags: ["标签1", "标签2"]       # 标签，用于搜索和分类
```

#### 支持的字段

**患者基本信息字段**：
| 字段名 | 说明 | 示例 |
|--------|------|------|
| patient_id | 患者ID | P001 |
| name | 姓名 | 张三 |
| gender | 性别 | 男/女 |
| age | 年龄 | 65 |
| surgery_type | 拟施手术类型 | 腹腔镜胆囊切除术 |
| anesthesia_type | 麻醉方式 | 全身麻醉/椎管内麻醉 |
| department | 科室 | 普外科 |
| surgery_urgency | 手术紧迫性 | 择期/限期/急诊 |
| ASA_class | ASA分级 | I/II/III/IV/V/VI |
| surgery_duration | 手术时长（分钟） | 120 |

**检验指标字段**：
| 字段名 | 说明 | 单位 |
|--------|------|------|
| Hb | 血红蛋白 | g/dL |
| WBC | 白细胞计数 | ×10⁹/L |
| PLT | 血小板计数 | ×10⁹/L |
| PT | 凝血酶原时间 | s |
| APTT | 活化部分凝血活酶时间 | s |
| FBG | 纤维蛋白原 | g/L |
| Cr | 肌酐 | μmol/L |
| BUN | 尿素氮 | mmol/L |
| GLU | 血糖 | mmol/L |
| K | 血钾 | mmol/L |
| Na | 血钠 | mmol/L |
| Cl | 血氯 | mmol/L |
| Alb | 白蛋白 | g/L |
| ALT | 谷丙转氨酶 | U/L |
| AST | 谷草转氨酶 | U/L |
| TBiL | 总胆红素 | μmol/L |
| ECG_conclusion | 心电图结论 | 文本 |
| Chest_Xray_conclusion | 胸片结论 | 文本 |

**系统计算字段**：
| 字段名 | 说明 |
|--------|------|
| abnormal_count | 异常指标数量（系统自动计算） |

#### 运算符说明

| 运算符 | 含义 | 示例 |
|--------|------|------|
| lt | 小于 | Hb < 7 |
| le | 小于等于 | PLT <= 50 |
| gt | 大于 | Cr > 450 |
| ge | 大于等于 | age >= 75 |
| eq | 等于 | ASA_class == III |
| ne | 不等于 | surgery_urgency != 急诊 |
| contains | 文本包含 | ECG_conclusion contains "心肌梗死" |
| not_contains | 文本不包含 | ECG_conclusion not_contains "陈旧性" |

#### 条件组合逻辑

**AND 组合**（所有条件都满足才触发）：
```yaml
conditions:
  - type: "composite"
    logic: "AND"
    conditions:
      - type: "lab"
        field: "Hb"
        operator: "lt"
        value: 7
        severity: "critical"
      - type: "lab"
        field: "surgery_urgency"
        operator: "eq"
        value: "择期"
        severity: "warning"
```

**OR 组合**（任一条件满足即触发）：
```yaml
conditions:
  - type: "composite"
    logic: "OR"
    conditions:
      - type: "lab"
        field: "ALT"
        operator: "gt"
        value: 200
        severity: "critical"
      - type: "lab"
        field: "AST"
        operator: "gt"
        value: 200
        severity: "critical"
```

#### 添加自定义规则示例

假设医院需要添加一条「血糖控制不佳的糖尿病患者择期手术需评估」的规则：

```yaml
  - id: "DIAB-001"
    name: "糖尿病患者择期手术需HbA1c评估"
    description: "已知糖尿病患者进行择期手术时，需评估近3个月血糖控制情况"
    category: "metabolic"
    applicable_surgery_types: []
    severity: "warning"
    urgency: ["择期"]
    conditions:
      - type: "composite"
        logic: "AND"
        conditions:
          - type: "lab"
            field: "GLU"
            operator: "gt"
            value: 7.0
            severity: "warning"
          - type: "lab"
            field: "surgery_urgency"
            operator: "eq"
            value: "择期"
            severity: "warning"
    suggested_action: "建议完善HbA1c检测，请内分泌科会诊评估血糖控制方案"
    references: "《围术期血糖管理专家共识》"
    tags: ["糖尿病", "血糖", "择期手术"]
```

### 示例输出解读

#### 文本报告格式

```
============================================================
术前安全约束求解预警报告
生成时间: 2026-04-09 12:14:01
============================================================

【风险评估】
  风险等级: [✓] 安全

【冲突统计】
  未发现禁忌冲突

【求解器统计】
  求解耗时: 0.014 秒
  求解状态: OPTIMAL
  规则数量: 18
  违反规则: 0
  总惩罚权重: 43

============================================================
报告生成完毕
```

**报告各部分说明**：

| 部分 | 说明 |
|------|------|
| 风险等级 | 安全（绿灯）/ 警告（黄灯）/ 危险（红灯） |
| 冲突统计 | 违反的禁忌规则数量及严重程度分布 |
| 求解器统计 | CP-SAT 求解器的性能指标 |

#### JSON 报告格式

```json
{
  "report_type": "preop_safety_analysis",
  "generated_at": "2026-04-09T12:14:01",
  "patient": {
    "patient_id": "P003"
  },
  "risk_level": "green",
  "risk_text": "安全",
  "summary": {
    "total_violations": 0,
    "critical_count": 0,
    "warning_count": 0,
    "has_violations": false
  },
  "violations": [],
  "solver_stats": {
    "solve_time_seconds": 0.014,
    "status": "OPTIMAL",
    "num_rules": 18,
    "num_violations": 0,
    "total_weight": 43
  }
}
```

**JSON 字段说明**：

| 字段 | 说明 |
|------|------|
| risk_level | green/yellow/red |
| risk_text | 风险等级中文描述 |
| summary.total_violations | 违反规则总数 |
| summary.critical_count | 严重（critical）规则违反数 |
| summary.warning_count | 警告（warning）规则违反数 |
| solver_stats.status | 求解器状态：OPTIMAL/FEASIBLE/INFEASIBLE |

#### CSV 冲突明细表格式

```csv
rule_id,rule_name,field,current_value,threshold,severity,suggested_action
COAG-001,PT显著延长椎管内麻醉禁忌,PT,28.5,25,critical,禁止行椎管内麻醉，改用全身麻醉
GLUC-001,严重高血糖需内分泌会诊,GLU,15.2,13.9,critical,延期择期手术，请内分泌科调整血糖方案
```

## 常见问题（FAQ）

### Q1: 系统提示「未发现禁忌冲突」，是否意味着可以安全手术？

**A**: 不一定。「未发现禁忌冲突」仅表示患者的检验检查结果未触发系统内置规则中的禁忌条件。系统不能替代医生的专业判断，以下情况可能导致假阴性：
- 患者的异常情况未被现有规则覆盖
- 检验结果处于「灰区」（临界值附近）
- 多种轻度异常组合可能产生风险但单一规则无法检测
- 文本类结论（如心电图、胸片）的描述方式多样，可能存在漏识别

**建议**：即使系统提示安全，医生仍应根据患者具体情况、病史、体检结果进行综合评估。

### Q2: 如何添加医院自定义的禁忌规则？

**A**: 编辑 `data/contraindication_rules.yaml` 文件，按照「禁忌规则 YAML 编写指南」添加新规则。建议：
1. 先在 `check-config` 命令中验证 YAML 格式是否正确
2. 添加规则时注明参考依据（如院感控办规定、科室共识等）
3. 定期审查规则是否与最新临床指南一致

### Q3: 批量分析时支持哪些输入格式？

**A**: 批量分析支持标准 CSV 格式，每行一个患者，列名为字段名。系统会自动识别以下常见字段别名：
- `Hb` / `血红蛋白`
- `PLT` / `血小板`
- `PT` / `凝血酶原时间`
- `GLU` / `血糖`
- `Cr` / `肌酐`
- 等等（详见 `data/field_mappings.csv`）

### Q4: 风险等级是如何计算的？

**A**: 基于 CP-SAT 求解结果，系统按以下规则计算风险等级：

| 风险等级 | 条件 |
|----------|------|
| 🟢 GREEN（安全） | 无 critical 规则违反，且 warning 规则违反 ≤ 2 项 |
| 🟡 YELLOW（警告） | 无 critical 规则违反，但 warning 规则违反 > 2 项 |
| 🔴 RED（危险） | 存在任意 1 项及以上 critical 规则违反 |

### Q5: CP-SAT 求解器显示 INFEASIBLE 是什么意思？

**A**: INFEASIBLE 表示在给定约束条件下无解。这通常发生在：
- 规则之间存在逻辑冲突（同一患者的条件同时满足互相矛盾的规则）
- 输入数据包含无法满足任何规则的极端值

如遇到此情况，请检查 `data/contraindication_rules.yaml` 中的规则是否存在逻辑冲突。

### Q6: 如何处理文本字段（如心电图结论）的识别？

**A**: 系统使用简单的关键词匹配进行文本识别。建议：
- 心电图/胸片结论字段填写时使用规范术语
- 如「急性心肌梗死」「肺水肿」「肺部感染」等关键词可被准确识别
- 注意区分「陈旧性心肌梗死」和「急性心肌梗死」（系统会排除陈旧性描述）
- 如需更精确的文本分析，可后续接入 NLP 模型扩展

## 项目结构

```
preop-safety-csp/
├── .gitignore
├── README.md
├── requirements.txt
├── buymeacoffee.png          # 打赏图片
├── app.py                    # Streamlit Web 应用入口
├── run_cli.py                # CLI 运行脚本
├── src/
│   ├── __init__.py
│   ├── config.py             # 配置和路径常量
│   ├── exceptions.py         # 自定义异常类
│   ├── field_mapping.py      # 字段映射模块
│   ├── models.py             # 数据模型
│   ├── knowledge_base.py     # 禁忌知识库加载器
│   ├── cpsat_variables.py    # CP-SAT 变量定义
│   ├── cpsat_constraints.py  # CP-SAT 约束条件构建
│   ├── cpsat_solver.py       # CP-SAT 求解器引擎
│   ├── report_generator.py   # 分析报告生成器
│   ├── engine.py             # 主分析引擎
│   └── cli.py                # CLI 模块
├── data/
│   ├── contraindication_rules.yaml  # 禁忌规则
│   ├── field_mappings.csv           # 字段映射示例
│   └── sample_patients.csv          # 示例患者数据
└── tests/
    ├── __init__.py
    ├── test_field_mapping.py
    ├── test_knowledge_base.py
    ├── test_cpsat_solver.py
    ├── test_engine.py
    └── test_report_generator.py
```

## 开发指南

### 运行测试

```bash
pytest tests/ -v
```

### 代码规范

```bash
ruff check src/
```

## 免责声明

本工具仅供参考，不能替代专业医学判断。最终手术决策应由具有执业资格的麻醉医生和外科医生根据患者具体情况做出。

---

## 支持作者

如果您觉得这个项目对您有帮助，欢迎打赏支持！
Wechat:gdgdmp
![Buy Me a Coffee](buymeacoffee.png)

**Buy me a coffee (crypto)**

| 币种 | 地址 |
|------|------|
| BTC | `bc1qc0f5tv577z7yt59tw8sqaq3tey98xehy32frzd` |
| ETH / USDT | `0x3b7b6c47491e4778157f0756102f134d05070704` |
| SOL | `6Xuk373zc6x6XWcAAuqvbWW92zabJdCmN3CSwpsVM6sd` |
