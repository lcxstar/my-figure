# Real Photo Recipe Skill v5.0

可复用的 6 张原片菜谱步骤图 Skill：保留食材、锅、盘、摆放和原始照片结构，**不使用生成式 AI 重画食物**。输出 3:4 竖版、2 列 × 3 行步骤拼图，统一绿圈编号和底部奶白标签。

## 主要功能

- 以真实锅盘中心为裁剪基准，而不是图片中心；OpenCV 多尺度径向椭圆搜索自动提供外沿候选，支持逐图人工校正。
- 1500×2000 px，步骤标签强制使用 **Noto Sans CJK SC Bold，51px**，编号数字同字族 Bold **49px**；固定绿色、奶白标签和相对位置；无拉伸缩放、轻度自然调色。
- 支持步骤交换、改标题、单张调饱和度，在内存中记录照片 SHA256、裁剪框与自动 QA，诊断报告仅在明确开启时保存。
- **默认只输出最终六联图**，用户无须逐张检查裁剪预览。在内存中自动检查中心偏差、锅沿裁切和标签位置；低置信度自动改用保守构图，在 内存 QA 中记录 `auto_warning`。自动评估不能保证所有照片都完美。

## 快速使用

安装 Python 3.10+、**Noto Sans CJK SC Bold 简体中文粗体** 和 requirements.txt 中的依赖。字体是强制要求，不是推荐：不接受微软雅黑、Noto Sans CJK Regular、Noto Sans CJK JP 或其他默认字体自动替换。把六张原片放入独立 originals/ 文件夹，复制 examples/config.template.json 为自己的 config.json，填写照片路径和步骤文字。运行：

    python -m pip install -r requirements.txt
    python recipe_collage.py --config my_dish/config.json --output my_dish/六联图.png

首次使用**无需人工校准**；程序通过多组锅盘候选和边缘支持度自动选择安全裁剪，完成调色和固定样式后直接输出最终图片。若用户后来发现某格偏移，再定向调整该格的 `subject.center` 与 `radius_fraction`，不用重做其他五格。

## v3.0 字体严格锁定

标准六联图的字体参数固定为：

| 位置 | 字体 | 字重 | 大小 |
|---|---|---|---|
| 六格底部步骤文字 | Noto Sans CJK SC | Bold | 51px |
| 六格左上编号1–6 | Noto Sans CJK SC | Bold | 49px |

- 若使用 `NotoSansCJK-Bold.ttc`，程序通过字体内部元数据自动找到简体中文 SC 字形；标准集合是 **index=2**，绝不会使用默认的日文 JP 字形。
- `font_path` 可指向本机合法安装的字体文件；找不到或字体元数据不匹配，会**直接报错并停止**，绝不会自动替代为微软雅黑、常规体等其他字体。
- 六格字号统一不变，步骤文字太长时需要缩短文案；不会默默缩小字号。生成后内部 QA 保存 font_family、weight、index、path、SHA256 与字号。
- 字体文件**不上传到 GitHub**。跨电脑若要做到完全相同的字形，可在本地 config.json 设置 `required_font_sha256`，强制精确匹配字体文件版本。
- 不论新建、改字、交换图片还是调色，都必须通过同一绘制程序重新渲染最终图片。

本地字体自检（不用上传六张照片）:

```bash
python recipe_collage.py --check-font
# 使用自定义配置时：
python recipe_collage.py --config my_dish/config.json --check-font
```

正常结果应为 `Noto Sans CJK SC`、`Bold`、`font_collection_index=2`（标准 TTC）、`caption_font_px=51`、`number_font_px=49`、`verified=true`。如果没有指定字体，命令将报错而不是替换字体。

## v2.9 全自动终稿模式

默认运行（只生成六联图 PNG）：
```bash
python recipe_collage.py --config my_dish/config.json --output my_dish/六联图.png
```
只向用户展示最终 3:4 六联 PNG，不主动展示六张裁剪预览或 QA 文件。不得通过 AI 生图代替真实原片的裁剪拼接。

- 对每张照片进行多尺度径向对比的椭圆外沿搜索，按原图边缘支持度、圆沿大小、中心偏移评分。
- 裁剪时优先保全锅沿/盘沿、再居中放大，自动避开几何上不可能的“完整圆沿且占画幅95%以上宽度”要求。
- 检测失败时使用真实照片的保守裁剪并记录警告；**不要求用户逐张确认**，也不能声称无误差。
- `--debug` 仅用于技术排错；`--strict` 仅用于主动选择的高级验收，不作为正常出图的步骤。
- 程序内部版本 `3.0-font-locked`；封面图和菜谱文字功能独立不受影响。

## 分享注意

公开版本不包含用户私人菜谱原片、厨房照片、个人文件路径、生成结果或字体文件。照片仍归照片所有者。仓库原有 MIT License 适用。本 Skill 存在于公开仓库 lcxstar/my-figure 的独立目录，可单独复制为新仓库。
## v2.8 写菜谱（默认精简）

输入菜名、食材和实际操作（可加照片），说“写菜谱”或“按照菜谱 Skill 写步骤”，即使用统一文案格式：

```text
准备食材
食材及实际使用的调味料。

步骤
1. 第一步真实操作。
2. 第二步真实操作。
3. 继续按实际过程编号。
```

默认5–7步、每步约20–45字，尽量每步一句，语言稍口语化；完整保留真实顺序、关键火候、时间和食材比例，不推测未明确的调味料和用量。每一步不加四字小标题，**不输出技巧、心得、总结、制作感受及任何额外段落**。真实工序需要更多或更少步骤时不强行凑数；图片六联图与菜谱文字的步骤数量不必完全相同，除非用户要求一一对应。详细触发、修订和证据规范见 [references/recipe-writing.md](references/recipe-writing.md)。此子功能是写作指令，无须安装新 Python 依赖，不影响已有两个图像功能。


## V6.0 制作封面图

默认使用原图像素，不使用生成式 AI。V6 入口 `cover_v6.py` 使用 MobileSAM 分割、原片边缘修正、V5 自适应调色、真实织物和估计接触阴影。模型仅输出蒙版。CPU 可运行，模型权重和真实背景素材存放于授权 Drive，不纳入公开仓库。

复制 `examples/cover.v6.config.template.json`，填写实际原图路径与 SHA256、模型目录、已许可背景文件、输出路径；可提供每张照片独立的归一化检测框 `[xmin,ymin,xmax,ymax]`，不能直接套用其他照片的框。自动定位不可靠时执行者提供该框。模型目录包含上游 MobileSAM 代码和 `mobile_sam.pt`，需 PyTorch、torchvision、timm 及原有依赖。离线依赖和素材须校验哈希。

```bash
python cover_v6.py --config config.json
python cover_qa.py --image cover.png --source original.jpg --subject-mask cover_final_mask.png --grade-report cover_QA.json --init-review
# 实际目视检查后填写 review 文件，再执行：
python cover_qa.py --image cover.png --source original.jpg --subject-mask cover_final_mask.png --grade-report cover_QA.json --review cover_review_template.json --strict
```

默认 1200×1600、无文字、原片保真。视觉验收前结果仅为候选。V5 `cover_photo.py` 仍保留为兼容底层渲染器；六联图和菜谱文字流程不变。
