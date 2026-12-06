# Access control handbook

Issue temporary repository access using an expiry date and the smallest role that permits the task. Removing a team label does not revoke a direct grant; audit both paths before closing the ticket.

Build automation should use narrowly scoped short-lived workload credentials. If a key is accidentally exposed, revoke it promptly, rotate dependent secrets and inspect access logs; removing the commit is not enough.
