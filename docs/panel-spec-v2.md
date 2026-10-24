# 内容工作室面板 —— 功能规格与实施路线（终版）

## 0. 一句话
**一个面板管所有**：安装流程（含 torch 选择、环境检测、跳过/续装）、运行时端口监测（一键打开）、关闭即停全部服务。底部绿色活动条实时反馈每一步进展。

## 1. 架构一览

```
start.bat ←── 写 install-state.txt (STEP=/PERCENT=)
                    │
panel.ps1 ──▶ 读状态文件 → WinForms GUI
    ├─ [install-mode] 引导安装流程
    │   ├─ Step 0~5 进度推进 + 每步绿色活动条 0→100%
    │   ├─ Step 4 (torch): 弹出单选栏选 CUDA 版本
    │   └─ 支持跳过当前步 / 跳过全部
    │
    ├─ [service-monitor-mode] 启动后常驻
    │   ├─ 后台 runspace 探测 4 个端口 (8s timeout)
    │   ├─ 状态标签 ●运行中 / ○未启动 + 直接打开
    │   └─ 共享表跨 runspace 安全通信
    │
    └─ CloseHandler
        └─ 按 PID 关闭四个端口上的进程 → 全部服务退出
```

### 数据流

| 方向 | 介质 | 说明 |
|------|------|------|
| bat → panel | `install-state.txt` | STEP=N, PERCENT=NN；panel 每 500ms 轮询 |
| panel → bat | `pick-request.txt`, `skip-request.txt` | ASCII，纯键值对 |
| background → UI | `$script:SvcHash` (Synchronized hashtable) | TCP 探测结果，UI 只读不锁 |

## 2. 用户交互详述

### 2.1 安装模式（自动进入，不可手动切换）

| 阶段 | 显示 | 行为 |
|------|------|------|
| Step 0: startup | 标题+「正在启动安装程序…」 | 立即开始清理旧端口 |
| Step 1: cleanup | 「正在清理旧进程」 | kill 8000/8188 占用进程 |
| Step 2: env-check | 「正在检查 Python 运行环境」 | pip 校验 core deps |
| Step 3: core-deps | 「正在安装核心依赖」 | pip install requirements-core |
| **Step 4: torch** | **「正在准备本地 AI 运行库」** | **★ 弹窗选版本** (见 2.2) |
| Step 5: comfy-deps | 「正在安装 AI 扩展依赖」 | ComfyUI + SAM helpers |
| Step 6: backend-start | 「正在启动后端服务」 | uvicorn :8000 隐藏启动 |
| Step 7: plugin-start | 「正在启动可选插件」 | cowagent(9899)/ContentCraft(3001)/ComfyUI(8188) 隐藏启动 |
| Step 8: health-wait | 「等待服务就绪」（最多 25s） | GET http://localhost:8000/api/health 轮询 |
| **Step 9: ready** | **「已经启动完成 — 已进入服务模式」** | ★ 面板自动切换到监测模式 (见 2.3) |

**全局控件**：
- 【跳过这一步】→ 写 `skip-request.txt=current`，下一步生效；pip 下载中被中止
- 【跳过后面全部】→ 写 `skip-request.txt=all`，后续步骤全跳过
- 【环境自检】→ 跑 `env_check.py`，弹结果窗口可复制/修复路径
- 进度记录区：滚动日志 + **底部绿色小条**（见 2.4）

### 2.2 Torch 版本选择（Step 4 特化）

触发条件：start.bat 检测到 DO_AI=1 且已有 AI_PY → 写 `ask-torch.txt`

面板行为：
1. 500ms 轮询发现 `ask-torch.txt` 存在 → **切出服务模式，显示选择栏**
2. 选择栏显示 5 个 RadioButtons + 确认按钮：
   - ☑ 自动检测（推荐）— 读取显卡计算能力匹配
   - ⬜ CUDA cu130 — RTX 50 系列 (5060/5070/5080/5090)
   - ⬜ CUDA cu126 — GTX 900 ~ RTX 40 系列
   - ⬜ CPU 版 — AMD/Intel/无独显
   - ⬜ 跳过本地 AI — 只用云端（可后续重装）
3. 点【确认选择】→ 写 `pick-request.txt=PICK=<key>` → start.bat 读到照装
4. 超时 150 秒无人操作 → start.bat 自行走自动检测
5. start.bat 读完文件后立即删除 `ask-torch.txt` → 面板自动收起选择栏、恢复监测视图
6. 如果用户在选择栏还没选时点了【跳过这一步】→ 同时写 `PICK=skip` → start.bat 立刻跳过不用等

### 2.3 服务模式（Step 9 后自动切换）

界面变化：
- 标题改为「服务已就绪」
- 显示「4 个端口全部已隐藏，这里统一管理」提示
- 端口监控列表实时更新（每 2 秒刷新）

| 端口 | 服务名 | URL | 按钮 |
|------|--------|-----|------|
| 8000 | 后端主程序 | localhost:8000 | 打开 :8000 |
| 9899 | AI 助手 | localhost:9899 | 打开 :9899 |
| 3001 | 内容匠 | localhost:3001 | 打开 :3001 |
| 8188 | ComfyUI | localhost:8188 | 打开 :8188 |

- 绿色状态灯：● 连接成功 / ○ 超时未通
- 【查看日志】→ 用记事本打开 server.log
- 【环境自检】仍可点击（不影响运行）
- 【跳过】按钮停用（不再需要跳过）

### 2.4 底部绿色活动进度条

**规则**：跟随当前 STEP 的 PERCENT 缓动填充。每步之间自然过渡，不跳变。

行为细节：
- Step X 从 Y% 跳到 Z% → 绿条从 Y 缓动到 Z（缓动速度 1.5%/tick）
- 若同一 STEP 持续 >3 秒且百分比不变 → 轻微脉冲动画（告诉用户"还在干活"）
- Final Steps (Step 9/90/99) → 100% 填充不动
- 绿条高度 12px，位于进度记录区底边

## 3. 技术实现

### 3.1 后台端口探测（避免阻塞 UI）

**问题**：WinForms Timer + TcpClient.BeginConnect() 放在 UI 线程 → 端口挂起时阻塞整个窗口。
**解决**：独立 Runspace + Synchronized Hashtable。

```python
# 伪代码
svc_runspace = CreateRunspace(CreateDefault())  # 全新 runspaces 隔离
svc_ps = PowerShell.Create(svc_runspace)
svc_ps.AddScript(probe_loop).AddArgument(shared_hash).BeginInvoke()
# probe_loop: while True: test ports -> write hash -> sleep(2)
# UI timer (500ms): read hash -> update labels via BeginInvoke()
```

关键约束：
- PowerShell 5.1 中 System.Threading.Timer 回调进不了被 ShowDialog 占用的 Runspace
- 所以必须用独立 Runspace 跑探测循环
- 通过 `[hashtable]::Synchronized()` 安全跨 Runspace 读写

### 3.2 关闭面板 = 停止全部服务

FormClosed 事件处理器：
1. 停止 runspace ($SvcPs.Stop()/Dispose())
2. 按端口号查找对应 PID：Get-NetTCPConnection → OwningProcess
3. Stop-Process -Force 逐个杀掉
4. 兜底：netstat -ano 解析 fallback（部分 Windows 无 NetTCPIP cmdlet）

端口黑名单：[8000, 9899, 3001, 8188]

### 3.3 Torch 握手协议

```
start.bat                          panel.ps1
    │                                  │
    ├─ 进入 torch 环节 ──────────────►│ 写 ask-torch.txt ("ASK=torch")
    │     （只在 AI 没预装时）          │
    │                                  │ 发现文件 → 显示选择栏
    │◄── 读 pick-request.txt 执行安装──┤ 点【确认选择】→ 写 PICK=<value>
    │                                  │
    ├─ 超时 150s 后 auto-detect ─────►│ 文件消失 → 收起选择栏
    └─ 完成 torch 安装               │
```

文件约定（均 ASCII 编码）：
- `ask-torch.txt`: `"ASK=torch"` — 请求用户选择
- `pick-request.txt`: `"PICK=130"|"126"|"cpu"|"auto"|"skip"` — 用户选择

## 4. 边界情况 & 防御

| 场景 | 处理方式 |
|------|----------|
| 用户关面板 + 服务还在跑 | 关闭面板时自动杀进程（上面 3.2） |
| 网络断开导致 torch 下载卡死 | 默认 150s 超时；也可中途点【跳过】 |
| 端口被第三方占用 | 探测显示为"○未启动"；打开按钮仍可用但会 404 |
| panel.ps1 意外崩溃 | 不会丢服务（服务由 bat 通过 powershell Start-Process 启动，独立于面板） |
| 两个面板实例 | 允许；各自监听不同的 state 文件副本（不冲突） |
| 重复选错 torch 版本 | 没关系；运行 `start.bat ai` 重选即可 |

## 5. 待办 / 后续迭代

- [ ] 增加"最小化"选项（关不掉的用户场景）
- [ ] 端口探测频率可调（当前固定 2s）
- [ ] 自定义托盘图标 + 双击回唤
- [ ] 多语言 i18n（en/zh-CN）
- [ ] 面板主题切换（dark mode）
- [ ] 导出配置：将当前端口状态保存为 JSON 配置文件
