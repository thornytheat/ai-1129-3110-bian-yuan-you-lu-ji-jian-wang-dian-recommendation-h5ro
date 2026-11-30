# 业务模块与边界测试

领域 `AI/ML` · 子方向 `搜索与推荐`。

## 功能模块

| 编号 | 业务子包 | 职责 | 核心文件 | 测试 |
|---|---|---|---|---|
| M1 | dispatch_request | 寄件中转单约束与归一化 | `src/parcelpath/dispatch_request/parsing.py` | `tests/test_dispatch_request.py` |
| M2 | road_schedule | 按查询时间重建版本与隔离脏行 | `src/parcelpath/road_schedule/mapping.py` | `tests/test_road_schedule.py` |
| M3 | route_neighbors | 关键词和业务结构多路检索 | `src/parcelpath/route_neighbors/matching.py` | `tests/test_route_neighbors.py` |
| M4 | acceptance_window | 业务硬约束与裁决理由 | `src/parcelpath/acceptance_window/rules.py` | `tests/test_acceptance_window.py` |
| M5 | dispatch_value | 业务价值重排和结果摘要 | `src/parcelpath/dispatch_value/scoring.py` | `tests/test_dispatch_value.py` |
| M6 | waybill_review | 批内守恒、基线对比与结果复核 | `src/parcelpath/waybill_review/metrics.py` | `tests/test_waybill_review.py` |
| M7 | dispatch_value/clarification | 未确认件类重量的补问决策与补答重算 | `src/parcelpath/dispatch_value/clarification.py` | `tests/test_clarification.py` |

## 风险与验证

| 编号 | 业务风险 | 处理位置 | 测试 |
|---|---|---|---|
| TRAP-45 | 全角、组合字符使查询证据偏移 | `src/parcelpath/dispatch_request/parsing.py` | `tests/test_dispatch_request.py::test_original_offsets` |
| TRAP-42 | 未来版本污染索引 | `src/parcelpath/route_neighbors/matching.py` | `tests/test_route_neighbors.py::test_session_uses_historical_index` |
| TRAP-25 | 同一版本冲突时任取一条 | `src/parcelpath/road_schedule/mapping.py` | `tests/test_road_schedule.py::test_conflicting_revisions_are_isolated` |
| TRAP-23 | 生效窗口端点双算 | `src/parcelpath/road_schedule/mapping.py` | `tests/test_road_schedule.py::test_exact_effective_end_belongs_to_next_window` |
| TRAP-50 | 把关键词与业务原始得分直接相加 | `src/parcelpath/route_neighbors/matching.py` | `tests/test_route_neighbors.py::test_rank_fusion_is_scale_invariant` |
| TRAP-43 | 无正例单据评估除零 | `src/parcelpath/waybill_review/metrics.py` | `tests/test_waybill_review.py::test_empty_truth_kept_as_separate_slice` |
| TRAP-53 | 回放顺序改变单据得分 | `src/parcelpath/waybill_review/metrics.py` | `tests/test_waybill_review.py::test_batch_does_not_change_short_request` |
| TRAP-61 | 拆开件类与重量后交叉重组，拼出单上没有的组合 | `src/parcelpath/dispatch_request/parsing.py` | `tests/test_clarification.py::test_recombined_pairs_never_enter_screening` |
| TRAP-62 | 只接住部分组合的网点仍被当作直接推荐 | `src/parcelpath/flow.py` | `tests/test_clarification.py::test_candidates_covering_only_some_pairs_never_count_as_direct` |
| TRAP-63 | 补答沿用旧结果或借用别的单据 | `src/parcelpath/dispatch_request/service.py` | `tests/test_clarification.py::test_stale_clarification_id_cannot_reuse_another_order` |
