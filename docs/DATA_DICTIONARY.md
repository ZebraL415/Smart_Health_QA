# 数据字典

> 3.1 更新：正式字段以 `database/schema/field_dictionary.md` 和 `database/master/*.csv` 为准。当前运行库为 280 条启用记录、24 个具体来源、280 条证据链、57 类与 360 条关系；新增 `master/query_lexicon.csv` 作为查询表达层。下文关于 100 条和 S001—S003 的内容仅为 v2.7 历史格式。

## query_lexicon.csv

| 字段 | 含义 | 规则 |
|---|---|---|
| concept_id | 映射到的本体概念 | 必须存在于 `concepts.csv` |
| concept_kind | 概念角色 | `issue` 或 `solution` |
| direct_terms | 能直接确认概念的口语和近义表达 | 竖线分隔，必须具有足够语义特异性 |
| body_terms | 部位词 | 用于在分句内识别身体部位 |
| symptom_terms | 症状或状态词 | 与部位、场景和意图共同形成语义框架 |
| clinical_terms | 医疗边界表达 | 触发证据边界或安全导航，不作为诊断结论 |
| status | 是否启用 | 当前运行时只读取 `active` |
| notes | 维护说明 | 记录语义范围和不得直接推断的边界 |

构建脚本生成 `config/query_lexicon.json`。新增问题概念必须具备语义词典行；运行时的自由模糊匹配仅限长度 3—5、编辑距离 1 的受控范围，两个汉字的相似词不自动纠正。

部位词可以同时出现在多个问题概念中：例如“肚子/小肚子”归一为腹部线索，但不能单独区分腹胀与便秘，因此必须进入追问。“内脏”比“腹部”更宽泛，只是领域锨点，不是严格同义词，不能直接导向某条健康建议。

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
