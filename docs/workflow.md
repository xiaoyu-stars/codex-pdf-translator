# 从论文到成品

[首页](../README.md) · [Skill](../skills/babeldoc-pdf-translate/SKILL.md) · [精排数据格式](../skills/babeldoc-pdf-translate/references/press.md)

Codex 在两次 BabelDOC 解析之间完成翻译。第一次提取文本并将重复片段合并，第二次按原文匹配已确认的译文。如果两次解析的文本或出现次数变化，脚本停止回填。普通使用只需要在对话中附上 PDF。下列命令适合调试或按阶段复核。

## 1. 建立任务

以下操作在仓库根目录运行，假定已完成 `setup`。把 `paper.pdf` 换成获准处理的文件。每个新任务使用一个空目录，续译直接从 `pending` 开始。

```powershell
$t = "skills/babeldoc-pdf-translate/scripts/translate.py"
$p = "skills/babeldoc-pdf-translate/scripts/press.py"
$original = (Resolve-Path "paper.pdf").Path
python $t prepare $original --job work/paper
python $t pending --job work/paper --limit 20
```

`prepare` 可选 `--glossary terms.csv`、`--source-lang en`、`--target-lang zh-CN`、`--pages 1,3-5`、`--alternating`。后两项用于原位输出。保留 `source.json`、`job.json` 和原件，不手改它们。

## 2. 分批翻译和检查

Codex 查看上下文，将当批 `segments` 的编号和译文写为 UTF-8 JSON。下面仅展示文件格式，编号和占位符以实际原文为准。

```json
{
  "s0001": "测量方法",
  "s0002": "当温度达到 {v0} 时，读数上升了 12%。"
}
```

```powershell
python $t add work/part01.json --job work/paper
python $t pending --job work/paper
python $t check --job work/paper
```

重复录入，直到 `remaining` 为 0。修改已保存内容时为 `add` 加 `--revise`。缺段、重复 JSON 键或公式占位符不一致会阻止相应操作。数字、术语和保留原文等提醒要结合 `checks.json` 核对。完整译文保存在 `translations.json`。

## 3. 生成原位稿

```powershell
python $t build --job work/paper --format mono --output work/proof
```

原位模式可改为 `--format both` 或 `--format dual`，检查工作目录的 `qa.json` 和 `preview/`，再核对成品。精排需要与原稿页数、页面尺寸一致的单语底稿。

## 4. 复核精排稿

```powershell
$mono = (Get-ChildItem work/proof -Filter "*.mono.pdf" | Select-Object -First 1).FullName
python $p doctor
python $p draft $original $mono --out work/layout
```

查看 `work/layout/inspect/` 的原文和底稿图。逐页核对 `plan.json` 中的栏顺序、标题、图注与段落。将图表、长公式所在的原稿矩形记为 `clip`，目标矩形记为 `box`。坐标以磅为单位，原点位于页面左上角。对照原文处理每一条 `review` 提醒。参见[字段参考](../skills/babeldoc-pdf-translate/references/press.md)和[示例版式](../examples/field-notes/layout.json)。

```powershell
python $p render work/layout/plan.json --out work/final --check-only
python $p render work/layout/plan.json --out work/final --format both
```

预检遇到溢出会报告页码和框号。预检通过后导出到新目录。查看 `qa.json`、`lines.json` 和 `review/` 的逐页预览。`pixel_match` 表示在可比较的同尺寸、同栅格位置下渲染一致。`visual` 需要目视确认。完整性检查不判断译文语义。

## 5. 重排和调试

复制已审稿，改变顶层 `leading` 或 `body_size`，使用新输出目录重新执行预检和导出。底稿或原件内容变化时重新执行 `draft`。原位稿仍完整保留。

出现 `mismatch.json` 时，检查引擎版本、源文件、页码和被提取的段落。重新准备到新目录，按原文重新核对译文映射。请勿直接修改哈希来强行通过检查。工作目录含文件路径和原文内容，不能作为公开问题附件。
