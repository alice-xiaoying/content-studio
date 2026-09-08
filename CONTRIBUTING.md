# 贡献指南 Contributing

> 中英双语 / Bilingual. Thanks for contributing to Content Studio!

## 我们欢迎什么 / What we welcome

- 🐛 Bug 修复与问题报告（先搜 Issue）/ Bug fixes & reports (please search existing issues first)
- ✨ 新功能（先开 Issue 讨论设计）/ New features (open an Issue first to align on design)
- 📖 文档改进 / Docs improvements（README / docs / comments）
- 🌐 排版/动画模板等素材贡献 / Layout & animation template contributions

## 开发环境 / Dev environment

- Windows 10/11（主平台 / primary）, Python 3.10+, Node.js 18+
- 后端 Backend：FastAPI + SQLite（`backend/`，`uvicorn main:app --port 8000`）
- 前端 Frontend：Vue3 + Vite + Tiptap（`frontend/`，`npm install && npm run dev`）

> AI/image debugging can use a local ComfyUI plugin or any cloud key — contributing code does not require them. / 涉及 AI/生图调试可选用本地 ComfyUI 或云 Key，贡献代码不要求具备。

## 代码规范 / Code style

- Python：PEP8 + docstring；路由放 `backend/routes/`，业务逻辑放 `backend/services/`；
- 前端：组件化；排版积木进组件库；沿用 Naive UI 风格；
- 提交信息 Commit message：`<type>: <subject>`（type: feat/fix/docs/refactor/chore）。

## 提交前检查 / Before committing

- 后端启动无报错；`frontend` 可 `npm run build`；
- 不提交任何真实 API Key / settings.json / 数据库 / 大模型文件（见 .gitignore）；
- 新功能尽量更新 README 功能表或 docs。

## 提交流程 / Workflow

1. Fork 并建分支：`git checkout -b feat/my-feature`
2. 提交并推送
3. 开 Pull Request：描述 改了什么 / 为什么 / 怎么测试
4. 维护者 review 后合入

## 行为准则 / Code of conduct

参与即同意 [行为准则 CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md)。
