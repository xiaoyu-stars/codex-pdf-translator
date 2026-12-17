# 示例 · 炎热的午后，树冠能降温多少？

[英文原稿](field-notes/source.pdf) · [对照页大图](../docs/assets/preview.png) · [首页](../README.md)

这是一份为演示排版而制作的单页气温简报。全部数值均为模拟数据。左右两栏分别包含公式、折线图和读数表，适合检查图文关系与数字是否完整。

![左侧为原稿，右侧为中文精排版](../docs/assets/preview.png)

## 复现

按照[安装步骤](../README.md#安装)准备引擎和本地字体。在仓库根目录中执行下列命令，脚本会创建新目录。它可独立于 Codex 运行，使用已保存的样例译文，不会向模型发起翻译请求。

```powershell
python examples/render_demo.py --out work/field-notes
```

| 输入 | 用途 |
| --- | --- |
| [source.pdf](field-notes/source.pdf) | 含文字层的英文原稿 |
| [phrases.json](field-notes/phrases.json) | 原文到译文的映射。按文本匹配，不依赖本次解析的片段编号 |
| [glossary.csv](field-notes/glossary.csv) | 两个高频术语的首选译名 |
| [layout.json](field-notes/layout.json) | 针对这份原稿审核过的文本框、译文与三个保护区域。路径和摘要由本次运行生成 |

## 核对预期

- 解析得到 20 个不同文本片段，共出现 22 次。检查 `job/checks.json` 中的错误和提醒。
- 查看 `result/中文译本.pdf` 和 `result/中英对照版.pdf`。第 1 页 14:00 的日照气温应为 33.0 °C，树荫下为 29.0 °C，温差为 4.0 °C。
- 查看 `result/qa.json`。本例应有 1 页、3 个 `pixel_match` 和空的 `review` 列表。三个比对区域是温差公式、折线图和表格。比对使用 144 dpi 渲染，结果只适用于这些区域。
- 对照 `result/review/` 中的两张预览，核对图注、表头和正文顺序。如字体或渲染环境导致差异，保留结果并放大检查。

## 换成自己的论文

给 Codex 提供 PDF 和自备术语表，重新运行[翻译与精排流程](../docs/workflow.md)。这里的译文字典和坐标只适用于示例原件。示例脚本会在原文片段不一致时停止。手工修改 `phrases.json` 只会改变底稿，精排稿中的审定文本需要同步复核。
