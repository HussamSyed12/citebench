# Cache incident runbook

If inventory cards show yesterday's quantities after a deployment, compare cache keys with the writer's schema version. Bump the namespace only after the publisher is healthy, then invalidate the affected prefix. A full flush creates a cold-start traffic spike.

The edge cache uses a five-minute TTL for catalogue reads. Bypass it with the diagnostic header in staging; production ignores that header. The origin response includes the last database update timestamp.
