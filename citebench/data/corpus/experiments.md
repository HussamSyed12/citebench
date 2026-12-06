# Experiment design guide

Assign variants by hashing a stable player identifier. Record the first exposure with the assignment version. Exclude players who never saw the feature from an exposure analysis, but label that separately from intention-to-treat.

A day-seven retention cohort counts users observed on exactly day seven after a first open. Do not include users who cannot yet have reached day seven, even when reports display them as inactive.

Count a buyer only when an Android receipt verifies and the real-currency amount is positive. Virtual coin spending is not a purchase. Deduplicate confirmed transactions by store order identifier.
