# 工作室助手的执行能力（第 100 批）

> 用户的诉求：助手不能只会"说"，要真的能装插件、配路径、起 ComfyUI、查端口；
> 基础 Agent 该有的能力都要有，再加上工作室自己的手和脚，方便把配置类工作直接丢给它。

## 一、它现在能做什么

| 能力 | 工具 | 说明 |
|---|---|---|
| 跑命令 | `run_command` | Windows 默认 cmd，可切 PowerShell / bash；带 cwd、超时、退出码、输出头尾 |
| 跑脚本 | `run_python` | 默认项目 `.venv`；也可指定别的解释器（如秋叶 ComfyUI 的 python） |
| 装包 | `pip_install` | 默认装进项目 venv；可传 `index_url` 走国内镜像；`upgrade` 可选 |
| 起常驻服务 | `start_process` | ComfyUI、dev server；返回进程 id + 日志；先等几秒看有没有秒退 |
| 看进程/日志/停服务 | `list_processes` / `process_output` / `stop_process` | 停的时候连子进程一起收（`taskkill /T`） |
| 查端口 | `check_port` | 8188 通不通、8000 是谁在听 |
| 看环境 | `sysinfo` | 系统 / CPU / Python / 项目解释器 / 显卡 / git / node / 磁盘 / ComfyUI 指针 |
| 开浏览器 | `open_url` | 用系统默认浏览器打开 <http://127.0.0.1:8188> |
| 调接口 | `http_request` | 验本地服务、查 API；GET 直接跑，写操作要先问 |
| 看时间 | `get_time` | 日期 / 时间 / 星期，写文章引时间前核准 |

配套的读文件、写文件、看图、看文档、抓网页、搜资料、截图、公众号体检、排版/渲染/入库，
仍在原来的工具组里，没有变。

## 二、权限：三档，落在 `data/agent_perm.json` 的 `exec`

| 档位 | 行为 |
|---|---|
| `off`（界面显示「禁止执行」） | 不执行任何命令 |
| `ask`（默认，界面显示「逐条确认」） | 只读命令直接执行；安装依赖 / 写文件 / 启停服务 / 非 GET 请求 → 先取得用户同意 |
| `auto`（界面显示「自动执行」） | 直接执行；危险命令仍然强制拦截 |

设置入口：**设置 → 工作室助手 → 命令执行**。

### 「逐条确认」是怎么问的

1. 工具返回 `need_confirm`，不执行；
2. 助手用 `answer` 说明：要跑什么、为什么、会改什么、怎么撤回；
3. 用户下一轮明确回复"同意 / 可以 / 安装 / 确认执行"；
4. 这一轮 `approved=true`，执行类工具自动带 `confirm=true`，直接做，不再问第二遍。

同一轮里模型**不能**自己补 `confirm=true`：只要本轮出现过 `need_confirm`，
后续同命令的 `confirm=true` 会被拦下（`_pending_confirm`），必须等用户下一轮开口。

## 三、安全底线（任何档位都不放行）

- 格式化磁盘 / 分区 / 擦除空闲区（`format`、`diskpart`、`cipher /w`）
- 关机 / 注销 / 改启动项（`shutdown`、`logoff`、`bcdedit`、`vssadmin delete`）
- 删账户 / 删服务 / 删注册表（`net user /add|/delete`、`sc delete`、`reg delete`）
- 整盘递归删除 / 删根 / 删主目录（`del /f /s /q C:\`、`rm -rf /`、`rm -rf ~`）
- 网上下载直接执行（`curl … | bash`、`iwr … | iex`）、PowerShell 编码命令
- 碰本项目密钥与数据（`.ssh`、`id_rsa`、`agent_perm.json`、`content_studio.db`、
  `data/settings.json`、`.env`）

另外：

- 命令以当前用户身份运行，**不做任何提权**；需要管理员权限（UAC）的操作会直接失败。
- 不在 `Windows/System32`、`Program Files` 里执行。
- 超时会 `taskkill /T` 收掉整棵进程树，不留孤儿。
- `sysinfo` / `check_port` / `get_time` / `list_processes` 有一次任务内的短时缓存（2–60 秒），
  避免模型 A→B→A 反复查同一件事还把结果弄丢。

## 四、环境约定

- `PATH` 前面插项目 `.venv/Scripts` → 模型说 `pip install` / `python` 时默认落项目 venv。
- 跑别的环境（秋叶 ComfyUI 等）必须显式给解释器：
  `run_python(code=..., python=r"E:\ComfyUI-aki\...\python\python.exe")` 或
  `run_command(r"E:\...\python.exe main.py", cwd=r"E:\...\ComfyUI")`。
- `PYTHONIOENCODING=utf-8`、`PYTHONUTF8=1`；输出按 utf-8 → gbk 解码，中文控制台不乱码。
- 完整输出落 `data/agent_workspace/_procs/*.log`；返回给模型的只有头尾（默认 2000 字），
  需要全文让它 `read_file(log)`。
- **长任务**（下载模型、装 torch、编译）用 `start_process` 起后台，再用 `process_output`
  隔一会儿看进度；`run_command` 最长 900 秒，干等会被超时中断。
  `start_process` 在等待期内正常跑完（退出码 0）会返回 `finished=true`，不算失败。

## 五、仍然做不到

- 接管管理员权限（UAC 弹窗必须用户自己点）
- 模拟鼠标键盘去点别的软件界面
- 改系统设置（有意不做）

## 六、怎么验

```bash
.venv/Scripts/python.exe _test_p100.py     # 78 项：分级/权限/超时/服务/环境/缓存/提示词
```

真机跑一次（需要后端 8000）：

```bash
curl -X POST http://127.0.0.1:8000/api/ai/agent-chat \
  -H "Content-Type: application/json" \
  -d '{"goal":"看一下显卡和 Python 版本，以及 8000 端口通不通","effort":"standard"}'
```

观察 `trace` 里应该出现 `sysinfo` / `check_port`，`answer` 里要有具体型号与版本号；
如果它回答"我没有执行能力"，说明提示词或工具注册没生效（先查 `CHAT_SYSTEM` 与 `REGISTRY`）。
