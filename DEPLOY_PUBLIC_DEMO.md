# 公开演示版部署说明

## 独立网址部署：Render

仓库根目录的 `render.yaml` 会从 `Dockerfile.public` 构建公开演示入口 `public_demo_app.py`。
这不会经过 Streamlit Community Cloud 的登录页。Render 会分配一个 `*.onrender.com` 网址。

1. 在 Render 登录并连接当前 GitHub 仓库 `mqsu6361-netizen/esg-carbon-target-assistant-demo`。
2. 选择 **New → Blueprint**，选此仓库的 `main` 分支，检查服务名称 `esg-carbon-demo`、计划 `free`，然后创建。
3. 等部署状态变为 **Live**，复制服务页显示的 `onrender.com` 地址，用无痕窗口测试「演示资料 → 数据中心 → 自由提问 → 工作台 → 报告生成 → Word/ZIP 下载」。
4. 免费实例闲置后会休眠，首次访问可能需要等待重新启动。无需在 Render 填写任何 Google OAuth 密钥。

部署包由 `.dockerignore` 排除本机资料、密钥及生成文件；公开入口只允许虚构示例。

## 公开版的安全边界

- 入口文件是 `public_demo_app.py`，不是 `app.py`。
- 公开版使用独立的 `公开演示数据/` 目录，启动时只写入虚构的制造业测试资料。
- 公开版关闭资料上传、资料取消、企业档案编辑、项目新建与项目切换，避免不同访客的数据在共享环境中混合或留存。
- 上传上限已配置为 10MB；虽然公开版关闭上传，限制仍保留，便于未来改造成受控账号版。
- 公开演示无需登录，只使用虚构示例；真实资料请使用独立的本地或私有版。
- 报告文字仅在访客会话内暂存，Word 和 ZIP 在独立临时目录中生成后清理。

## Streamlit Community Cloud 部署步骤

1. 在 GitHub 新建一个**仅包含本项目代码**的仓库。不要提交 `生成文件/`、`基础所需文件/`、`所有文件/` 或任何真实资料。
2. 上传代码后，在 Streamlit Community Cloud 创建应用：
   - Repository：你的 GitHub 仓库
   - Main file path：`public_demo_app.py`
   - Python version：3.12
3. 此公开入口不需要 Google OAuth 或部署 Secrets。
4. 确认入口为 `public_demo_app.py`，不要使用本地或企业私有入口。
5. 部署后，先用无痕窗口检查免登录访问、数据中心、问答、报告预览和 Word 下载，再分享链接。

## 公开作品集页面建议

- 页面标题中写明“公开演示，仅含虚构数据”。
- 在简历中说明：支持“资料读取—人工确认—披露完整度—证据问答—Word 报告预览”。
- 不要将真实企业报告、能源台账、核算底稿、个人信息或企业账号上传至公开版。
