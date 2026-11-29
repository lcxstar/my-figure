# v4.0 原片调色与最终发布验收

## 1. 原片与背景
默认不使用 AI。真实原图与经目视确认的蒙版是唯一食物来源。每张图独立确认轮廓，优先使用 alpha_file；auto_plate 只是候选。默认目标占宽 92%，左右各 4%，不拉伸。使用自己提供的真实浅灰米色植物纹织物照片（background.mode=image）优先。程序植物纹仅为候选，不得凭参数宣称具有真实纤维。无可接受背景、自然接触或完整碗沿就停止发布。

## 2. 调色
正式 cover_photo.py 在裁剪前进行原尺寸调色：近白碗沿样本有界白平衡、暗部平滑提升、亮度、以主体为基准的对比度、饱和度和锐度。没有可信白样本则记录并保守不强制校正；逐图目视确认。初始参数 1.08/1.08/1.18/1.10，shadow_lift=.075。曝光充分时下调亮度和对比度。不得因追求色彩改变食材轮廓、压死阴影、烧白盘沿、增加塑料油光。
在原图与调色图的同位置、同源蒙版内复算 RGB 平均绝对差、明显变化的主体像素比例、254以上通道高光比例。初始技术下限平均差2（8-bit）、变化比例15%（最大通道差至少3）；高光新增超过6个百分点需修正。这些是初步经验阈值，不代表好看。禁止用改背景或几何缩放冒充调色。

## 3. 执行
```bash
python cover_photo.py --config config.json
python cover_qa.py --image cover.png --source original.jpg --subject-mask cover_final_mask.png --grade-report cover_QA.json --init-review
# 实际逐项观察源图、调色图、成图以及手机缩略图，填写 checks 和 observations。
python cover_qa.py --image cover.png --source original.jpg --subject-mask cover_final_mask.png --grade-report cover_QA.json --review cover_review_template.json --strict
```
cover_QA.json 是制作报告，cover_cover_QA.json 是发布验收报告，不得覆盖前者。所有中间图、真实布纹、蒙版和报告保留本地。默认禁止公开上传私有素材。hybrid 仅在本次用户明确授权时可以使用；当前正式发布门槛以 strict 原片制作证据为基础，不能伪造 hybrid 证据或借用旧成图报告。没有兼容可复算的制作证据就只能标为待验收，不发布。

## 4. 视觉发布
全尺寸检查碗沿、残手、食材结构、白平衡、暗部、高光、织物真实感、贴桌接触、方向性阴影、边缘融合；缩略图检查鲜亮自然、通透、有食欲、构图完整。每项填写具体观察证据，不得批量勾选。程序无法理解食欲或替代真实目视评价。自动 QA 与完整目视记录均通过才可交付；失败只说明原因，不发送图片或链接。不允许降低验收标准只为出图。
