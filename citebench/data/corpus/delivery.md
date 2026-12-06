# Callback delivery reference

Retry callback delivery only for timeouts, rate limits, and transient errors. Apply exponential backoff and jitter, preserve the same delivery identifier, and record abandoned attempts in the dead-letter queue.

Validate a callback by signing the exact request bytes with HMAC SHA-256. Reject timestamps outside the five-minute replay window. Compare the digest in constant time before parsing JSON.

A receipt is successful only after the receiver records the event durably. To tolerate duplicate callbacks, put the delivery identifier under a unique constraint in the receiver's database.
