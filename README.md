# EVE-NG Topology & Lab Config Sync

本仓库用于自动版本管理 EVE-NG 实验拓扑（`.unl`）以及每次实验修改后的设备配置与连线记录。

## 目录结构

```text
.
├── labs/                   # 原始 EVE-NG 拓扑文件（含嵌入的设备配置，可直接恢复）
│   └── ccna_test_01.unl
├── configs/                # 自动解码提取的可读配置与拓扑文档（方便 Git Diff 查看修改）
│   └── ccna_test_01/
│       ├── TOPOLOGY.md     # 节点清单与接口连线关系
│       ├── 01_R1.cfg       # R1 明文配置（已过滤易变时间戳噪音）
│       └── 02_SW1.cfg      # SW1 明文配置
└── scripts/
    ├── sync_eveng.py       # 一键导出运行配置 + 同步 + 提交 + 推送 GitHub（全局命令 eveng-sync）
    └── restore_eveng.py    # 一键将当前或任意历史提交的拓扑恢复到 EVE-NG（全局命令 eveng-restore）
```

## 日常使用（记录每一次实验修改）

在路由器/交换机里改完配置并执行 `wr` 保存后，在虚拟机终端任意目录执行：

```bash
# 推荐：写一句本次实验改了什么，方便以后回溯
eveng-sync "ccna_test_01: 配置 VLAN 10/20 与单臂路由"

# 不写说明则自动根据变更的实验和设备生成提交信息
eveng-sync
```

`eveng-sync` 会自动完成：
1. 检测正在运行的节点，调用 EVE-NG 原生 `unl_wrapper -a export` 将设备当前 `running-config` 导出到 `.unl`（并保持 `www-data` 权限）；
2. **导出失败保护**：如果某台运行中的节点抓取失败（例如设了自定义 console/enable 密码或尚未跳过初始向导），默认中止提交并报错提示，避免“以为同步了其实漏掉配置”；
3. **无噪音过滤**：自动忽略思科易变的 `! Last configuration change at ...` / `! NVRAM config last updated at ...` 时间戳行，没有实质改动不会产生垃圾提交；
4. 同步 `.unl` 到 `labs/`，并生成可读的 `configs/<实验名>/TOPOLOGY.md` 和明文 `<ID>_<设备名>.cfg`；
5. 自动 `git commit`，推送前如远端有新提交会自动 `git pull --rebase` 再 `git push`。

### 常用参数

```bash
# 预览本次实验到底改了哪几行配置（不修改仓库、不提交、不推送）
eveng-sync --dry-run

# 已在 EVE-NG 网页手动点过 "Export all CFGs" 时，跳过脚本抓取直接同步
eveng-sync --no-export "手动导出后同步"

# 仅本地提交，暂不推送到 GitHub
eveng-sync --no-push "实验草稿"

# 明知部分节点导出失败但仍要强制提交
eveng-sync --force "强制同步"
```

## 查看历史 & 恢复任意版本实验

```bash
# 1. 查看历史提交记录
git -C /root/fromGithub/eveng_topology log --oneline

# 2. 查看某次实验具体修改了哪几行路由器/交换机配置
git -C /root/fromGithub/eveng_topology show <commit-id> -- configs/

# 3. 列出当前可恢复的拓扑（也可加 --commit <hash> 查看某次历史提交里有哪些拓扑）
eveng-restore

# 4. 恢复当前最新版本的拓扑回 EVE-NG（先在网页停止该实验的节点）
eveng-restore ccna_test_01 --enable-startup

# 5. 直接从任意历史提交恢复（不改变当前分支）
eveng-restore ccna_01 --commit <commit-id> --enable-startup

# 6. 恢复全部拓扑
eveng-restore --all --enable-startup
```

> **提示**：
> - `eveng-restore` 默认会检测实验是否正在运行，防止覆盖运行中的拓扑；同时会自动修正新建子目录的 `www-data` 权限。
> - 如果该节点之前已有本地运行盘（`/opt/unetlab/tmp/...`），恢复后需在 EVE-NG 网页右键节点点击 **Wipe** 再开机，才会加载 `.unl` 里的 `Startup-config`。
