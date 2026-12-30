# Topology v1

## Nodes

| Node | Role | Image/template | CPU | RAM | Interfaces |
|---|---|---|---:|---:|---:|
| R-ISP | Simulated ISP | Cisco vIOS | 1 | 1024 MB | 4 |
| R1 | Enterprise edge router | Cisco vIOS | 1 | 1024 MB | 4 |
| D1 | Distribution switch, HSRP active / STP root | Cisco vIOS-L2 | 1 | 1024 MB | 8 |
| D2 | Distribution switch, HSRP standby / STP secondary root | Cisco vIOS-L2 | 1 | 1024 MB | 8 |
| A1 | Access switch | Cisco vIOS-L2 | 1 | 1024 MB | 8 |
| A2 | Access switch | Cisco vIOS-L2 | 1 | 1024 MB | 8 |
| PC1 | USERS endpoint | VPCS | - | - | 1 |
| PC2 | GUEST endpoint | VPCS | - | - | 1 |
| SRV1 | Linux services and automation node | Ubuntu Server 24.04 LTS | 2 | 2048 MB | 2 |

## Links

| Link | Purpose |
|---|---|
| R-ISP Gi0/0 <-> R1 Gi0/0 | Simulated Internet edge |
| R1 Gi0/1 <-> D1 Gi0/0 | Routed distribution uplink |
| R1 Gi0/2 <-> D2 Gi0/0 | Routed distribution uplink |
| D1 Gi0/1 <-> D2 Gi0/1 | Distribution trunk / EtherChannel member |
| D1 Gi0/2 <-> D2 Gi0/2 | Distribution trunk / EtherChannel member |
| A1 Gi0/0 <-> D1 Gi0/3 | Access uplink |
| A1 Gi0/1 <-> D2 Gi0/3 | Access uplink |
| A2 Gi0/0 <-> D1 Gi1/0 | Access uplink |
| A2 Gi0/1 <-> D2 Gi1/0 | Access uplink |
| PC1 eth0 <-> A1 Gi0/2 | USERS access port |
| PC2 eth0 <-> A2 Gi0/2 | GUEST access port |
| SRV1 e0 <-> A2 Gi0/3 | SERVERS access port |
| SRV1 e1 | Reserved for management/automation expansion |
