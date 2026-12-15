# NM-013 results

Parameters were chosen on the NM-013 tuning set (best F1, then fewest false merges) and then applied once to the frozen NM-011 set. NM-011 numbers are the ones to compare.

## Frozen NM-011 evaluation

| Model | Method | Precision | Recall | F1 | False merge pairs | False split pairs | Events merged | Events split | Stable ID mismatches | Match s |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| jina-v3 | persistent (production 0.82) | 0.950 | 0.528 | 0.679 | 1 | 17 | 1 | 13 | 1 | 0.145 |
| jina-v3 | persistent (tuned) | 0.756 | 0.861 | 0.805 | 10 | 5 | 3 | 3 | 3 | 0.152 |
| jina-v3 | hdbscan (tuned) | 0.900 | 1.000 | 0.947 | 4 | 0 | 1 | 0 | 1 | 0.003 |
| jina-v3 | contextual (tuned) | 0.682 | 0.833 | 0.750 | 14 | 6 | 4 | 4 | 4 | 0.005 |
| jina-v3 | hybrid (tuned) | 0.879 | 0.806 | 0.841 | 4 | 7 | 2 | 6 | 2 | 0.058 |
| qwen3-0.6b | persistent (tuned) | 0.852 | 0.639 | 0.730 | 4 | 13 | 1 | 9 | 1 | 0.133 |
| qwen3-0.6b | hdbscan (tuned) | 0.900 | 1.000 | 0.947 | 4 | 0 | 1 | 0 | 1 | 0.002 |
| qwen3-0.6b | contextual (tuned) | 0.714 | 0.694 | 0.704 | 10 | 11 | 3 | 6 | 3 | 0.005 |
| qwen3-0.6b | hybrid (tuned) | 0.838 | 0.861 | 0.849 | 6 | 5 | 2 | 4 | 2 | 0.069 |
| bge-m3 | persistent (tuned) | 1.000 | 0.083 | 0.154 | 0 | 33 | 0 | 23 | 0 | 0.135 |
| bge-m3 | hdbscan (tuned) | 0.900 | 1.000 | 0.947 | 4 | 0 | 1 | 0 | 1 | 0.002 |
| bge-m3 | contextual (tuned) | 0.674 | 0.806 | 0.734 | 14 | 7 | 4 | 5 | 4 | 0.005 |
| bge-m3 | hybrid (tuned) | 0.886 | 0.861 | 0.873 | 4 | 5 | 2 | 4 | 2 | 0.07 |

## Tuning set (used for selection)

| Model | Method | Setting | Precision | Recall | F1 | False merge pairs | False split pairs | Look-alike merge pairs | Events over 72 h |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| jina-v3 | persistent (production 0.82) | threshold 0.82 | 0.588 | 0.435 | 0.500 | 14 | 26 | 0 | 1 |
| jina-v3 | persistent (tuned) | threshold 0.76 | 0.652 | 0.652 | 0.652 | 16 | 16 | 0 | 1 |
| jina-v3 | hdbscan (tuned) | min_samples 1, epsilon 0.0, method eom, window_hours 72 | 0.708 | 1.000 | 0.829 | 19 | 0 | 0 | 0 |
| jina-v3 | contextual (tuned) | floor 0.846, accept 0.916, context 0.30, type conflict +0.05, follow-up after 336 h | 1.000 | 0.870 | 0.930 | 0 | 6 | 0 | 0 |
| jina-v3 | hybrid (tuned) | pairs proposals at 0.880, strong 0.920, span 72 h, context 0.20, guard attach on | 0.954 | 0.891 | 0.921 | 2 | 5 | 0 | 0 |
| qwen3-0.6b | persistent (tuned) | threshold 0.7 | 0.706 | 0.522 | 0.600 | 10 | 22 | 0 | 1 |
| qwen3-0.6b | hdbscan (tuned) | min_samples 1, epsilon 0.0, method leaf, window_hours 336 | 1.000 | 1.000 | 1.000 | 0 | 0 | 0 | 0 |
| qwen3-0.6b | contextual (tuned) | floor 0.775, accept 0.845, context 0.20, type conflict +0.05, follow-up after 36 h | 0.837 | 0.891 | 0.863 | 8 | 5 | 0 | 2 |
| qwen3-0.6b | hybrid (tuned) | hdbscan proposals at 0.711, strong 0.791, span 72 h, context 0.20, guard attach on | 0.957 | 0.978 | 0.968 | 2 | 1 | 0 | 0 |
| bge-m3 | persistent (tuned) | threshold 0.7 | 1.000 | 0.022 | 0.043 | 0 | 45 | 0 | 0 |
| bge-m3 | hdbscan (tuned) | min_samples 1, epsilon 0.0, method leaf, window_hours 72 | 0.780 | 1.000 | 0.876 | 13 | 0 | 0 | 0 |
| bge-m3 | contextual (tuned) | floor 0.605, accept 0.705, context 0.20, type conflict +0.00, follow-up after 36 h | 0.867 | 0.848 | 0.857 | 6 | 7 | 0 | 2 |
| bge-m3 | hybrid (tuned) | hdbscan proposals at 0.603, strong 0.643, span 72 h, context 0.20, guard attach on | 0.955 | 0.913 | 0.933 | 2 | 4 | 0 | 0 |

## Embedding cost

| Model | Device | fp16 | Load s | Load peak RSS MiB | NM-011 embed s | Embed peak RSS MiB | GPU peak MiB | Throughput texts/s | Final batch |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| jina-v3 | cpu | False | 12.366 | 4130.7 | 20.253 | 5141.7 | n/a | 2.8 | 8 |
| qwen3-0.6b | cpu | False | 27.312 | 3924.3 | 14.425 | 3058.3 | n/a | 3.9 | 8 |
| bge-m3 | cpu | False | 63.699 | 1948.4 | 8.942 | 3676.6 | n/a | 6.7 | 8 |

## NM-011 errors per configuration

- **jina-v3 · persistent (production 0.82)**: split E01, E02, E04, E05, E07, E08, E12, E16, E20, E21, E22, E24, E25. Merged: E21+E22.
- **jina-v3 · persistent (tuned)**: split E01, E04, E20. Merged: E03+E04, E21+E22, E23+E24.
- **jina-v3 · hdbscan (tuned)**: split none. Merged: E21+E22.
- **jina-v3 · contextual (tuned)**: split E04, E09, E17, E25. Merged: E03+E04, E21+E22, E07+E08, E23+E24.
- **jina-v3 · hybrid (tuned)**: split E04, E08, E10, E12, E22, E25. Merged: E03+E04, E21+E22.
- **qwen3-0.6b · persistent (tuned)**: split E01, E02, E13, E14, E15, E20, E21, E22, E25. Merged: E07+E08.
- **qwen3-0.6b · hdbscan (tuned)**: split none. Merged: E07+E08.
- **qwen3-0.6b · contextual (tuned)**: split E01, E15, E17, E20, E21, E25. Merged: E21+E22, E07+E08, E23+E24.
- **qwen3-0.6b · hybrid (tuned)**: split E10, E20, E22, E25. Merged: E21+E22, E23+E24.
- **bge-m3 · persistent (tuned)**: split E01, E02, E04, E05, E06, E07, E08, E09, E10, E12, E13, E14, E15, E16, E17, E18, E19, E20, E21, E22, E23, E24, E25. Merged: none.
- **bge-m3 · hdbscan (tuned)**: split none. Merged: E21+E22.
- **bge-m3 · contextual (tuned)**: split E05, E09, E17, E21, E25. Merged: E03+E04, E21+E22, E07+E08, E23+E24.
- **bge-m3 · hybrid (tuned)**: split E04, E09, E10, E22. Merged: E03+E04, E21+E22.
