# VLAN and IP Plan v1

Status: Frozen on 2026-12-30.

## VLANs

| VLAN | Name | Subnet | HSRP VIP | D1 SVI | D2 SVI | Purpose |
|---:|---|---|---|---|---|---|
| 10 | MGMT | 10.10.10.0/24 | 10.10.10.1 | 10.10.10.2 | 10.10.10.3 | Device management and SSH |
| 20 | USERS | 10.10.20.0/24 | 10.10.20.1 | 10.10.20.2 | 10.10.20.3 | Office endpoints, PC1 |
| 30 | VOICE | 10.10.30.0/24 | 10.10.30.1 | 10.10.30.2 | 10.10.30.3 | IP phones, reserved |
| 40 | SERVERS | 10.10.40.0/24 | 10.10.40.1 | 10.10.40.2 | 10.10.40.3 | SRV1 and infrastructure services |
| 50 | GUEST | 10.10.50.0/24 | 10.10.50.1 | 10.10.50.2 | 10.10.50.3 | Guest endpoints, PC2 |
| 99 | NATIVE | 10.10.99.0/24 | - | - | - | Trunk native VLAN, no endpoints |

## Point-to-point links

| Link | Subnet | Addresses |
|---|---|---|
| R-ISP <-> R1 | 203.0.113.0/30 | R-ISP .1, R1 .2 |
| R1 <-> D1 | 10.255.1.0/30 | R1 .1, D1 .2 |
| R1 <-> D2 | 10.255.2.0/30 | R1 .1, D2 .2 |

## Management and server addresses

| Device | Address |
|---|---|
| R1 | 10.10.10.11 |
| D1 | 10.10.10.12 |
| D2 | 10.10.10.13 |
| A1 | 10.10.10.14 |
| A2 | 10.10.10.15 |
| SRV1 | 10.10.40.10 |

## Addressing conventions

- `.1`: HSRP virtual gateway
- `.2`: D1 SVI
- `.3`: D2 SVI
- `.10`: important server address
- `.11-.15`: network device management addresses
- `.100-.199`: DHCP dynamic pools where DHCP is enabled
- `10.10.0.0/16`: enterprise internal networks
- `10.255.0.0/16`: infrastructure point-to-point links
- `203.0.113.0/30`: simulated public/ISP link using TEST-NET-3 documentation space
