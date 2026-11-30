# 边远邮路寄件网点推荐的输入与排序

核对台账接入或结果异常时阅读。先固定 `as_of` 并运行主样例，再按候选 ID 核对台账条目和复核单。

## 查询单字段

`text` 保存自由检索文本，`as_of` 为必填带时区时间，`top_k` 为 1 至 30。下列字段放入 `criteria`。

| 字段 | 业务含义 | 类型 |
|---|---|---|
| `origin` | 出发点 | `text` |
| `parcel` | 寄件类型 | `text` |
| `ready` | 出发分钟 | `int` |
| `weight` | 克重 | `int` |
| `max_cost` | 预算元 | `int` |
| `closed` | 停运道路 | `tags` |
| `possibilities` | 待确认的成对组合 | `pairs` |
| `answer` | 补答（沿用原单出发条件） | `object` |

件类与重量既可标量给出，也可成对列出。成对列出时用 `possibilities`，每项只含
`parcel` 与 `weight`；也可用 `parcel` 与 `weight` 两个等长列表逐项对应。按位置
成对，不取交叉组合：例如 `parcel=["普邮","大件"]`、`weight=[450,12000]` 只得到
`普邮/450` 与 `大件/12000`，拆开拼出的 `普邮/12000`、`大件/450` 不参与筛选。

## 未确认件类与重量时的推荐与补问

单上件类或重量未确认时仍要给出可执行的网点结果。规则如下：

- **直接推荐**只能使用同时接住每一组所列组合的网点；只接住部分组合的网点转为
  拒绝项，理由为“未覆盖全部单列组合”。能直接推荐时 `clarification.state` 为
  `direct`，`results` 非空。
- **无法直接推荐**（例如没有任何网点接住全部组合）时，本轮必须补问一项：
  `clarification.state` 为 `ask`，`results` 置空，`audit.status` 为“待补答”。
- 每单只问一次，由系统在件类与克重之间挑一个确认项。补问只在能带来更高业务
  价值（淘汰部分组合后首选业务价值上升）时才发问；否则直接推荐。
- **补答**回传原单并对部分组合加以排除。补答须携带原单的 `clarification_id`，
  否则按“不能沿用原单的出发条件”拒绝。排除后原推荐失效重算：`previous_results_valid`
  为 `false`，`recomputed` 为 `true`，出发条件（`origin`、`ready`、`max_cost`、
  `closed`、`as_of`、`top_k`）沿用原单。补答一次后 `state` 为 `answered`，不再发问。

`answer` 可取其一：

| 形态 | 含义 |
|---|---|
| `{"clarification_id","dimension":"parcel","value":...}` | 确认件类，排除其它件类的组合 |
| `{"clarification_id","dimension":"weight","value":...}` | 确认克重，排除其它克重的组合 |
| `{"clarification_id","pair":{"parcel","weight"}}` | 直接给出一对上述组合 |

`ask` 回执带 `clarification.reply`：原单去掉补答后的完整请求体，补上 `dimension`
或 `pair` 即可提交。`answered` 回执给出 `excluded_possibilities`、`remaining_ambiguity`；
补答若仍留下多组组合，本单不再补问，按剩余组合作直接推荐（覆盖全部剩余组合）。

## 台账与有效版本

`sample_data/乡邮交通班次台账.json` 中的记录包含 `id`、`revision`、`published_at`、`effective_from`、`effective_to`、`status`、`title`、`index_text`、`group` 和 `facts`。业务事实字段为 `node`、`routes`、`types`、`cutoff`、`capacity`、`last_mile`、`fee`、`reliability`。

收录条件是快照时点已发布，且落在左闭右开的生效区间。区间内优先取修订号最大、发布时间最新的版本。同一修订和发布时间有冲突、或最新版本业务值不合法时隔离该标识。下架时不退回旧版。

## 召回与裁决

- 查询保留 NFKC 文本与原始字符区间映射。关键词通路与业务信号通路分别求秩，再使用平方根秩加权融合。各通路得分含义不同，合并以同一通路下的候选相对顺序为准。
- 道路图最短路、停运边与班次、截单和中转代价。具体筛选与排序证据见 `rejections[].evidence`、`results[].evidence`；所有失败原因同时保留。
- 纯关键词基线也使用同一套硬约束。批量评估使用人工 0–3 级标签，NDCG、召回和精确率仅对存在正例的单据求平均，无正例单独计数。

## 内置待验场景

- **北岗普通信件** · W-11、W-27、W-13
- **河桥临时停运** · W-27、W-13
- **超重夜件** · 核验无放行候选
- **未确认件类** · `possibilities` 成对列出时只按成对组合筛选，直接推荐须覆盖全部组合
