# Preop-Safety-CSP (Preoperative Safety Constraint Solver Early Warning System)

A preoperative safety checking early warning system based on the OR-Tools CP-SAT constraint solver, designed to assist anesthesiologists and surgeons in quickly identifying potential contraindication risks before surgery.

## Project Background

Preoperative assessment is a critical环节 for ensuring surgical safety. Anesthesiologists need to comprehensively analyze patients' test and examination results within a limited time to determine whether there are surgical contraindications. However:

- Contraindication rules come from scattered sources (ASA guidelines, domestic anesthesia quality control standards, hospital-specific regulations)
- Rules may conflict or overlap with each other
- Manual verification is time-consuming and prone to omissions

This tool uses a **constraint solving** approach to formalize contraindication rules and employs CP-SAT to automatically detect suspected contradictions, outputting risk levels and conflict lists.

## Features

### Core Functions

- **Intelligent Conflict Detection**: Based on OR-Tools CP-SAT constraint solver, automatically detects conflicts between test results and contraindication rules
- **Multi-Source Data Adaptation**: Supports various HIS/LIS data formats with automatic field name unification
- **Explainable Decisions**: Outputs detailed conflict lists and suggested actions for easy doctor review
- **Flexible Rule Engine**: Contraindication rules managed in YAML format with hot-reload support

### Risk Levels

| Level | Color | Meaning |
|-------|-------|---------|
| GREEN | Green | Test results are within safe range, no obvious contraindications found |
| YELLOW | Yellow | Mild abnormalities or indicators requiring attention, further evaluation recommended |
| RED | Red | Severe contraindications or contradictions found, anesthesia/surgery consultation required |

### Interface Methods

- **CLI Batch Query**: Supports CSV batch import for rapid high-risk patient screening
- **Streamlit Single Patient Pre-Review**: Web interface, suitable for outpatient or inpatient single patient pre-review
- **Doctor Report**: Generates concise, doctor-friendly report formats

## Tech Stack

- **Constraint Solving**: OR-Tools CP-SAT
- **Web Interface**: Streamlit
- **Data Processing**: Pandas
- **Configuration Management**: PyYAML
- **CLI Framework**: Click
- **Testing**: Pytest

## Installation

### Environment Requirements

- Python 3.9+
- pip

### Installation Steps

```bash
# Clone the repository
git clone <repository-url>
cd preop-safety-csp

# Install dependencies
pip install -r requirements.txt
```

### CLI Usage

```bash
# Single patient query (interactive)
python run_cli.py single

# Batch CSV analysis
python run_cli.py batch --input data/sample_patients.csv --output results/

# Validate rule configuration
python run_cli.py check-config --rules data/contraindication_rules.yaml

# Generate doctor report
python run_cli.py doctor-report --input patient_data.json
```

### Streamlit Web Application

```bash
streamlit run app.py
```

Then open `http://localhost:8501` in your browser.

### Input Data Format

CSV files should contain the following fields (field names support aliases, see `data/field_mappings.csv`):

| Field | Description | Example |
|-------|-------------|---------|
| patient_id | Patient ID | P001 |
| name | Name | John Doe |
| gender | Gender | Male/Female |
| age | Age | 65 |
| surgery_type | Planned surgery type | Laparoscopic cholecystectomy |
| Hb | Hemoglobin (g/dL) | 11.5 |
| PLT | Platelet count (×10⁹/L) | 150 |
| PT | Prothrombin time (s) | 12.5 |
| GLU | Blood glucose (mmol/L) | 5.6 |
| Cr | Creatinine (μmol/L) | 85 |

## Contraindication Rules

The system includes the following types of contraindication rules (see `data/contraindication_rules.yaml`):

- **ASA Classification Related**: Surgery risk assessment based on patient's general condition
- **Cardiac Surgery Contraindications**: Hb, blood glucose, myocardial infarction time window, etc.
- **Coagulation Function**: Effects of abnormal PT, APTT, PLT on spinal anesthesia
- **Respiratory Function**: Impact of lung infection shown on chest X-ray on elective surgery
- **Kidney Function**: Elevated creatinine increases anesthesia risk

### Contraindication Rule YAML Writing Guide

The rule file is located at `data/contraindication_rules.yaml` and uses YAML format.

#### Rule Structure

```yaml
version: "1.0"
last_updated: "2026-04-09"

contraindications:
  - id: "rule_id"                    # Unique identifier, format: category-number
    name: "rule_name"                # Concise English name
    description: "rule_description" # Detailed explanation
    category: "asa_class"           # Category: asa_class/cardiac/coagulation/respiratory/renal/metabolic/general
    applicable_surgery_types: []    # Applicable surgery types, empty means all apply
    severity: "critical"            # Severity: critical/warning
    urgency: ["elective"]           # Applicable surgery urgency: elective/urgent/emergency/all
    conditions:                     # Trigger conditions (supports AND/OR combinations)
      - type: "lab"                # Condition type: lab (test value)/text (text match)/composite (compound condition)
        field: "Hb"                # Field name (corresponds to input CSV column name)
        operator: "lt"             # Comparison operator
        value: 7                   # Threshold
        unit: "g/dL"               # Unit (optional, for display)
        severity: "critical"       # Severity of this condition
    suggested_action: "suggested_action"   # Recommended action when rule is violated
    references: "reference_source"         # Rule source reference
    tags: ["tag1", "tag2"]       # Tags for searching and categorization
```

#### Supported Fields

**Patient Basic Information Fields**:
| Field | Description | Example |
|-------|-------------|---------|
| patient_id | Patient ID | P001 |
| name | Name | John Doe |
| gender | Gender | Male/Female |
| age | Age | 65 |
| surgery_type | Planned surgery type | Laparoscopic cholecystectomy |
| anesthesia_type | Anesthesia method | General anesthesia/Spinal anesthesia |
| department | Department | General Surgery |
| surgery_urgency | Surgery urgency | Elective/Urgent/Emergency |
| ASA_class | ASA classification | I/II/III/IV/V/VI |
| surgery_duration | Surgery duration (minutes) | 120 |

**Laboratory Test Fields**:
| Field | Description | Unit |
|-------|-------------|------|
| Hb | Hemoglobin | g/dL |
| WBC | White blood cell count | ×10⁹/L |
| PLT | Platelet count | ×10⁹/L |
| PT | Prothrombin time | s |
| APTT | Activated partial thromboplastin time | s |
| FBG | Fibrinogen | g/L |
| Cr | Creatinine | μmol/L |
| BUN | Blood urea nitrogen | mmol/L |
| GLU | Blood glucose | mmol/L |
| K | Blood potassium | mmol/L |
| Na | Blood sodium | mmol/L |
| Cl | Blood chloride | mmol/L |
| Alb | Albumin | g/L |
| ALT | Alanine aminotransferase | U/L |
| AST | Aspartate aminotransferase | U/L |
| TBiL | Total bilirubin | μmol/L |
| ECG_conclusion | ECG conclusion | Text |
| Chest_Xray_conclusion | Chest X-ray conclusion | Text |

**System Calculated Fields**:
| Field | Description |
|-------|-------------|
| abnormal_count | Number of abnormal indicators (auto-calculated) |

#### Operator Reference

| Operator | Meaning | Example |
|----------|---------|---------|
| lt | Less than | Hb < 7 |
| le | Less than or equal | PLT <= 50 |
| gt | Greater than | Cr > 450 |
| ge | Greater than or equal | age >= 75 |
| eq | Equal to | ASA_class == III |
| ne | Not equal to | surgery_urgency != Emergency |
| contains | Text contains | ECG_conclusion contains "myocardial infarction" |
| not_contains | Text does not contain | ECG_conclusion not_contains "old" |

#### Condition Combination Logic

**AND Combination** (all conditions must be satisfied to trigger):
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
        value: "elective"
        severity: "warning"
```

**OR Combination** (triggers if any condition is met):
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

#### Adding Custom Rules Example

Assuming a hospital needs to add a rule for "Elective surgery patients with poorly controlled diabetes require HbA1c evaluation":

```yaml
  - id: "DIAB-001"
    name: "Diabetes patients undergoing elective surgery require HbA1c evaluation"
    description: "Known diabetic patients undergoing elective surgery need evaluation of blood glucose control in the past 3 months"
    category: "metabolic"
    applicable_surgery_types: []
    severity: "warning"
    urgency: ["elective"]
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
            value: "elective"
            severity: "warning"
    suggested_action: "Recommend completing HbA1c test, consult endocrinology for blood glucose control plan"
    references: "Expert Consensus on Perioperative Blood Glucose Management"
    tags: ["diabetes", "blood glucose", "elective surgery"]
```

### Output Interpretation Guide

#### Text Report Format

```
============================================================
Preoperative Safety Constraint Solver Early Warning Report
Generated: 2026-04-09 12:14:01
============================================================

【Risk Assessment】
  Risk Level: [✓] Safe

【Conflict Statistics】
  No contraindication conflicts found

【Solver Statistics】
  Solve Time: 0.014 seconds
  Solve Status: OPTIMAL
  Rule Count: 18
  Violated Rules: 0
  Total Penalty Weight: 43

============================================================
Report generation complete
```

**Report Sections Explained**:

| Section | Description |
|---------|-------------|
| Risk Level | Safe (green)/Warning (yellow)/Danger (red) |
| Conflict Statistics | Number of violated contraindication rules and severity distribution |
| Solver Statistics | CP-SAT solver performance metrics |

#### JSON Report Format

```json
{
  "report_type": "preop_safety_analysis",
  "generated_at": "2026-04-09T12:14:01",
  "patient": {
    "patient_id": "P003"
  },
  "risk_level": "green",
  "risk_text": "Safe",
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

**JSON Field Reference**:

| Field | Description |
|-------|-------------|
| risk_level | green/yellow/red |
| risk_text | Risk level description in English |
| summary.total_violations | Total number of violated rules |
| summary.critical_count | Number of critical rule violations |
| summary.warning_count | Number of warning rule violations |
| solver_stats.status | Solver status: OPTIMAL/FEASIBLE/INFEASIBLE |

#### CSV Conflict Detail Format

```csv
rule_id,rule_name,field,current_value,threshold,severity,suggested_action
COAG-001,PT significantly elevated is contraindication for spinal anesthesia,PT,28.5,25,critical,Spinal anesthesia prohibited, use general anesthesia instead
GLUC-001,Severe hyperglycemia requires endocrinology consultation,GLU,15.2,13.9,critical,Postpone elective surgery, consult endocrinology for glucose management plan
```

## FAQ

### Q1: The system shows "No contraindication conflicts found" - does this mean surgery is safe?

**A**: Not necessarily. "No contraindication conflicts found" only means the patient's test results did not trigger any contraindication conditions in the system's built-in rules. The system cannot replace professional medical judgment. The following situations may cause false negatives:

- Patient's abnormal conditions are not covered by existing rules
- Test results are in the "gray zone" (near threshold values)
- Combination of multiple mild abnormalities may pose risks but single rules cannot detect
- Text conclusions (such as ECG, chest X-ray) have diverse descriptions and may be missed

**Recommendation**: Even if the system indicates safety, doctors should still conduct comprehensive assessments based on the patient's specific conditions, medical history, and physical examination results.

### Q2: How to add hospital-specific contraindication rules?

**A**: Edit the `data/contraindication_rules.yaml` file and add new rules following the "Contraindication Rule YAML Writing Guide". Recommendations:

1. First validate the YAML format using the `check-config` command
2. When adding rules, cite reference sources (such as hospital infection control regulations, department consensus, etc.)
3. Regularly review whether rules are consistent with the latest clinical guidelines

### Q3: What input formats are supported for batch analysis?

**A**: Batch analysis supports standard CSV format, one patient per row, with column names as field names. The system automatically recognizes the following common field aliases:
- `Hb` / `Hemoglobin`
- `PLT` / `Platelet`
- `PT` / `Prothrombin time`
- `GLU` / `Blood glucose`
- `Cr` / `Creatinine`
- And more (see `data/field_mappings.csv`)

### Q4: How is the risk level calculated?

**A**: Based on CP-SAT solver results, the system calculates risk levels using the following rules:

| Risk Level | Conditions |
|------------|------------|
| GREEN (Safe) | No critical rule violations, and warning rule violations ≤ 2 |
| YELLOW (Warning) | No critical rule violations, but warning rule violations > 2 |
| RED (Danger) | Any 1 or more critical rule violations |

### Q5: What does it mean when CP-SAT solver shows INFEASIBLE?

**A**: INFEASIBLE means there is no solution under the given constraints. This typically occurs when:
- There are logical conflicts between rules (same patient's conditions simultaneously satisfy contradictory rules)
- Input data contains extreme values that cannot satisfy any rules

If you encounter this situation, please check whether there are logical conflicts in the rules in `data/contraindication_rules.yaml`.

### Q6: How to handle text field recognition (such as ECG conclusions)?

**A**: The system uses simple keyword matching for text recognition. Recommendations:
- Use standardized terminology when filling ECG/chest X-ray conclusion fields
- Keywords such as "acute myocardial infarction," "pulmonary edema," "lung infection" can be accurately recognized
- Pay attention to distinguishing between "old myocardial infarction" and "acute myocardial infarction" (the system will exclude old descriptions)
- If more precise text analysis is needed, an NLP model can be integrated in future extensions

## Project Structure

```
preop-safety-csp/
├── .gitignore
├── README.md
├── requirements.txt
├── buymeacoffee.png          # Donation image
├── app.py                    # Streamlit Web application entry point
├── run_cli.py                # CLI runner script
├── src/
│   ├── __init__.py
│   ├── config.py             # Configuration and path constants
│   ├── exceptions.py         # Custom exception classes
│   ├── field_mapping.py      # Field mapping module
│   ├── models.py             # Data models
│   ├── knowledge_base.py     # Contraindication knowledge base loader
│   ├── cpsat_variables.py    # CP-SAT variable definitions
│   ├── cpsat_constraints.py  # CP-SAT constraint builder
│   ├── cpsat_solver.py       # CP-SAT solver engine
│   ├── report_generator.py   # Analysis report generator
│   ├── engine.py             # Main analysis engine
│   └── cli.py                # CLI module
├── data/
│   ├── contraindication_rules.yaml  # Contraindication rules
│   ├── field_mappings.csv           # Field mapping examples
│   └── sample_patients.csv          # Sample patient data
└── tests/
    ├── __init__.py
    ├── test_field_mapping.py
    ├── test_knowledge_base.py
    ├── test_cpsat_solver.py
    ├── test_engine.py
    └── test_report_generator.py
```

## Development Guide

### Running Tests

```bash
pytest tests/ -v
```

### Code Standards

```bash
ruff check src/
```

## Disclaimer

This tool is for reference only and cannot replace professional medical judgment. The final surgical decision should be made by qualified anesthesiologists and surgeons based on the patient's specific conditions.
