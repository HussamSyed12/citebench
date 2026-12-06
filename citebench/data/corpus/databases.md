# Database recovery guide

Restore deleted orders by creating a new database from the most recent snapshot and replaying archived write-ahead logs up to just before the mistake. Verify row counts and checksums on the isolated restore before copying back the affected records.

Standby replicas serve read-only reporting. Measure replica lag against the primary before promoting a standby. Primary failover may drop any transactions not yet acknowledged by the standby.
