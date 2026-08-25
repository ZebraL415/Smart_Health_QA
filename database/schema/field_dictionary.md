# 主数据字段简表

## records.csv

`record_id` 唯一编号；`record_kind` 为 issue/solution；`canonical_title` 与 `answer_summary` 是标题和原子回答；`concept_id`、`body_region_id`、`intent_id`、`scenario_id` 负责语义分层；`boundary_level` 控制 self_care/caution/seek_medical/emergency；`status` 控制 active/retired；`review_status`、复核人和日期披露审核程度；`primary_source_id` 是首要来源。

## keywords.csv

每行一个问法或同义表达。`keyword_type` 区分规范词、别名和自然问法，`priority` 用于排序。完全相同的重复词应去重，不合并语义不同的表达。

## record_sources.csv

`evidence_id` 把记录与来源连接；`locator` 指到页面章节或段落；`support_scope` 说明来源实际支持什么；`directness` 和 `applicability` 披露直接性与适用性；`boundary_note` 记录不可外推内容。

## relations.csv

`subject_id + predicate + object_id` 构成关系。目前运行关系为问题记录 `relieved_by` 方案，以及知识 `has_boundary` 安全边界。`condition` 与 `rationale` 解释成立条件，`evidence_id` 保留依据。

## sources.csv

记录来源标题、发布机构、类型、URL、版本、地区、日期、许可、归档、时效等级、下次复核期限、权威等级和适用边界。来源页面更新时建立新快照或更新版本信息，不能静默覆盖证据语义。

## concepts / boundaries / safety_rules / coverage_targets

- `concepts.csv`：本体类、中文标签、父类和定义。
- `boundaries.csv`：自我照护、谨慎、就医和急症的统一行为边界。
- `safety_rules.csv`：高优先级短语规则，命中后先于普通检索分流。
- `coverage_targets.csv`：按领域、身体部位、场景、意图和风险统计缺口。

完整列名以各 CSV 首行为准；运行格式由 `scripts/build_database.py` 固定生成。
