# Transaction and channel analysis

For current setup, workspace navigation, filters, detail limits and refresh instructions, start with the [dashboard guide](dashboard-guide.md) and [published metric reference](metric-reference.md). This page retains its dated implementation/evidence context; earlier pending #98-#100 references describe that delivery stage. Current documentation is delivered in draft PR #130; parent #92 remains under owner review.

Issue [#97](https://github.com/Shreyash2942/FraudLens/issues/97) delivers transaction volume, channel/device analysis, branch activity and linked payment-event insights. Start the [local client](connection-guide.md), open `http://127.0.0.1:8501`, select **Transaction and channel analysis**, then **Load transaction dashboard**. Data is synthetic; the existing Docker Hive runtime is reused without warehouse writes, paid resources or new containers.

## Views and interpretation

| View | Grain and purpose |
| --- | --- |
| Transaction volume (Q06) | One `payment_transaction_id`; daily transaction-date counts, recorded status and rail, reversal/cross-border flag counts. Missing dates remain gaps; unknown flags are counted explicitly. Source flags are not new fraud classifications or rates. |
| Channel and device analysis (Q07) | Transaction counts joined through unique channel-event and device identifiers. Channel, operating system, recorded device status/risk band and distinct recorded device IDs support exploration. Profile attributes are recorded context, not proven historical event-time state, device inventory or model accuracy. |
| Recorded branch activity (Q07) | Transaction counts and source-flag counts through channel event -> branch -> region. Branch names and origin regions retain unmatched/no-branch buckets. This is activity, not profitability, financial performance or customer residency. |
| Linked payment-event insights (Q08 context) | Distinct payment instructions linked to selected transactions; recorded payment status, independent payment-event-date volume, high-risk flag and source alert-count rollups. Each instruction contributes once even if several selected transactions reference it. These are neither global executive KPIs nor confirmed fraud counts. |
| Synthetic transaction context | First 100 selected transactions, with minimal synthetic transaction/instruction identifiers, classifications and lookup context. All charts use the entire selected population. No account, card, customer, session or IP fields are exposed by this page. |

The branch option satisfies the issue's **merchant or branch** task. No unverified merchant-identifier join or merchant profitability measure is invented. Merchant category is not assumed to be a merchant key. Financial amounts, currency conversion and dimensional ratios remain gated under #98; counts can span currencies without summing incompatible amounts.

## Filters and independent date clocks

Choose an inclusive **transaction date** range. Optional multiselects apply recorded transaction status, payment rail, channel, device operating system/status/risk band, recorded branch, branch-origin region, reversal flag and cross-border flag. Empty multiselects include all values. Source unknown flags are shown as **Unknown**, distinct from false. All transaction and lookup views use the same filtered population; fresh successful loads reset controls to the new coverage.

Payment panels select distinct instruction IDs referenced by those filtered transactions. They then display the matching Gold payment rows at **payment event dates**. They do not select all payments created during the transaction-date window. Their event-date chart can extend outside that window. A payment with no selected transaction is excluded; a transaction with missing payment context is retained and counted explicitly. No fact-to-fact join multiplies payment measures onto transaction rows. Repeated payment-level risk/alert/case measures from transaction facts are not summed.

Failed refresh clears prior metrics and context. Empty source and no matching filter combination have distinct messages. Neither implies measured zero fraud. Filters execute against the loaded validated data, not user-supplied SQL. There is no universal cross-page region, batch or currency filter.

## Source routes and limits

| Source | Key, role and accepted maximum |
| --- | --- |
| `gold.gold_fact_transactions` | Unique/non-null `payment_transaction_id`; transaction population, 10,000 rows. |
| `gold.gold_dim_channel` | Unique `channel_event_id`, **not** `channel_code`; 10,000 lookup rows. |
| `gold.gold_dim_device` | Unique `device_id`; operating-system/status/risk-band context only, 10,000 rows. |
| `gold.gold_dim_branch` | Unique `branch_id`; branch name and region route, 1,000 rows. |
| `gold.gold_dim_region` | Unique `region_id`; origin-region label, 1,000 rows. |
| `gold.gold_fact_payment_events` | Unique/non-null `payment_instruction_id`; independent payment population, 10,000 rows. |

Fixed read templates request one extra sentinel row; overflow or malformed row shapes fail explicitly instead of silently truncating. Each lookup is a validated many-to-one left merge and must preserve transaction row/key counts. Null/unmapped references remain visible. Region comes only from the channel branch, with no fallback to customer residency or fraud-operations ownership. Device profiles and branch lookups are not claimed to be event-time histories.

The device model is optional for the original connection inspector, but a dependency of this dashboard. Its addition does not redefine the ten original required connection models. Raw session/IP/device-fingerprint and account/customer/card details are excluded from the reviewed registry selection. The inherited deadlines, session cleanup and sanitized errors remain in force. Hive NONE is local username-only transport, not production authentication or warehouse-enforced read-only RBAC.

## Validation and operational boundaries

```text
python -m analytics.validate_transactions --report .ci-artifacts/issue97-transactions.json
python -m pytest tests/analytics -q
```

The live validator independently queries transaction/payment row, distinct-key and null-key counts; checks complete bounded reads and lookup preservation; compares raw status/rail category counts; and validates one-day, channel/device, branch-origin and reversal-filter populations. Linked payment totals are reconciled against raw source payment rows selected by distinct instruction IDs. Offline tests separately exercise repeated transactions per payment, missing payment context, differing date clocks, duplicate lookup/payment keys, malformed inputs, read bounds, filtered/empty states and failed-refresh cleanup.

The December 3 source qualification covers 1,400 transactions and 1,400 payment rows; 1,400 channel events, 220 device profiles, 16 branches and four regions. All transaction counts survive the joins, including **1,184 transactions without a recorded branch**. The full population has 44 true reversal flags, 1,157 true cross-border flags, 115 linked high-risk payment flags and a payment-level source alert total of 70. These are recorded source counts, not financial or fraud-incidence conclusions.

See the [sanitized delivery evidence](evidence/issue-97-transactions-dashboard.json) for actual filter outcomes, source fingerprints and desktop/mobile checks. Screenshots remain local under ignored `.ci-artifacts/`; reports publish aggregate counts only. Load/build metadata does not establish current-source pipeline freshness. No existing fact/dimension is rebuilt, and no full upstream or all-dashboard reconciliation is certified. #98, #99 and #100 remain open for broader reconciliation, usability/performance and final handoff.

Four task commits cover volume (`5f55a15`), channel/device (`f6a7d4e`), branch activity (`386c678`) and payment insights/qualification in the containing fourth commit. Hosted CI is warehouse-free and separately validates the final pushed source; local Hive/browser evidence is not inferred from passing CI.

## Published metric qualification (#98)

See the [KPI alignment contract and evidence](kpi-alignment.md) for the current published-slice qualification and explicit blocked-feature decisions. Earlier #98 gate references in this document describe the pre-qualification scope. Financial/outcome/duration/event-time/freshness features remain unavailable until new governed contracts and evidence exist; their absence is not a completed production capability. The [usability guide](usability-performance.md) and [dashboard guide](dashboard-guide.md) provide the subsequent review and documentation.

## Current usability review (#99)

The [usability and performance guide](usability-performance.md) supersedes earlier pending #99 references for the supported local slice. Named tabs, clearer headline coverage, page-local population controls and measured browser/load behavior are qualified there. Existing monetary/outcome/freshness publication limits remain; the [dashboard guide](dashboard-guide.md) provides the completed #100 usage documentation.
