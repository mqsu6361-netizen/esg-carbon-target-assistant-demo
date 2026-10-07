# 公开演示版部署说明

## 公开版的安全边界

- 入口文件是 `public_demo_app.py`，不是 `app.py`。
- 公开版使用独立的 `公开演示数据/` 目录，启动时只写入虚构的制造业测试资料。
- 公开版关闭资料上传、资料取消、企业档案编辑、项目新建与项目切换，避免不同访客的数据在共享环境中混合或留存。
- 上传上限已配置为 10MB；虽然公开版关闭上传，限制仍保留，便于未来改造成受控账号版。
- 访问使用 OIDC 登录。未配置部署 Secrets 时，公开入口会停止运行而不会降级为无保护访问。

## Streamlit Community Cloud 部署步骤

1. 在 GitHub 新建一个**仅包含本项目代码**的仓库。不要提交 `生成文件/`、`基础所需文件/`、`所有文件/` 或任何真实资料。
2. 上传代码后，在 Streamlit Community Cloud 创建应用：
   - Repository：你的 GitHub 仓库
   - Main file path：`public_demo_app.py`
   - Python version：3.12
3. 在 Google Cloud Console 创建 OAuth Web Client，并把以下地址填入 Authorized redirect URIs：
   `https://你的应用域名.streamlit.app/oauth2callback`
4. 在 Streamlit Community Cloud 的 App settings → Secrets 中填写 `.streamlit/secrets.example.toml` 的真实值。
5. 部署后，先用虚构示例检查登录、数据中心、问答、报告预览和 Word 下载，再分享链接。

## 公开作品集页面建议

- 页面标题中写明“公开演示，仅含虚构数据”。
- 在简历中说明：支持“资料读取—人工确认—披露完整度—证据问答—Word 报告预览”。
- 不要将真实企业报告、能源台账、核算底稿、个人信息或企业账号上传至公开版。
