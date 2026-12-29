# Extended Evidence & Promotion Portfolio — Alex Morgan (Synthetic Demo)

This document holds deeper project context, verified metrics, and technical examples that do not all fit on the default 2-page Master CV. Gemini may cite excerpts from this document when proposing new CV bullets or answering portal application questions.

## Northstar FinTech Ltd — Streaming & Near-Real-Time Fraud Telemetry (2024–2025)
- Designed a Structured Streaming prototype and productionised micro-batch Auto Loader pipeline on Databricks ingesting Kafka payment authorisation events via Event Hubs with 90-second end-to-end latency for the Risk & Fraud operations team.
- Implemented dead-letter quarantine tables and schema evolution policies so malformed upstream JSON payloads never broke downstream Risk alerts.
- Mentored 3 mid-level engineers through code reviews, architecture decision records (ADRs), and a bi-weekly internal Databricks & dbt clinic attended by 25+ analytics engineers.

## Northstar FinTech Ltd — Regulatory & FCA Audit Readiness (2024)
- Co-authored the Data Governance & Lineage Charter covering PII masking via Unity Catalog row/column policies, retention schedules, and immutable audit logs for FCA Consumer Duty reporting.
- Partnered directly with Risk Directors and external auditors to trace 18 regulatory KPIs end-to-end from Bronze ingestion through Silver/Gold dbt models into executive Power BI dashboards.

## Pennine Retail Group — Self-Serve Enablement & Stakeholder Delivery (2021–2023)
- Ran monthly SQL and dimensional modelling workshops for 45 commercial analysts, reducing recurring ad-hoc data requests to the engineering squad by 30%.
- Collaborated with Procurement and Finance leads to replace a 40MB Excel forecasting workbook with an automated Snowflake/Power BI semantic model refreshed daily at 06:00 GMT.

## Infrastructure as Code & Platform Engineering
- Managed Databricks workspaces, Unity Catalog external locations, service principals, and Azure Key Vault secrets using modular Terraform configurations deployed via GitHub Actions with plan/apply approvals.
- Experienced working closely with AWS S3 and Snowflake during a 6-month partner data-sharing integration (Delta Sharing + external S3 buckets), though primary production cloud depth is Microsoft Azure.
