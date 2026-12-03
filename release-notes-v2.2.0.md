# Content Studio v2.2.0 发布说明

## 升级链路收尾（域 A / 域 B 双域）
- 双域更新检测端点 `/api/check_update` + `/api/check_comfy_update` 已就位（设置页「📦 更新」tab）。
- 占位清单识别：演示清单（example.com / DEMO git_ref）不再谎报「发现新版本」，UI 诚实显示「未配置发布源」。
- 正式发布源常量：`DEFAULT_MANIFEST_URL` / `DEFAULT_COMFY_MANIFEST_URL`，与启动器 `update.ps1` 同口径。
- 清单生成器 `_gen_update_manifest.py`：自动从真实产物读 sha256/size，发布前 `--check` 卡占位地址 / 版本倒退 / 非 SHA 的 git_ref。

## 依赖与构建
- 前端 Tiptap 整族升级到 3.32；删除 4 个零引用依赖（fabric + 3 个 Tiptap v2 扩展），`npm audit` 高危项 20 → 4。
- Python 安全补丁：后端 `certifi` 锁定 `2026.10.23`；内置 ComfyUI 侧 `aiohttp` → `3.14.5`、`urllib3` → `2.8.0`（`av` / `torch` 家族按约定不动）。
- 内置 ComfyUI `requirements` 重跑链新增 torch 家族保护：重跑时剥离 `torch`/`torchvision`/`torchaudio`，不会被普通 `pip install` 误升 CUDA 构建（保护 RTX 5070 的 cu130 环境）。

## 内置 ComfyUI
- 内核保持 `0.39.2`（已联测版本，按「只升策划测试过的版本、不自动追新」策略，未自动跟进上游最新 `0.42.x`）。

## 已知限制（仍记档）
- TOCTOU / DNS rebinding：SSRF 防护在运输层 IP 绑定上仍有残余，与插件侧同级。
- rotateZ 形态的紧贴墨迹框仍用 AABB 近似。
- 升级回滚仅还原被覆盖文件，新增文件不回删。
