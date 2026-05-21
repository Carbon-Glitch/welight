### **看完文档后，适合你们朋友圈产品的方案是：LLM 生成 1-6 张不同图片 prompt，然后用图像接口并发生成；不要用 `n` 批量生成同一 prompt 的变体。默认用 `1k`、`1:1` 或 `3:4`，生成后立刻下载或用 base64 接收，再做轻量压缩和噪点后处理。**



根据你给的文档，这个图像生成接口支持文本生图、多图生成、比例控制、分辨率控制、URL 或 base64 输出，以及并发请求。对你们这个“AI 模拟微信朋友圈”的场景，重点不是一次生成同一张图的多个版本，而是同一条朋友圈里每张图承担不同叙事功能，所以更适合“多个不同 prompt 并发生成”，而不是单 prompt 用 `n` 出多张变体。[Image Generation Docs](https://docs.x.ai/developers/model-capabilities/images/generation)



### **最适合你们的调用方式**



你们的流程可以定成这样：



```plain&#x20;text
flowchart TD
    A["输入<br/>NPC 人设 + 可选背景"] --> B["LLM 第 1 次<br/>生成事件 + NPC 发布意图 JSON"]

    B --> C["LLM 第 2 次<br/>生成朋友圈图文 JSON"]

    C --> C1["朋友圈文案"]
    C --> C2["图片张数 1-6"]
    C --> C3["每张图类型<br/>风景 / 人物 / 物件 / 混合"]
    C --> C4["是否使用 NPC 头像参考图"]
    C --> C5["每张图不同 prompt"]

    C5 --> D["程序拼接固定真实感前缀和后缀"]

    D --> E{"图片 prompt 是否相同？"}

    E -- "不同 prompt<br/>朋友圈大多数情况" --> F["并发调用图像生成接口<br/>每张图一个请求"]
    E -- "同一 prompt 要多个备选" --> G["使用 n 参数生成多个变体"]

    F --> H["接收图片<br/>URL 或 base64"]
    G --> H

    H --> I["立即下载 / 存储原图"]
    I --> J["后处理<br/>轻微压缩 / 降锐 / 加噪点 / 随机裁切"]
    J --> K["输出朋友圈<br/>文案 + 图片组"]
```



### **为什么不建议你们主要用 `n` 参数**



文档里说，`n` 适合“同一个 prompt 生成多个 variation”。但你们的朋友圈不是要“一张图的 4 个版本”，而是要：



第一张是江边环境，第二张是 NPC 侧身，第三张是冰饮细节，第四张是路灯或晚霞。



这些图的内容、视角、叙事功能都不同，所以应该是不同 prompt。文档也明确提到，如果是多个不同 prompt，适合用异步并发请求；如果是同一 prompt 的多个变体，才用 `n`。这点非常适合你们的场景。[Image Generation Docs](https://docs.x.ai/developers/model-capabilities/images/generation)



所以你们产品里可以这样判断：



```javascript
if (images.every(img => img.prompt === images[0].prompt)) {
  // 同一个 prompt 要多个备选图
  useNParameter()
} else {
  // 朋友圈多张图，每张叙事不同
  generateConcurrently()
}
```



### **推荐的参数策略**



#### **1. `aspect_ratio`：默认用 `1:1` 或 `3:4`**



文档支持很多比例，包括 `1:1`、`3:4`、`4:3`、`9:16`、`16:9`、`auto` 等。对微信朋友圈来说，我建议你们不要默认 `16:9`，因为它更像风景照、横屏相机或宣传图。



更推荐：



| 场景           | 推荐比例          | 原因               |
| ------------ | ------------- | ---------------- |
| 普通朋友圈九宫格感    | `1:1`         | 最像社交平台缩略图        |
| 人物半身 / 竖图生活照 | `3:4`         | 像手机竖拍            |
| 饭桌、工位、物件、街景  | `4:3`         | 像普通手机横向随手拍       |
| 全屏故事感、视频封面   | `9:16`        | 更像短视频/故事，不是传统朋友圈 |
| 不确定          | 不建议长期用 `auto` | 容易风格不统一          |



我的建议是：



```json
{
  "aspect_ratio": "3:4"
}
```



如果是多图朋友圈，统一用 `1:1` 也可以，产品观感会更整齐。



#### **2. `resolution`：默认用 `1k`，不要一上来就 `2k`**



文档支持 `1k` 和 `2k`。你们的目标是“真实朋友圈随手拍”，不是高清写真，所以默认 `1k` 更合适。



`2k` 会带来更高细节，但也可能让图片更干净、更锐、更像 AI 精修图。尤其人物脸部磨皮、皮肤塑料感，有时候在高分辨率下会更明显。



推荐策略：



| 场景       | 分辨率            |
| -------- | -------------- |
| 普通朋友圈图   | `1k`           |
| 风景大图、旅行图 | `1k` 或 `2k`    |
| 需要后续裁切   | `2k`           |
| 人物近景     | 优先 `1k`，再做轻微压缩 |
| 追求真实生活感  | `1k`           |



建议默认：



```json
{
  "resolution": "1k"
}
```



#### **3. 输出方式：推荐 base64 或 URL 后立即下载**



文档说图片默认以 URL 返回，而且 URL 是临时的，需要及时下载或处理。你们是产品化场景，不建议依赖临时 URL 长期展示。



有两种合适方案：



第一种，默认 URL 返回，然后服务端立刻下载、上传到你们自己的对象存储。



第二种，请求 base64，服务端直接拿到图片内容，做压缩、裁切、加噪点，再存储。



如果你们要做后处理，我更推荐 base64，因为链路更直接：



```json
{
  "response_format": "b64_json"
}
```



### **最终推荐的产品调用架构**



你们现在的 2 次 LLM 方案可以保留，只需要把图像生成部分按文档能力改成“不同 prompt 并发调用”。



```plain&#x20;text
flowchart TD
    A["用户输入<br/>NPC 人设 + 可选背景"] --> B["LLM 1<br/>事件和发布意图 JSON"]

    B --> C["LLM 2<br/>文案 + 文生图 JSON"]

    C --> D["程序处理 prompt"]

    D --> D1["补充固定前缀<br/>一张普通手机照片，像微信朋友圈里随手发的生活记录，不是写真，不是广告，不是精修图。"]
    D --> D2["补充每张图核心描述"]
    D --> D3["补充固定后缀<br/>构图杂乱柔和非均匀光线，像素不高，有轻微模糊和噪点，仿佛随手一拍的真实生活瞬间。"]

    D1 --> E["生成最终 prompts"]
    D2 --> E
    D3 --> E

    E --> F["根据每张图类型设置参数"]

    F --> F1["人物图<br/>aspect_ratio: 3:4<br/>resolution: 1k"]
    F --> F2["风景图<br/>aspect_ratio: 4:3 或 1:1<br/>resolution: 1k"]
    F --> F3["物件图<br/>aspect_ratio: 1:1 或 4:3<br/>resolution: 1k"]

    F1 --> G["并发请求图像生成"]
    F2 --> G
    F3 --> G

    G --> H["获取 URL 或 base64"]
    H --> I["服务端保存图片"]
    I --> J["朋友圈真实感后处理"]
    J --> K["最终朋友圈输出"]
```



### **你们的文生图 JSON 可以这样设计**



我建议让 LLM 只生成结构化内容，不要让它直接决定所有 API 参数。API 参数最好由程序根据图片类型自动补。



```json
{
  "moment_copy": "今天的风还行。",
  "image_count": 3,
  "images": [
    {
      "image_index": 1,
      "image_type": "scene",
      "npc_face_reference": "forbidden",
      "role_in_story": "建立场景",
      "prompt_core": "夏天傍晚的江边步道，栏杆、树影、远处城市楼群和江面反光，画面略微倾斜，像走路时随手停下来拍的一张手机照片，主体不明确，背景有模糊行人和路灯",
      "suggested_aspect_ratio": "4:3"
    },
    {
      "image_index": 2,
      "image_type": "person",
      "npc_face_reference": "optional",
      "role_in_story": "人物出镜但不刻意",
      "prompt_core": "年轻女生穿白色衬衫和宽松长裤，侧身站在江边栏杆旁，没看镜头，像同行朋友边走边随手拍的，人物只占画面一部分，不在正中，脸部细节不锐利，表情普通",
      "suggested_aspect_ratio": "3:4"
    },
    {
      "image_index": 3,
      "image_type": "object",
      "npc_face_reference": "forbidden",
      "role_in_story": "生活细节",
      "prompt_core": "一只手拿着便利店冰饮，杯壁有水珠，背景是虚掉的路面和一点鞋尖，像边走边低头拍的手机照片，近景裁切，画面随意",
      "suggested_aspect_ratio": "1:1"
    }
  ]
}
```



然后程序拼接最终 prompt：



```javascript
const PREFIX = "一张普通手机照片，像微信朋友圈里随手发的生活记录，不是写真，不是广告，不是精修图。";

const SUFFIX = "构图杂乱柔和非均匀光线，像素不高，有轻微模糊和噪点，仿佛随手一拍的真实生活瞬间。";

const PERSON_ANTI_BEAUTY = "普通人的自然皮肤质感，脸部细节不完全清晰，轻微手机压缩感，肤色受环境光影响，不要磨皮，不要美颜滤镜，不要网红脸。";

function buildPrompt(image) {
  const antiBeauty = image.image_type === "person" ? PERSON_ANTI_BEAUTY : "";
  return `${PREFIX}${image.prompt_core}。${antiBeauty}${SUFFIX}`;
}
```



### **图像生成请求建议**



如果是单张图，可以按文档这样调：



```javascript
import OpenAI from "openai";

const client = new OpenAI({
  apiKey: process.env.IMAGE_API_KEY,
  baseURL: "https://api.x.ai/v1"
});

const response = await client.images.generate({
  model: "你的图像生成模型ID",
  prompt: finalPrompt,
  response_format: "b64_json",
  extra_body: {
    aspect_ratio: "3:4",
    resolution: "1k"
  }
});
```



如果是一条朋友圈 3 张图，建议并发：



```javascript
const requests = images.map((image) => {
  const finalPrompt = buildPrompt(image);

  return client.images.generate({
    model: "你的图像生成模型ID",
    prompt: finalPrompt,
    response_format: "b64_json",
    extra_body: {
      aspect_ratio: image.suggested_aspect_ratio || "1:1",
      resolution: "1k"
    }
  });
});

const results = await Promise.all(requests);
```



这里和文档建议一致：不同 prompt 用并发；同一 prompt 多变体才用 `n`。



### **你们应该避免的用法**



不要这样：



```json
{
  "prompt": "一个女生夏天在江边散步，朋友圈照片",
  "n": 6
}
```



这会生成同一个主题的 6 个变体，容易像 AI 图集，不像真实朋友圈。真实朋友圈的多图应该有叙事分工：场景、人物、物件、细节、余韵。



也不要默认：



```json
{
  "resolution": "2k",
  "aspect_ratio": "16:9"
}
```



这会让图片更像摄影作品、旅行宣传图或壁纸，不像微信生活流。



### **最适合你们的默认配置**



我建议你们线上默认这样：



```json
{
  "resolution": "1k",
  "response_format": "b64_json",
  "default_aspect_ratio": "1:1",
  "person_aspect_ratio": "3:4",
  "scene_aspect_ratio": "4:3",
  "object_aspect_ratio": "1:1",
  "generation_mode": "concurrent_different_prompts"
}
```



对应规则：



| 图片类型 | aspect\_ratio | resolution  | 备注       |
| ---- | ------------- | ----------- | -------- |
| 人物   | `3:4`         | `1k`        | 更像手机竖拍   |
| 风景   | `4:3` 或 `1:1` | `1k`        | 避免太像壁纸   |
| 物件   | `1:1`         | `1k`        | 适合朋友圈缩略图 |
| 混合   | `1:1` 或 `3:4` | `1k`        | 看人物占比    |
| 旅行总结 | `1:1`         | `1k` 或 `2k` | 多图统一更好看  |



### **最后的结论**



你们现在的“2 次 LLM + 文生图”方案是可以的。结合文档后，最适合的落地方式是：



1. **LLM 1：生成事件和 NPC 发布意图。**

2. **LLM 2：生成朋友圈文案和 1-6 张图片的结构化 prompt。**

3) **程序给每张 prompt 拼接固定真实感前缀和后缀。**

4) **每张图用不同 prompt 并发调用图像生成接口。**

5. **默认 `resolution: 1k`，人物图 `3:4`，风景图 `4:3`，物件图 `1:1`。**

6. **用 base64 或 URL 后立即下载，之后做轻量压缩、降锐、加噪点、随机裁切。**

7) **只有在同一张图想要多个候选版本时，才使用 `n` 参数。**



这样既符合文档能力，又更贴近你们的朋友圈真实感目标。
