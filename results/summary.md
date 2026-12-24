# Results

Aggregate scores only. "Has" columns are completeness (field filled in, where the registry publishes it). "Matches" columns are accuracy against the registry's own answer (RDAP or port 43) fetched in the same window. "common domains" rows use only domains every API ran; "trial slice" rows add APIs whose free plan covers only part of the list.

## Coverage test: WhoisFreaks on the full domain list

| Provider | Scope | n | Answer rate | Cached | Has registrar | Has created | Has nameservers | Matches registrar | Matches created | Matches nameservers | Fresh | p50 ms |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| whoisfreaks | all | 9472 | 99.9% | 0.2% | 99.9% | 99.9% | 99.9% | 99.8% | 100.0% | 99.9% | 94.2% | 955 |
| whoisfreaks | cctld | 4096 | 99.7% | 0.0% | 99.6% | 99.7% | 99.7% | 99.6% | 99.9% | 100.0% | 88.4% | 911 |
| whoisfreaks | legacy_gtld | 1987 | 100.0% | 0.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 99.6% | 1155 |
| whoisfreaks | new_gtld | 2301 | 100.0% | 1.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 99.9% | 99.0% | 852 |
| whoisfreaks | sld | 1088 | 100.0% | 0.0% | 99.9% | 99.9% | 100.0% | 100.0% | 100.0% | 99.9% | 94.6% | 946 |
| whoisfreaks | no free official source | 1129 | 97.2% | 0.6% | 37.1% | 42.3% | 97.0% |  |  |  |  | 894 |

## Head-to-head test: WHOIS/RDAP APIs on the same domains

| Provider | Scope | n | Answer rate | Cached | Has registrar | Has created | Has nameservers | Matches registrar | Matches created | Matches nameservers | Fresh | p50 ms |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| whoisfreaks | all | 422 | 99.3% | 0.2% | 98.5% | 98.5% | 98.5% | 99.5% | 100.0% | 99.8% | 98.3% | 1173 |
| whoisfreaks | cctld | 175 | 98.9% | 0.0% | 96.5% | 96.7% | 97.5% | 98.6% | 100.0% | 100.0% | 96.3% | 1249 |
| whoisfreaks | legacy_gtld | 5 | 100.0% | 0.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 1937 |
| whoisfreaks | new_gtld | 242 | 99.6% | 0.4% | 99.6% | 99.6% | 99.2% | 100.0% | 100.0% | 99.6% | 99.6% | 1136 |
| whoisfreaks | no free official source | 47 | 93.6% | 2.3% | 27.7% | 38.3% | 93.6% |  |  |  |  | 1081 |
| whoisxml | all | 422 | 98.6% |  | 98.2% | 98.0% | 98.8% | 99.7% | 100.0% | 99.8% | 98.3% | 1318 |
| whoisxml | cctld | 175 | 97.7% |  | 96.5% | 96.0% | 98.1% | 99.3% | 100.0% | 99.4% | 96.3% | 1118 |
| whoisxml | legacy_gtld | 5 | 100.0% |  | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 2471 |
| whoisxml | new_gtld | 242 | 99.2% |  | 99.2% | 99.2% | 99.2% | 100.0% | 100.0% | 100.0% | 99.6% | 1669 |
| whoisxml | no free official source | 47 | 14.9% |  | 12.8% | 10.6% | 12.8% |  |  |  |  | 1004 |
| whoisjson | all | 422 | 93.4% |  | 87.6% | 92.7% | 92.9% | 100.0% | 95.1% | 95.0% | 89.0% | 1062 |
| whoisjson | cctld | 175 | 85.1% |  | 70.3% | 82.2% | 83.2% | 100.0% | 88.0% | 89.5% | 87.1% | 1160 |
| whoisjson | legacy_gtld | 5 | 100.0% |  | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 60.0% | 1264 |
| whoisjson | new_gtld | 242 | 99.2% |  | 97.9% | 99.2% | 99.2% | 100.0% | 98.7% | 97.9% | 90.8% | 1037 |
| whoisjson | no free official source | 47 | 83.0% |  | 2.1% | 80.8% | 70.2% |  |  |  |  | 1296 |
| ip2whois | all | 422 | 83.4% |  | 80.7% | 85.9% | 81.5% | 100.0% | 99.7% | 94.9% | 69.0% | 1176 |
| ip2whois | cctld | 175 | 66.9% |  | 55.2% | 71.0% | 61.5% | 100.0% | 99.1% | 82.8% | 73.7% | 1570 |
| ip2whois | legacy_gtld | 5 | 100.0% |  | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 80.0% | 955 |
| ip2whois | new_gtld | 242 | 95.0% |  | 95.8% | 95.0% | 94.6% | 100.0% | 100.0% | 100.0% | 66.4% | 1103 |
| ip2whois | no free official source | 47 | 8.5% |  | 8.5% | 8.5% | 6.4% |  |  |  |  | 2305 |
| whoisfreaks | common domains | 422 | 99.3% | 0.2% | 98.5% | 98.5% | 98.5% | 99.5% | 100.0% | 99.8% | 98.3% | 1173 |
| whoisxml | common domains | 422 | 98.6% |  | 98.2% | 98.0% | 98.8% | 99.7% | 100.0% | 99.8% | 98.3% | 1318 |
| whoisjson | common domains | 422 | 93.4% |  | 87.6% | 92.7% | 92.9% | 100.0% | 95.1% | 95.0% | 89.0% | 1062 |
| ip2whois | common domains | 422 | 83.4% |  | 80.7% | 85.9% | 81.5% | 100.0% | 99.7% | 94.9% | 69.0% | 1176 |
