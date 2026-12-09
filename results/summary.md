# Results

Aggregate scores only. "Has" columns are completeness (field filled in, where the registry publishes it). "Matches" columns are accuracy against the registry's own answer (RDAP or port 43) fetched in the same window. "common domains" rows use only domains every API ran; "trial slice" rows add APIs whose free plan covers only part of the list.

## Coverage test: WhoisFreaks on the full domain list

| Provider | Scope | n | Answer rate | Cached | Has registrar | Has created | Has nameservers | Matches registrar | Matches created | Matches nameservers | Fresh | p50 ms |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| whoisfreaks | all | 9566 | 99.5% | 0.1% | 99.2% | 99.2% | 98.9% | 99.8% | 99.7% | 99.6% | 92.3% | 944 |
| whoisfreaks | cctld | 4209 | 99.1% | 0.0% | 98.4% | 98.3% | 98.0% | 99.5% | 99.2% | 99.7% | 84.3% | 913 |
| whoisfreaks | legacy_gtld | 1987 | 100.0% | 0.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 99.9% | 100.0% | 1156 |
| whoisfreaks | new_gtld | 2286 | 99.7% | 0.4% | 99.7% | 99.7% | 99.6% | 100.0% | 100.0% | 99.0% | 99.8% | 815 |
| whoisfreaks | sld | 1084 | 100.0% | 0.0% | 99.4% | 99.6% | 98.8% | 100.0% | 99.9% | 99.8% | 91.7% | 951 |
| whoisfreaks | no free official source | 1129 | 96.9% | 0.5% | 37.1% | 46.2% | 96.7% |  |  |  |  | 902 |

## Head-to-head test: WHOIS APIs on the same domains

| Provider | Scope | n | Answer rate | Cached | Has registrar | Has created | Has nameservers | Matches registrar | Matches created | Matches nameservers | Fresh | p50 ms |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| whoisfreaks | all | 401 | 99.8% | 0.2% | 98.9% | 98.9% | 98.7% | 99.7% | 100.0% | 99.5% | 91.7% | 1137 |
| whoisfreaks | cctld | 172 | 100.0% | 0.0% | 97.9% | 98.0% | 98.1% | 99.3% | 100.0% | 100.0% | 84.6% | 1146 |
| whoisfreaks | legacy_gtld | 82 | 100.0% | 0.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 97.6% | 100.0% | 1168 |
| whoisfreaks | new_gtld | 103 | 99.0% | 1.0% | 99.0% | 99.0% | 99.0% | 100.0% | 100.0% | 100.0% | 100.0% | 1106 |
| whoisfreaks | sld | 44 | 100.0% | 0.0% | 100.0% | 100.0% | 97.6% | 100.0% | 100.0% | 100.0% | 82.9% | 1089 |
| whoisfreaks | no free official source | 55 | 92.7% | 2.0% | 29.1% | 40.0% | 92.7% |  |  |  |  | 1002 |
| whoisxml | all | 65 | 98.5% |  | 98.4% | 98.3% | 98.4% | 100.0% | 100.0% | 100.0% | 96.8% | 433 |
| whoisxml | cctld | 23 | 95.7% |  | 94.7% | 94.7% | 94.7% | 100.0% | 100.0% | 100.0% | 90.5% | 353 |
| whoisxml | legacy_gtld | 16 | 100.0% |  | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 1381 |
| whoisxml | new_gtld | 20 | 100.0% |  | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 1230 |
| whoisxml | sld | 6 | 100.0% |  | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 433 |
| whoisxml | no free official source | 9 | 22.2% |  | 11.1% | 11.1% | 22.2% |  |  |  |  | 1036 |
| whoisjson | all | 77 | 94.8% |  | 91.7% | 95.8% | 95.9% | 100.0% | 97.1% | 97.1% | 87.7% | 963 |
| whoisjson | cctld | 30 | 86.7% |  | 76.9% | 92.3% | 88.5% | 100.0% | 91.7% | 91.3% | 80.8% | 1116 |
| whoisjson | legacy_gtld | 18 | 100.0% |  | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 922 |
| whoisjson | new_gtld | 22 | 100.0% |  | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 81.8% | 1033 |
| whoisjson | sld | 7 | 100.0% |  | 100.0% | 83.3% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 773 |
| whoisjson | no free official source | 9 | 77.8% |  | 0.0% | 66.7% | 66.7% |  |  |  |  | 1215 |
| ip2whois | all | 402 | 81.1% |  | 76.5% | 84.1% | 77.9% | 99.6% | 98.1% | 93.0% | 63.2% | 1450 |
| ip2whois | cctld | 173 | 65.9% |  | 54.2% | 69.5% | 59.8% | 100.0% | 99.1% | 84.2% | 65.5% | 1747 |
| ip2whois | legacy_gtld | 82 | 100.0% |  | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 56.1% | 1361 |
| ip2whois | new_gtld | 103 | 96.1% |  | 96.0% | 96.1% | 95.2% | 100.0% | 100.0% | 100.0% | 66.3% | 1302 |
| ip2whois | sld | 44 | 70.5% |  | 53.3% | 75.0% | 61.0% | 93.8% | 81.5% | 76.0% | 64.5% | 1721 |
| ip2whois | no free official source | 55 | 10.9% |  | 9.1% | 10.9% | 9.1% |  |  |  |  | 1760 |
| whoisfreaks | common domains | 65 | 100.0% | 0.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 95.3% | 1117 |
| whoisxml | common domains | 65 | 98.5% |  | 98.4% | 98.3% | 98.4% | 100.0% | 100.0% | 100.0% | 96.8% | 433 |
| whoisjson | common domains | 65 | 95.4% |  | 95.1% | 96.7% | 96.7% | 100.0% | 100.0% | 100.0% | 90.3% | 996 |
| ip2whois | common domains | 65 | 92.3% |  | 85.2% | 95.0% | 91.8% | 100.0% | 98.2% | 92.9% | 55.9% | 1424 |
