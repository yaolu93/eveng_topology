# EVE-NG Topology & Lab Config Sync

本仓库用于自动版本管理 EVE-NG 实验拓扑（`.unl`）以及每次实验修改后的设备配置与连线记录。

## 目录结构

```text
.
├── labs/                   # 原始 EVE-NG 拓扑文件（含嵌入的设备配置，可直接恢复）
│   └── ccna_01.unl
├── configs/                # 自动解码提取的可读配置与拓扑文档（方便 Git Diff 查看修改）
│   └── ccna_01/
│       ├── TOPOLOGY.md     # 节点清单与接口连线关系
│       ├── 01_R1.cfg       # R1 明文配置
│       └── 02_SW1.cfg      # SW1 明文配置
└── scripts/
    ├── sync_eveng.py       # 一键导出运行配置 + 同步 + 提交 + 推送 GitHub
    └── restore_eveng.py    # 一键将仓库中的拓扑恢复到 /opt/unetlab/labs/
```

## 日常使用（记录每一次实验修改）

在设备里敲完配置并 `wr` 保存后，在虚拟机终端任意目录执行：

```bash
# 带提交说明一键同步（推荐，方便以后按实验主题回溯）
eveng-sync "ccna_01: 配置 R1 与 SW1 VLAN 间路由"

# 不写说明则自动生成包含变更实验/设备名的提交信息
eveng-sync
```

`eveng-sync` 会自动完成以下动作：
1. 检测正在运行的节点，调用 EVE-NG 原生 `unl_wrapper -a export` 将设备当前 `running-config` 导出到 `.unl`；
2. 保持 `/opt/unetlab/labs/*.unl` 的 `www-data` 权限不变；
3. 同步所有 `.unl` 到 `labs/`；
4. 解码提取每台设备的明文配置（`configs/<实验名>/<ID>_<设备名>.cfg`）和拓扑连线表（`TOPOLOGY.md`）；
5. 自动 `git commit` 并 `git push` 到 GitHub。

### 常用可选参数

```bash
# 仅同步已导出的 .unl，不重新登录运行中设备抓配置
eveng-sync --no-export "仅调整拓扑连线"

# 仅本地提交，暂不推送到 GitHub
eveng-sync --no-push "实验草稿"
```

## 回滚与恢复实验

```bash
# 1. 查看历史提交记录
cd /root/fromGithub/eveng_topology && git log --oneline

# 2. 查看某次实验具体修改了哪几行路由器/交换机配置
git show <commit-id> -- configs/

# 3. 恢复指定拓扑到 EVE-NG（加上 --enable-startup 可自动开启节点的启动配置开关）
eveng-restore ccna_01 --enable-startup

# 4. 恢复全部拓扑
eveng-restore --all --enable-startup
```

> **提示**：如果原 EVE-NG 里该节点已经有旧的本地运行盘，恢复后需在 EVE-NG 网页中先右键该节点点击 **Wipe**，再启动才会加载 `.unl` 里保存的 `Startup-config`。
