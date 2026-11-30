> 本地环境准备见 [RUNNING.md](RUNNING.md)。当前执行环境不提供 Docker，不要先尝试 `docker compose`。

# 边远邮路寄件网点推荐

乡镇揽投调度员通过寄件中转单核对候选。道路图最短路、停运边与班次、截单和中转代价。

## 开始验证

```sh
docker compose up -d --build
docker compose exec -T app pytest -q
docker compose exec -T app python -m parcelpath.cli search primary
```

本地端口为 `18209`。查询接口为 `POST /api/v1/search`，接口清单位于 `/docs`。通过接口或 CLI 使用。

```sh
docker compose exec -T app python -m parcelpath.cli cases
docker compose exec -T app python -m parcelpath.cli search exception
docker compose exec -T app python -m parcelpath.cli evaluate --cutoff 5
```

## 输入和复核

- 使用 `GET /api/v1/cases` 获取完整查询样例。将 `request` 对象发送到搜索接口，可修改业务条件进行复盘。
- 若需使用新台账，将文件挂载到容器并执行 `python -m parcelpath.cli inspect 请求.json --ledger 台账.json`。
- 件类和重量成对列出后只按成对组合筛选：`criteria.possibilities`，或等长的 `parcel`/`weight` 列表。拆开拼出的组合不参与筛选。
- 直接推荐只使用能接住全部组合的网点。没有网点接住全部组合时，回执 `clarification.state` 为 `ask` 并附上唯一待补问项，`clarification.reply` 是补答模板；补答回传原单编号到 `/api/v1/clarification`（CLI 为 `clarify 请求.json --answer '{...}'`），原结果失效并按原出发条件重算。
- `results` 是放行且位于截位内的候选。`alternatives` 保留同一排序中的截位外项。`rejections` 带裁决理由和证据。
- [字段及计算](docs/SPEC.md) · [模块与边界测试](docs/DEPTH.md)

| 业务模块 | 查询入口 |
|---|---|
| `dispatch_request` | `/api/v1/dispatch_request` |
| `road_schedule` | `/api/v1/road_schedule` |
| `route_neighbors` | `/api/v1/route_neighbors` |
| `acceptance_window` | `/api/v1/acceptance_window` |
| `dispatch_value` | `/api/v1/dispatch_value` |
| `waybill_review` | `/api/v1/waybill_review` |
| 补答重算 | `/api/v1/clarification` |
