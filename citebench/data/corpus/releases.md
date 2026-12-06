# Release engineering guide

Before a canary, freeze unrelated configuration changes. Progress from one region to three only if error rate and p95 latency stay within the budgets for twenty minutes. Roll back if either budget is crossed.

Deploy additive database schema changes before readers use the new columns. Backfill in small chunks, measure lock waits, and remove the old columns in a later release after old writers are gone.
