# Part A results

Aggregate scores only. "Has" columns are completeness (field filled in, where the registry publishes it). "Matches" columns are accuracy against the registry's own answer (RDAP or port 43) fetched in the same window. "common domains" rows use only domains every API ran; "trial slice" rows add APIs whose free plan covers only part of the list.

| Provider | Scope | n | Answer rate | Cached | Has registrar | Has created | Has nameservers | Matches registrar | Matches created | Matches nameservers | Fresh | p50 ms |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| whoisfreaks | all | 9584 | 99.5% | 0.1% | 91.2% | 99.0% | 98.9% | 93.8% | 99.5% | 98.8% | 87.0% | 943 |
| whoisfreaks | cctld | 4208 | 99.1% | 0.0% | 97.3% | 98.3% | 98.0% | 92.6% | 99.1% | 98.5% | 83.7% | 913 |
| whoisfreaks | legacy_gtld | 1987 | 100.0% | 0.0% | 67.5% | 100.0% | 100.0% | 90.4% | 99.6% | 99.3% | 76.2% | 1156 |
| whoisfreaks | new_gtld | 2286 | 99.7% | 0.4% | 99.7% | 99.7% | 99.6% | 99.7% | 100.0% | 99.0% | 99.8% | 815 |
| whoisfreaks | sld | 1103 | 99.7% | 0.0% | 99.4% | 97.7% | 98.5% | 88.3% | 99.9% | 98.6% | 91.7% | 949 |
| whoisfreaks | no free official source | 1129 | 96.7% | 0.5% | 36.0% | 46.2% | 96.5% |  |  |  |  | 902 |
