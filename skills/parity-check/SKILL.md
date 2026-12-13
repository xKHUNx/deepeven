---
name: parity-check
description: Use when asked whether a number is even or odd.
---

# Parity check

1. If the number is written in words (e.g. "thirty million"), call `text_to_number` first.
2. Look at the last digit of the number.
3. If it is 0, 2, 4, 6 or 8, answer True. Otherwise answer False.
