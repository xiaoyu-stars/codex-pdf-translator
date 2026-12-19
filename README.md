# Codex PDF Translator

[English](README.en.md) · [下载安装包](https://github.com/xiaoyu-stars/codex-pdf-translator/releases/latest) · [使用说明](使用说明.md) · [运行示例](examples/README.md) · [更新记录](CHANGELOG.md)

[![Tests](https://github.com/xiaoyu-stars/codex-pdf-translator/actions/workflows/ci.yml/badge.svg)](https://github.com/xiaoyu-stars/codex-pdf-translator/actions/workflows/ci.yml)
[![Release](https://img.shields.io/github/v/release/xiaoyu-stars/codex-pdf-translator)](https://github.com/xiaoyu-stars/codex-pdf-translator/releases/latest)
[![License AGPL-3.0-only](https://img.shields.io/badge/license-AGPL--3.0--only-blue)](LICENSE)

在 Codex 里附上英文论文，得到**中文译本**和**左原文、右中文的逐页对照 PDF**。Codex 翻译文本，[BabelDOC](https://github.com/funstory-ai/BabelDOC) 解析与回填版面，本地排版脚本保护图表、公式和表格。改行距时可以沿用审定的译文。

> 用 $babeldoc-pdf-translate 把这篇论文翻译成简体中文，保留原图和公式，按默认版式交付两份 PDF。

[![自制气温观测简报的中英对照页，左侧英文原稿，右侧中文精排版](docs/assets/preview.png)](docs/assets/preview.png)

*示例使用模拟观测数据。点击图片可看大图，或打开[英文原稿](examples/field-notes/source.pdf)。本例有 20 个不同文本片段，公式、折线图和表格在 144 dpi 下均通过像素比对。其他文档需要单独检查。*

## 选用哪种版式

| 需求 | 交给 Codex 的指令 | 结果 |
| --- | --- | --- |
| 舒适阅读中文论文 | 按默认版式翻译全文 | 中文侧 A4，宋体和 Arial，正文 9.5 磅，1.5 倍行距，单栏或双栏 |
| 保留原始纸张尺寸和文字位置 | 用原位模式翻译，保留原纸张尺寸 | BabelDOC 在原位置回填，局部字号与行距随内容调整 |
| 只翻译部分页面 | 只译第 2 至 5 页，其余保留原文 | 原位模式，可要求单语、并排或原译文交替页 |
| 只调排版 | 复用审定稿，改成 1.6 倍行距，另存一版 | 复用原件、底稿和版式稿，重新预检并导出 |

精排会移动文本框，为中文留出空间。默认翻译图注，保留原图内文字、公式和参考文献条目。跨栏表格、长公式、旋转页面等需要结合预览校正。仅含图片的扫描件应先在副本上做 OCR。

## 安装

已在 Windows 和 Python 3.12 上验证完整流程。安装器需要 Python 3.11 或更高版本。准备好 Codex 和 [uv](https://docs.astral.sh/uv/)，精排还需要本机可用的宋体与 Arial。

1. 下载 [Release](https://github.com/xiaoyu-stars/codex-pdf-translator/releases/latest) 中的 `codex-pdf-translator-v*.zip`，解压并进入包含 `install.py` 的目录。也可以用 Git 获取仓库。

   ```powershell
   git clone https://github.com/xiaoyu-stars/codex-pdf-translator.git
   cd codex-pdf-translator
   ```

2. 在 PowerShell 中预检、安装并初始化排版环境。首次准备会下载 BabelDOC 0.8.2、版面模型及字体等资源。

   ```powershell
   python install.py --check
   python install.py
   $scripts = "skills/babeldoc-pdf-translate/scripts"
   python "$scripts/translate.py" setup
   python "$scripts/press.py" doctor
   ```

3. 新开 Codex 对话，附上 PDF，使用顶部的指令。如果当前环境支持子 Agent，也可以说“请让 pdf_translator 把这篇论文翻译成中文，并检查每页的公式和图表”。

安装器读取 `CODEX_HOME`，默认使用 `~/.codex`。只安装一份 Agent 配置和七个 Skill 文件（含许可证），不改全局 `config.toml`。预检不会写文件。安装器遇到无法识别的同名文件会停止，更新已知旧版时先备份。详见[配置、升级和卸载](使用说明.md)。

## 先用示例试跑

在项目根目录执行下列命令。示例使用仓库内的译文和已校对版式，不需要调用模型翻译。请为每次运行选择新的输出目录。

```powershell
python examples/render_demo.py --out work/field-notes
```

打开 `work/field-notes/result/` 中的 `中文译本.pdf`、`中英对照版.pdf` 和 `qa.json`。参见[示例说明](examples/README.md)了解如何核对保护区域和替换术语表。

## 工作方式

| 组件 | 职责 |
| --- | --- |
| [pdf_translator](agents/pdf_translator.toml) | 可选的 Codex 子 Agent，负责从收件到版面复核和交付 |
| [babeldoc-pdf-translate](skills/babeldoc-pdf-translate/SKILL.md) | 主对话和 Agent 共用的翻译、修订、精排流程 |
| [translate.py](skills/babeldoc-pdf-translate/scripts/translate.py) | 提取段落、校验占位符和数字、分批续译、回填 PDF |
| [press.py](skills/babeldoc-pdf-translate/scripts/press.py) 和 [press_text.py](skills/babeldoc-pdf-translate/scripts/press_text.py) | 排版、区域保护、跨栏断行、书签、预检和渲染比对 |

[开发与命令行流程](docs/workflow.md) · [版式稿字段](skills/babeldoc-pdf-translate/references/press.md) · [参与开发](CONTRIBUTING.md) · [安全反馈](SECURITY.md)

## 隐私和依赖

翻译使用当前 Codex 会话的服务与用量，无需另配翻译 API 密钥。原文片段会进入会话。处理保密文档前请确认允许这样使用。任务目录包含原文、译文、路径和页面预览，请勿公开上传。

项目依赖 [BabelDOC](https://github.com/funstory-ai/BabelDOC)、[PyMuPDF](https://github.com/pymupdf/PyMuPDF) 和本地字体。仓库不分发独立字体文件、模型、凭据或第三方论文。各依赖和字体遵循各自的许可。

## 开源许可

除另有说明外，本项目的原创代码、Agent 配置、Skill、文档和自制示例采用 [GNU Affero 通用公共许可证第 3 版](LICENSE)（`AGPL-3.0-only`，仅限第 3 版）。

- **使用和修改**　允许个人、科研及商业使用。按许可证要求保留声明、标明修改，并在分发时履行相应的源码提供义务。
- **网络服务**　如果修改本程序并允许用户通过网络与修改版交互，应向这些用户显著提供免费获取该版本对应源码的途径。详见[第 13 条](https://www.gnu.org/licenses/agpl-3.0.html#section13)。
- **论文和译文**　使用本工具不会自动改变输入文档及普通译文的授权，也不要求公开这些文档。请另行确认所处理内容和字体的使用权限。

[BabelDOC 0.8.2](https://pypi.org/project/BabelDOC/0.8.2/) 标注为 AGPL-3.0。[PyMuPDF](https://pymupdf.readthedocs.io/en/latest/about.html#license-and-copyright) 提供 AGPL 和商业授权选项。本项目的许可只覆盖本项目有权授权的内容。
