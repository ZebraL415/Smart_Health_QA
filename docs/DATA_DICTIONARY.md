# 数据字典

> 3.0 更新：正式字段以 `database/schema/field_dictionary.md` 和 `database/master/*.csv` 为准。当前运行库为 280 条启用记录、24 个具体来源、280 条证据链、57 类与 360 条关系；下文关于 100 条和 S001—S003 的内容仅为 v2.7 历史格式。

## knowledge.csv

| 字段 | 含义 | 规则 |
|---|---|---|
| record_id | 知识记录 ID | 唯一，当前 K001—K100 |
| keywords | 口语关键词短语 | 分号分隔 |
| answer_summary | 审核后的回答摘要 | 程序不得自由补写医学事实 |
| concept_id | OWL 类 ID | 必须与对应个体 rdf:type 一致 |
| source_id | 来源组 ID | 当前 S001—S003 |
| relieved_by_id | 关联缓解方案记录 | 竖线分隔，可为空 |
| has_boundary | 关联医学边界控制个体 | 竖线分隔，可为空；当前目标为 Seek_Medical |

当前统计：100 条记录；61 条问题记录、39 条方案记录；424 个关键词槽位；6 条记录带医学边界。

## health_ontology.owl

- 36 个类。
- 101 个 NamedIndividual：100 条知识记录和 1 个 `Seek_Medical` 控制个体。
- 110 条 `relieved_by` 关系与 6 条 `has_boundary` 医学边界关系。
- 三个顶级类：`SubHealthIssue`、`ReliefSolution`、`MedicalBoundary`。
- `MedicalBoundary` 与 `has_boundary` 已投入运行；`has_synonym` 仍只有声明，软件继续从 `config/aliases.json` 加载口语别名。

## evaluation_queries.csv

X 组提供的 30 条检索测试问题，保留说明行和中文表头。`scripts/evaluate_retrieval.py` 会跳过说明行，输出 Top-1、任一可见命中、预期 ID 覆盖、边界路由和纯检索耗时。

## 来源配置

`config/sources.json` 将 S001—S003 映射为标题、机构、年份/访问日期和类型。原始数据未提供逐文章 URL，因此 URL 为空并在界面明确标注。

## 一致性规则

启动校验比较 100 条 CSV 知识 ID 与 OWL 非边界个体集合、concept/type、keywords、answer、source、`relieved_by` 和 `has_boundary`；同时校验缓解关系目标属于方案分支、边界关系目标属于 `MedicalBoundary`，所有知识 source_id 必须存在。
