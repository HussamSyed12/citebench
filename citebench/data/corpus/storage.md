# Object storage runbook

Uploads to the evidence bucket must have a manifest entry listing the byte length and SHA-256 hash. Compare both before replacing an object. An ETag is not necessarily the file digest after multipart upload.

The lifecycle rule retains exports for thirty days and keeps backups for ninety. Mark legal-hold objects explicitly before shortening any policy; a dry run identifies keys that would be removed.
