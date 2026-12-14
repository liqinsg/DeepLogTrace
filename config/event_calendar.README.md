# config/event_calendar.csv 说明（F3-0 / F3-4）

## 当前状态：无外部事件源，文件仅为字段 schema + 占位示例

`event_calendar.csv` 当前**不含任何真实经济事件**。所有示例行
`status = placeholder_no_source`，`event_name = EXAMPLE_PLACEHOLDER_NOT_REAL_EVENT`，
日期留空；它们只用于固化字段结构，禁止当作交易信号或排期依据。

## 字段 schema

| 字段 | 含义 | 未来取值说明 |
| --- | --- | --- |
| `date` | 事件日期（UTC，`YYYY-MM-DD`） | 接入口径由外部 feed 决定；当前留空 |
| `event_name` | 事件名称（如央行利率决议、CPI、NFP） | 来自 feed 原始标签，本地不改名 |
| `currency_group` | 影响币种组（jpy / eur / gbp / chf / commodity） | 与 `config/instrument_map.csv` 分组一致 |
| `affected_pairs` | 受影响品种（分号分隔，交易侧下划线名） | 与 `trade_symbols` 对齐 |
| `pre_lock_minutes` | 事件前预锁分钟数（不开新仓） | 由 R2 规则表给出建议档 |
| `resume_minutes` | 事件后恢复分钟数（期间降半仓） | 由 R2 规则表给出建议档 |
| `source` | 数据源标识（如 `oanda_v20` / `forexfactory`） | 当前固定 `none_offline` |
| `status` | 行状态：`placeholder_no_source` / `active` / `expired` | 仅 `active` 行可被规则读取 |

## 外部依赖（当前缺口）

1. **OANDA v20 账户与 token**：用于 `v3/instruments/{instrument}/candles` 与日历类接口
   （本仓库当前未配置 `.env`，无 `OANDA_API_KEY` / 账户 ID）。
2. **第三方经济日历 feed**（如 forexfactory 等公开日历）：需要稳定的拉取与更新任务，
   并做时区（UTC）与事件重要级映射。
3. **事件落地管线**：feed → 校验 → 写入本 CSV（仅 `active` 行）→ R2 规则读取。

## 降级方案（无日历期间）

- R2 事件窗口规则**默认休眠、不触发任何下单/平仓动作**；规则口径保留在
  `data/processed/rules/r2_event_downgrade.md`（书面规则手册 + 预留字段）。
- 离线期只保留字段与规则手册，不产生任何模拟交易数字、不编造事件日期与滑点损失。
- 事件源接入并完成 `status=active` 行校验前，`pre_lock_minutes / resume_minutes`
  不参与实盘参数；预留字段 `event_id / window_start / window_end / position_multiplier`
  在规则手册中定义，落表时扩展本 schema。

## 禁止事项

- 不得手工填入真实感日期/事件名冒充已接入数据；
- 不得在无 feed 时输出事件窗口回测胜率、滑点或 P&L 数字；
- R1-L2（M30/H1 高频版）与本文件相互独立，前置条件见 `../processed/rules/r1_l2_feasibility.md`。
