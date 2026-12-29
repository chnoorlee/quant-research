# Review before hardening

The hypothesis failed in development. No parameter, split, input, cost or economic test will change. Version stability concerns a negative conclusion. Publisher vintages are not independent vendors. Risk allocation reduces volatility in two windows but misses the validation requirement.

Code review found that an extra monthly block after a blank line could be ignored once the expected calendar was collected. Also, an uncaught parsing failure could print an exception with raw content. Freeze the output digest, reject extra monthly data, sanitize CLI errors and independently verify the HAC sandwich and month indexing on artificial data. Replay unchanged publisher hashes.

## Retest

Extra monthly blocks after terminators now fail and the calculation CLI suppresses exceptions that could echo a field. The offline synthetic tests compare the scalar HAC computation with an independently constructed full Bartlett kernel matrix, verify the omitted month by perturbation, check entry and liquidation, and challenge malformed calendars. Twelve tests passed. Both archived inputs matched the pinned digests and replay produced identical results.json bytes (4870ee23d724c6d16f22c28be575156174732f94b25fbdcfc0c05bd55ca1a737).

Important residuals: constant annual drag does not estimate actual internal turnover, market impact, financing or locate costs. Publication lag and revised factor files prevent a real-time reconstruction. Each split restarts, so 111 months of in-split lookback/embargo are intentionally not scored. Neither a historical split nor local git times are external prospective witnesses. No capital or performance acceptance.
