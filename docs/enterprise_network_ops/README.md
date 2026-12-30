# Enterprise Network Operations & Automation Lab

Status: In Progress

This lab models a small enterprise network for network operations, troubleshooting, security, monitoring, and automation practice. It is designed as a job-oriented portfolio project: each stage is configured, verified, fault-tested, and documented.

## Topology

- R-ISP: simulated Internet / service provider edge
- R1: enterprise edge router
- D1/D2: distribution-layer Layer 3 switches with HSRP and STP redundancy
- A1/A2: access-layer switches with dual uplinks
- PC1: USERS VLAN endpoint (VPCS)
- PC2: GUEST VLAN endpoint (VPCS)
- SRV1: Ubuntu Server 24.04 LTS for DHCP, DNS, Syslog, SNMP, Python, and Ansible

See [topology.md](topology.md) for node and link details and [ip-plan.md](ip-plan.md) for the frozen VLAN/IP plan v1.

See [learning-log.md](learning-log.md) for each session plan, task purpose/motivation, expected skills, and completed outcomes.

## Planned stages

1. Topology, VLAN, and IP design
2. VLANs, trunking, STP, and EtherChannel
3. Inter-VLAN routing and HSRP
4. OSPF and Internet edge routing
5. NAT, ACLs, DHCP, DNS, and IPv6
6. SSH/AAA and Layer 2 security
7. Syslog, SNMP, and packet capture
8. Fault injection and NOC-style troubleshooting
9. Python/Ansible backup, health checks, and compliance checks
10. Physical Cisco 2911/3560 and Tailscale integration
11. Final documentation and interview walkthrough
