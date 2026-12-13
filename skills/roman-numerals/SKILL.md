---
name: roman-numerals
description: Use when the number is written in Roman numerals, e.g. XLII.
---

# Roman numerals

1. `text_to_number` cannot read Roman numerals, so convert it yourself: I = 1, V = 5, X = 10, L = 50, C = 100, D = 500, M = 1000. When a smaller numeral comes before a larger one, subtract it (IV = 4, XL = 40).
2. Look at the last digit of the result.
3. If it is 0, 2, 4, 6 or 8, answer True. Otherwise answer False.
