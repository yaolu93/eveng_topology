# Learning Log

This document records each learning session before and after the work:

- the learning plan
- each task and its purpose/motivation
- the expected knowledge and skills
- the actual completed outcome and evidence

## Day 1 - Design and Topology

Status: Completed on 2026-12-30.

### Learning plan and task purposes

| Task | Purpose / motivation | Outcome |
|---|---|---|
| Create a separate `enterprise_network_ops` lab and preserve `ccna_test_01` | Keep the portfolio project clean while retaining a sandbox for experiments and mistakes | New lab created; old sandbox preserved |
| Add R-ISP, R1, D1, D2, A1, A2, PC1, PC2, and SRV1 | Model the main roles in a small enterprise network: ISP edge, enterprise edge, distribution, access, endpoints, and services | All 9 nodes created with verified templates and resources |
| Use VPCS for PC1/PC2 | Provide lightweight endpoints for DHCP, ping, traceroute, VLAN, ACL, and NAT verification without wasting router resources | PC1 and PC2 added as VPCS nodes |
| Install Ubuntu Server 24.04 LTS for SRV1 | Provide a realistic Linux services and automation node for DHCP, DNS, Syslog, SNMP, Python, and Ansible | Official image SHA256-verified, installed, booted, and temporary password changed |
| Connect 12 topology links | Build redundancy into distribution and access layers so STP, HSRP, EtherChannel, and failure testing are meaningful | All links connected and interface mappings verified |
| Freeze VLAN/IP plan v1 | Prevent address and gateway redesign during later stages; make every later configuration traceable to a design | VLANs, subnets, HSRP gateways, management addresses, and point-to-point links documented |
| Start all nodes and run baseline checks | Prove the lab foundation works before configuration begins and separate platform problems from configuration problems | Cisco, VPCS, and Ubuntu consoles verified |
| Commit and push Day 1 documentation | Create portfolio evidence and a recoverable checkpoint | Commit `1e64872` pushed to GitHub |

### Knowledge and skills gained

- How an enterprise topology is divided into edge, distribution, access, endpoint, and server roles
- Why redundancy must be designed into the topology before STP/HSRP configuration
- How VLAN/IP planning supports later routing, security, monitoring, and automation
- How EVE-NG node templates differ: vIOS router, vIOS-L2 switch, VPCS endpoint, and Linux server
- How to verify a lab baseline before changing configuration

## Day 2 - VLAN, Trunk, STP, and EtherChannel

Status: Planned.

### Learning plan and task purposes

| Task | Purpose / motivation | Expected outcome |
|---|---|---|
| Configure hostnames on D1, D2, A1, and A2 | Make prompts, logs, and troubleshooting output unambiguous so commands are not entered on the wrong device | Each switch prompt clearly identifies the device |
| Disable DNS lookup with `no ip domain-lookup` | Prevent IOS from trying to resolve mistyped commands as hostnames, which can freeze the console while DNS times out | Typing mistakes return quickly instead of causing long console delays |
| Enable console logging synchronization | Prevent log messages from interrupting and corrupting the command currently being typed | Console output remains readable during interface and STP events |
| Save configuration after each verified stage | Protect completed work from node restart and create clear recovery checkpoints | Running configuration is copied to startup configuration |
| Create VLANs 10, 20, 30, 40, 50, and 99 on all switches | Segment management, users, voice, servers, guests, and trunk native traffic before assigning ports | Consistent VLAN database across D1, D2, A1, and A2 |
| Configure PC1, PC2, and SRV1 access ports | Place endpoints into their intended security and broadcast domains | PC1 in USERS, PC2 in GUEST, SRV1 in SERVERS |
| Configure PortFast and BPDU Guard concepts on endpoint ports | Allow endpoints to start quickly while protecting the network if a switch is accidentally connected to an access port | Endpoint ports use an appropriate STP edge policy |
| Configure 802.1Q trunks with native VLAN 99 | Carry multiple VLANs between switches while avoiding the insecure/default native VLAN 1 design | Switch uplinks trunk only the required VLANs |
| Restrict trunk allowed VLAN lists | Reduce unnecessary broadcast traffic and limit where each VLAN can travel | Trunks carry only planned VLANs |
| Disable DTP negotiation on trunk ports | Make trunk state deterministic and prevent unwanted dynamic trunk formation | Trunk mode is explicitly configured |
| Set D1 as STP root and D2 as secondary root | Control Layer 2 forwarding paths instead of leaving root election to default MAC addresses | Predictable STP topology aligned with later HSRP design |
| Observe blocked redundant access uplinks | Understand how STP prevents loops while preserving backup paths | Blocked and forwarding ports can be identified and explained |
| Configure D1-D2 EtherChannel | Combine two distribution links for redundancy and bandwidth while keeping one logical trunk | Port-channel is up and carries the required VLANs |
| Verify with show commands | Build evidence-based troubleshooting habits instead of assuming configuration worked | VLAN, trunk, STP, and EtherChannel state recorded |
| Update documentation and GitHub | Preserve configuration intent, verification evidence, and learning outcomes for portfolio and interview use | Day 2 progress and results committed |

### Expected knowledge and skills

- VLAN and broadcast-domain design
- Access port versus trunk port behavior
- 802.1Q tagging and native VLAN purpose
- STP root planning, blocked ports, PortFast, and BPDU Guard
- EtherChannel purpose and basic verification
- Evidence-based Layer 2 troubleshooting with show commands

### Completion criteria

- [ ] D1, D2, A1, and A2 have consistent VLANs 10, 20, 30, 40, 50, and 99
- [ ] PC1 is in VLAN 20, PC2 is in VLAN 50, and SRV1 is in VLAN 40
- [ ] Switch uplinks are trunks with native VLAN 99 and restricted allowed VLANs
- [ ] D1 is STP root and D2 is secondary root
- [ ] D1-D2 EtherChannel is operational
- [ ] Verification output and learning outcome are recorded
