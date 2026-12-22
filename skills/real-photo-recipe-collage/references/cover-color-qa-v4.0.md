# V5.0 自适应原片封面执行规范

## 1. 原片与场景
真实原图与经目视确认的蒙版是唯一食物来源。每张图独立确认真实轮廓，优先使用与 EXIF 转正后原片同尺寸的 alpha_file；auto_plate 只是白盘椭圆候选，置信度默认 .72。严禁重绘食材、盘碗、改变份量、相对位置和透视，低置信度不得猜测或套用旧坐标。只移除主体外手和背景；遮挡盘沿无法无损保留时停止交付。
默认 1200×1600 PNG（或严格 3:4 等比）、无文字、居中，目标宽度92%，左右各3%–6%，上下优先≥4%。完整盘碗优先，不拉伸、不裁断。优先有许可且无食物餐具的真实浅灰米色淡绿植物纹布料（background.mode=image）；程序布纹仅候选。阴影为可配置方向性投影＋估计接触暗部，非三维物理重建；无可信落桌效果时修正或停止交付。

## 2. 自动与手动调色
默认 color_mode=adaptive，原尺寸主体蒙版内分析亮度10/50/90分位数和有色区域饱和度75分位数。白平衡仅依据可信白碗沿，增益限制 .94–1.06；暗部与中间调提升随原片亮度变化，高光采用比例限幅，饱和度依据原色彩选择并约束色域，默认不锐化。已明亮或高饱和图像可无需明显增强。旧配置包含 color 参数时默认 manual，或明确 color_mode=manual；仍使用原有有界参数及 grade_original。不要在 adaptive 同时提供手动 color 参数。报告记录实际算法、参数、源图及调色图证据。
V5.0 平均绝对 RGB 变化低于2或明显变化比例低于15%只记 COLOR_CORRECTION_LOW_EFFECT_ADVISORY，不强制过调。原 V4.0 报告仍采用旧门槛。高光剪切新增超过6个百分点或近黑剪切新增超过4个百分点需要修正。这些只是启发式技术指标，不代表美观。低变化通过仍需真实目视证明原图自然无需大幅增强。

## 3. 执行
```bash
python cover_photo.py --config config.json
python cover_qa.py --image cover.png --source original.jpg --subject-mask cover_final_mask.png --grade-report cover_QA.json --init-review
# 实际逐项检查后填写 review 文件，再执行：
python cover_qa.py --image cover.png --source original.jpg --subject-mask cover_final_mask.png --grade-report cover_QA.json --review cover_review_template.json --strict
```
cover_QA.json 为制作报告，cover_cover_QA.json 为发布报告；不覆盖前者。记录源图、原尺寸调色图、源蒙版、最终蒙版和成图哈希。对照原图全尺寸与约25%缩略图检查原始食材及数量、形状、排列、盘沿、无残手、构图完整、白平衡、高光暗部、自然饱和度、真实织物、自然落桌及无硬边。逐项填写全部视觉证据；低变化时 visible_natural_color_improvement 可表示原图已自然无需明显增强，但须明确实际观察。不能批量勾选、借用旧报告或伪造人审。只修正实际失败项，重新生成并绑定新哈希复核。实际 PNG 比例、边距及 strict QA 通过才可交付；失败只说明原因，不将候选当终稿。默认仅展示最终 PNG，不要求用户逐步确认。任何私人原片、蒙版、布纹、成图、报告均留在用户授权环境，不上传公开仓库。

## 4. 能力边界
V5.0 新增自动调色与二维双层阴影，不宣称自动识别所有餐具、自动推断真实光源或完成三维重建。真实分割仍需确认，真实布料背景优先。仅用户明确许可本次使用 AI 时可尝试 hybrid；AI 生成候选不能冒称 strict 原片保真或伪造制作证据。六联图与菜谱文字不变。
