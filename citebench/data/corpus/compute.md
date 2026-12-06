# Compute operations guide

A queue worker shutting down should stop taking leases and let the current task commit or expire. Use a drain signal before terminating a pod. Unfinished deliveries become eligible again after the visibility timeout.

Set the autoscaler to observe oldest queued job age alongside CPU. A flood of short jobs can inflate count without justifying more workers; old jobs represent latency the customers can see.
