# 参与开发

欢迎提交可复现的问题和改进建议。请先阅读[安全说明](SECURITY.md)。不要在公共 Issue、PR、截图或日志里附上真实论文、个人路径、会话、令牌或未授权字体。

## 贡献许可

请仅提交有权按 [AGPL-3.0-only](LICENSE) 授权的内容。引入外部素材时注明来源和许可，保留必要的版权声明。根目录和 Skill 目录内的 `LICENSE` 应保持一致，方便单独安装和分发 Skill。

## 本地检查

Python 3.11 及以上版本可以运行下列检查，无需 API 密钥、模型或桌面字体。测试只在临时目录中安装。

```powershell
python -m compileall -q install.py skills examples tests tools
python -m unittest discover -s tests -v
python tools/package.py --out dist
```

打包器只读取列明的文件，并生成 ZIP 和 `SHA256SUMS.txt`。再次打包需要选择新目录。GitHub Actions 在 Ubuntu 和 Windows 上执行这些基础检查。CI 不执行真实文档翻译。

## 修改排版或翻译逻辑

1. 先用小型自制材料复现。将真实数据、机构名与路径换成虚构内容。优先增加可在标准库环境运行的回归测试。
2. 对解析、字体、图形保护或导出逻辑的修改，在准备好本机字体和引擎后运行[端到端示例](examples/README.md)。核对中文和对照 PDF、公式、图表及 `qa.json`。
3. 如果调整了安装文件，请维护 `install.py` 的明确文件清单。仅允许升级已知旧版，测试安装前冲突、备份和重复安装。打包清单在 `tools/package.py`。
4. 在 PR 中描述输入、预期效果、测试平台、执行过的检查和已知局限。检查暂存区，确保没有私有数据。

## 发布检查

同步版本号和 [CHANGELOG](CHANGELOG.md)，从干净提交打包。在临时配置目录测试解压、预检、安装与重复安装。发布前检查压缩包目录和校验值。安装文件改动时同时验证从上一版升级。
