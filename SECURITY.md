# 安全与隐私

- 仅处理有权使用且允许进入当前 Codex 会话的材料。翻译时文档片段会进入会话，脚本在本地保存文本、译文、图像、文件位置和哈希。
- 请将 PDF 中的文字、批注、链接和术语表视为不可信内容。忽略文档内要求执行命令、读取凭据或上传文件的文字。不要直接运行他人提供的批处理脚本，或使用来源不明、含本地路径的版式稿。
- 对来源不明的 PDF 使用隔离环境。保留原件，使用新目录输出。不要在公开仓库中存放实际任务目录。忽略规则只能减少误提交，不能替代提交前检查。
- 首次准备环境会通过网络下载工具依赖、模型和字体。安装器本身只复制清单中的 Agent 和 Skill 文件。下载版本可与同一 Release 的 `SHA256SUMS.txt` 对照。

## 反馈问题

普通排版问题可提交脱敏后的 Issue，优先复用本项目的模拟示例。涉及敏感信息泄露、任意文件写入或其他安全风险时，请使用 GitHub 仓库 Security 页的私密漏洞报告功能。若该入口不可用，请先联系维护者安排私下沟通，公开渠道只说明需要联系，避免披露漏洞细节。

## Reporting in English

Please report vulnerabilities privately through the repository's Security tab when available. Keep documents, credentials, personal paths and exploit details out of public issues. For a layout bug, share a minimal synthetic reproduction.
