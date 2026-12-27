# 全局 Alpha 研究台账

- 状态：`NO_LIVE_ALPHA_FOUND`
- 累计非基线试验：42
- 历史幸存者：0
- 可实盘 alpha：0

| 批次 | 试验数 | 开发期预选 | 裁决 | 历史幸存 |
|---|---:|---|---|:---:|
| cost_control_extension_v1 | 5 | monthly_positive_icir | RESEARCH_DIRECTION_ONLY | 否 |
| orthogonal_ohlcv_v2 | 7 | residual_momentum | BATCH_REJECT | 否 |
| cross_asset_etf_v1 | 5 | ensemble_trend_3_6_12 | BATCH_REJECT | 否 |
| sector_rotation_breadth_v1 | 5 | sector_breadth_switch_6_of_9 | BATCH_REJECT | 否 |
| vix_term_structure_timing_v1 | 5 | vix_curve_hysteresis | BATCH_REJECT | 否 |
| cftc_financial_positioning_v1 | 5 | asset_manager_relative_rotation | BATCH_REJECT | 否 |
| cboe_skew_vvix_tailrisk_v1 | 5 | joint_extreme_tail_guard | BATCH_REJECT | 否 |
| fred_curve_credit_macro_v2 | 5 | joint_curve_credit_guard | BATCH_REJECT | 否 |

下一批只能使用真正独立的数据机制；不得依据验证/确认段倒选，也不得继续在相同样本搜索 OHLCV 窗口。
