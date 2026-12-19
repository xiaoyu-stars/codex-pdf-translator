# 更新记录

## [v0.1.1](https://github.com/xiaoyu-stars/codex-pdf-translator/releases/tag/v0.1.1) · 2026-12-19

- 明确项目采用 [AGPL-3.0-only](LICENSE)。仓库、发布包及单独安装的 Skill 均附许可证全文。
- 为 Agent、Skill 和 Python 脚本添加许可标识，在中英文说明中解释使用范围、网络服务和译文的授权边界。
- 安装器支持从 v0.1.0 升级并备份被替换的原始文件。新增安装后许可证一致性检查。翻译和排版逻辑保持不变。

## [v0.1.0](https://github.com/xiaoyu-stars/codex-pdf-translator/releases/tag/v0.1.0) · 2026-12-18

首个公开打包版本。

- 提供 `pdf_translator` Agent 和可直接在 Codex 对话中调用的 `$babeldoc-pdf-translate` Skill。
- 使用 BabelDOC 0.8.2 提取和回填文本，支持术语表、指定页、分批续译、译文修订和原位对照输出。
- 新增中文阅读版式，采用 A4、宋体和 Arial，默认正文 9.5 磅、行距 14.25 磅。支持图表保护、预检、书签及成品预览。
- 提供只读预检、旧版备份、同名冲突保护和跨平台换行符兼容处理。
- 提供自制双栏示例、命令行复现步骤、自动化测试和校验文件。

### 已知限制

精排依赖本地字体。仅含图像的页面需要先做 OCR。复杂版面需要核对阅读顺序和保护区域，自动检查无法判断专业译文的准确性。完整排版流程已在 Windows 验证。
