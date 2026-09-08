# 安全说明 Security

> 中英双语 / Bilingual.

## 报告漏洞 / Reporting vulnerabilities

发现安全漏洞（密钥泄露、越权、注入、路径穿越等）请**不要公开 Issue**：

- 用 GitHub **Security Advisory** 私下提交（推荐 / recommended）
- 或邮件联系维护者（见仓库主页）

修复发布后再公开披露。

## 已知安全边界 / Known security boundaries

本项目为**本地优先**工具 / This is a **local-first** tool:

1. **API Key 本地存储 / Local key storage**：Key 存于 `backend/settings.json`（混淆存储），仅本机可读。分享/分发前请删除或净化。
2. **本机回环监听 / Loopback only**：默认服务监听 `127.0.0.1`（8000/9899/3001/8188）。请勿在不可信网络改为对外监听。
3. **内容抓取 / Content fetching**：公众号链接导入会抓取页面与图片用于本地编辑，请遵守目标站点条款与版权。
4. **AI 输出 / AI output**：模型生成内容可能不准确或不当，发布前请人工审核。

## 给使用者 / For users

- 定期备份 `backend/content_studio.db` 与 `backend/data/learned_templates.json`；
- 不要把含真实 Key 的 `settings.json`、`.venv`、日志上传公开仓库（.gitignore 已默认忽略，提交前 `git status` 复核）。
