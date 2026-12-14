# NM-013 results

Parameters were chosen on the NM-013 tuning set (best F1, then fewest false merges) and then applied once to the frozen NM-011 set. NM-011 numbers are the ones to compare.

## Frozen NM-011 evaluation

| Model | Method | Precision | Recall | F1 | False merge pairs | False split pairs | Events merged | Events split | Stable ID mismatches | Match s |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| jina-v3 | persistent (production 0.82) | 0.950 | 0.528 | 0.679 | 1 | 17 | 1 | 13 | 1 | 0.111 |
| jina-v3 | persistent (tuned) | 0.756 | 0.861 | 0.805 | 10 | 5 | 3 | 3 | 3 | 0.103 |
| jina-v3 | hdbscan (tuned) | 0.900 | 1.000 | 0.947 | 4 | 0 | 1 | 0 | 1 | 0.002 |
| jina-v3 | contextual (tuned) | 0.824 | 0.778 | 0.800 | 6 | 8 | 2 | 6 | 2 | 0.004 |
| qwen3-0.6b | persistent (tuned) | 0.852 | 0.639 | 0.730 | 4 | 13 | 1 | 9 | 1 | 0.108 |
| qwen3-0.6b | hdbscan (tuned) | 0.900 | 1.000 | 0.947 | 4 | 0 | 1 | 0 | 1 | 0.002 |
| qwen3-0.6b | contextual (tuned) | 0.692 | 0.750 | 0.720 | 12 | 9 | 3 | 4 | 3 | 0.004 |
| bge-m3 | persistent (tuned) | 1.000 | 0.083 | 0.154 | 0 | 33 | 0 | 23 | 0 | 0.105 |
| bge-m3 | hdbscan (tuned) | 0.900 | 1.000 | 0.947 | 4 | 0 | 1 | 0 | 1 | 0.002 |
| bge-m3 | contextual (tuned) | 0.660 | 0.861 | 0.747 | 16 | 5 | 4 | 4 | 4 | 0.004 |

## Tuning set (used for selection)

| Model | Method | Setting | Precision | Recall | F1 | False merge pairs | False split pairs |
| --- | --- | --- | --- | --- | --- | --- | --- |
| jina-v3 | persistent (production 0.82) | threshold 0.82 | 0.562 | 0.429 | 0.486 | 14 | 24 |
| jina-v3 | persistent (tuned) | threshold 0.74 | 0.628 | 0.643 | 0.635 | 16 | 15 |
| jina-v3 | hdbscan (tuned) | min_samples 1, epsilon 0.0, method eom, window_hours 72 | 0.689 | 1.000 | 0.816 | 19 | 0 |
| jina-v3 | contextual (tuned) | floor 0.889, accept 0.909, context 0.30, type conflict +0.05, follow-up after 336 h | 0.902 | 0.881 | 0.892 | 4 | 5 |
| qwen3-0.6b | persistent (tuned) | threshold 0.7 | 0.688 | 0.524 | 0.595 | 10 | 20 |
| qwen3-0.6b | hdbscan (tuned) | min_samples 1, epsilon 0.0, method leaf, window_hours 336 | 1.000 | 1.000 | 1.000 | 0 | 0 |
| qwen3-0.6b | contextual (tuned) | floor 0.740, accept 0.840, context 0.20, type conflict +0.05, follow-up after 36 h | 0.822 | 0.881 | 0.851 | 8 | 5 |
| bge-m3 | persistent (tuned) | threshold 0.7 | 1.000 | 0.024 | 0.046 | 0 | 41 |
| bge-m3 | hdbscan (tuned) | min_samples 1, epsilon 0.0, method leaf, window_hours 72 | 0.764 | 1.000 | 0.866 | 13 | 0 |
| bge-m3 | contextual (tuned) | floor 0.624, accept 0.664, context 0.30, type conflict +0.00, follow-up after 36 h | 0.895 | 0.809 | 0.850 | 4 | 8 |

## Embedding cost

| Model | Device | fp16 | Load s | Load peak RSS MiB | NM-011 embed s | Embed peak RSS MiB | GPU peak MiB | Throughput texts/s | Final batch |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| jina-v3 | cpu | False | 11.332 | 4010.1 | 18.2 | 5079.2 | n/a | 3.0 | 8 |
| qwen3-0.6b | cpu | False | 19.452 | 3992.0 | 13.147 | 3053.8 | n/a | 4.3 | 8 |
| bge-m3 | cpu | False | 18.756 | 1744.4 | 8.871 | 3392.9 | n/a | 7.6 | 8 |

## NM-011 errors per configuration

- **jina-v3 · persistent (production 0.82)**: split E01, E02, E04, E05, E07, E08, E12, E16, E20, E21, E22, E24, E25. Merged: E21+E22.
- **jina-v3 · persistent (tuned)**: split E01, E04, E20. Merged: E03+E04, E21+E22, E23+E24.
- **jina-v3 · hdbscan (tuned)**: split none. Merged: E21+E22.
- **jina-v3 · contextual (tuned)**: split E04, E08, E09, E12, E17, E25. Merged: E03+E04, E21+E22.
- **qwen3-0.6b · persistent (tuned)**: split E01, E02, E13, E14, E15, E20, E21, E22, E25. Merged: E07+E08.
- **qwen3-0.6b · hdbscan (tuned)**: split none. Merged: E07+E08.
- **qwen3-0.6b · contextual (tuned)**: split E01, E17, E20, E25. Merged: E21+E22, E07+E08, E23+E24.
- **bge-m3 · persistent (tuned)**: split E01, E02, E04, E05, E06, E07, E08, E09, E10, E12, E13, E14, E15, E16, E17, E18, E19, E20, E21, E22, E23, E24, E25. Merged: none.
- **bge-m3 · hdbscan (tuned)**: split none. Merged: E21+E22.
- **bge-m3 · contextual (tuned)**: split E09, E12, E15, E17. Merged: E03+E04, E21+E22, E07+E08, E23+E24.
