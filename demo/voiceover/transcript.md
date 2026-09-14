# English narration transcript

AI-generated stock voice: Kokoro Heart (American English).

**0:00** Build persistent Iceberg tables from two operational databases, using Trino.

**0:05** Then use OpenMetadata to explore lineage, data quality, and contracts.

**0:10** MySQL stores orders. PostgreSQL stores customer records.

**0:16** Trino joins both sources and writes two Iceberg gold tables to MinIO.

**0:22** OpenMetadata discovers these assets through a single Trino service.

**0:28** The baseline has six orders. Four completed orders contribute four hundred thirty Singapore dollars.

**0:35** Pending and cancelled orders do not contribute to recognized revenue.

**0:43** The enriched orders table is an Iceberg asset, owned by Analytics Producers.

**0:51** Its customer name and country come from PostgreSQL. Email stays out of gold.

**0:59** Retail Gold Revenue groups the two consumption tables for discovery.

**1:06** Its asset list also includes the four quality tests associated with enriched orders.

**1:13** Revenue comes from enriched orders, which joins MySQL orders to PostgreSQL customers.

**1:22** These three dependency edges come from transformation SQL actually executed by Trino.

**1:31** Turn on the column layer to inspect how source fields feed the gold outputs.

**1:41** The amount column is summed to calculate revenue. The order ID feeds the completed count.

**1:51** The profiler reads the Iceberg table through Trino: six rows and seven columns.

**1:57** This is table profiling; infrastructure monitoring is a separate concern.

**2:03** Order IDs must be unique, customer IDs and countries present, and amounts within range.

**2:10** All four checks pass against the baseline gold snapshot.

**2:17** The contract combines seven schema fields, an ownership rule, and four quality tests.

**2:25** Its schema, semantics, and quality components all pass.

**2:33** A native MySQL application write adds order one oh eight for twenty-five Singapore dollars.

**2:40** MySQL now has seven orders. Gold still has six, totaling four hundred thirty Singapore dollars.

**2:47** Refresh reruns the transformations and OpenMetadata workflows. Waiting time is edited out.

**2:55** Gold now has seven orders and four hundred fifty-five dollars in revenue. All tests and the contract pass.

**3:03** Reset, then add order one oh seven: customer nine nine nine, amount minus ten Singapore dollars.

**3:10** The customer does not exist in PostgreSQL. The left join will preserve the defective order.

**3:17** After refresh, country-required and amount-range tests fail. Two other tests still pass.

**3:26** The defect has been published: gold revenue is now four hundred twenty Singapore dollars.

**3:35** Schema and ownership still pass, but the quality expectations fail: two of four tests.

**3:43** This lab detects published bad data. A publication gate is not implemented.

**3:51** Demo resets the synthetic source data and runs the complete pipeline again.

**3:58** The baseline is restored: six orders, four hundred thirty dollars in revenue, and all checks passing.

**4:05** OpenMetadata now shows four successful checks on the recovered gold table.

**4:11** The existing contract also records a new successful validation.

**4:17** Start with lab.py up. Run lab.py demo, then verify the baseline.

**4:23** Explore the data product, follow its lineage, and repeat the source-change scenarios.
