# 题小通开放导入 JSON Schema 与 API 速查

## 1. JSON 顶层结构

`POST /api/v1/open/banks/{bankId}/import` 支持以下任意一种 JSON 顶层格式：

1. 直接传题目数组：`[ { ... }, { ... } ]`
2. 包装对象：`{ "fileName": "my-deck.json", "questions": [ { ... } ] }`

使用 `scripts/tixiaotong.py push` 时，会自动按每批最多 500 题分片推送（服务端单次上限 3,000 题）。

## 2. 单题字段定义

| 字段 | 类型 | 必填 | 说明 |
| --- | --- | --- | --- |
| `type` | string | 是 | `single_choice` / `multiple_choice` / `true_false` / `fill_blank` / `short_answer` |
| `stem` | string | 是 | 题干纯文本（带图或公式时也可填简明纯文本，脚本会自动与 `stemRich` 对齐） |
| `stemRich` | RichBlock[] | 否 | 富文本题干（支持文字、公式、图片、表格、代码块） |
| `material` | string | 否 | 阅读理解/案例分析共用材料纯文本 |
| `materialRich` | RichBlock[] | 否 | 富文本材料 |
| `materialKey` | string | 否 | 多道小题共享同一段材料时填写相同 key（如 `"case-1"`） |
| `options` | Option[] | 选择/判断必填 | 选项列表：`[{"key": "A", "text": "选项内容", "content": [...]}]` |
| `answer` | string[] | 否 | 标准答案：单选 `["A"]`、多选 `["A","C"]`、判断 `["A"]`、简答 `["完整答案"]`；无答案可留空 `[]` |
| `blankAnswers` | string[][] | 填空推荐 | 多空与每空等价答案，外层按空位顺序，内层为该空等价写法 |
| `explanation` | string | 否 | 答案解析纯文本 |
| `explanationRich` | RichBlock[] | 否 | 富文本解析 |
| `chapter` | string | 否 | 所属一级章节名（留空归入默认章节） |
| `subChapter` | string | 否 | 所属二级子节名（需与 `chapter` 同时填写，对应题库内两级章节目录） |
| `tags` | string[] | 否 | 知识点标签（如 `["计算机网络", "TCP"]`） |
| `memoryMnemonic` | string | 否 | 速记口诀 |

### CLI 便捷本地图片语法糖（仅 `tixiaotong.py push` 解析）

写带图题目时无需手工先调上传接口，以下两种写法都会被 `tixiaotong.py push` 自动上传图片并替换为题小通安全 URL：

1. 在 `stemRich` / `materialRich` / `explanationRich` / `options[].content` 中写：
   ```json
   { "type": "image", "localPath": "./images/circuit.png", "alt": "电路示意图" }
   ```
2. 或直接在题目对象上附加便捷数组字段（脚本会自动追加为对应富文本块）：
   - `stemImages`: `["./images/q1.png"]`
   - `materialImages`: `["./images/m1.png"]`
   - `explanationImages`: `["./images/e1.png"]`
   - 选项对象上也可写 `images`: `["./images/opt_a.png"]`

## 3. 全题型完整 JSON 示例

```json
{
  "questions": [
    {
      "type": "single_choice",
      "chapter": "第一章 计算机网络基础",
      "subChapter": "第一节 传输层与 TCP",
      "stem": "TCP 建立连接时采用的是几次握手？",
      "options": [
        { "key": "A", "text": "两次握手" },
        { "key": "B", "text": "三次握手" },
        { "key": "C", "text": "四次握手" },
        { "key": "D", "text": "五次握手" }
      ],
      "answer": ["B"],
      "explanation": "TCP 建立连接需要三次握手（SYN → SYN-ACK → ACK），断开连接需要四次挥手。",
      "tags": ["TCP", "高频考点"]
    },
    {
      "type": "multiple_choice",
      "chapter": "第一章 计算机网络基础",
      "stem": "以下属于应用层协议的有哪些？",
      "options": [
        { "key": "A", "text": "HTTP" },
        { "key": "B", "text": "DNS" },
        { "key": "C", "text": "IP" },
        { "key": "D", "text": "SMTP" }
      ],
      "answer": ["A", "B", "D"],
      "explanation": "IP 属于网络层协议，HTTP、DNS、SMTP 均工作在应用层。"
    },
    {
      "type": "true_false",
      "chapter": "第一章 计算机网络基础",
      "stem": "UDP 是面向连接的可靠传输协议。",
      "options": [
        { "key": "A", "text": "正确" },
        { "key": "B", "text": "错误" }
      ],
      "answer": ["B"],
      "explanation": "UDP 是无连接、尽最大努力交付的不可靠传输协议。"
    },
    {
      "type": "fill_blank",
      "chapter": "第二章 数学公式示例",
      "stem": "标准大气压下，纯水的沸点为 ____ 摄氏度，化学式为 ____。",
      "blankAnswers": [
        ["100", "100℃", "100度"],
        ["H2O", "H₂O"]
      ],
      "explanation": "标准大气压下纯水 100℃ 沸腾，分子式为 H₂O。"
    },
    {
      "type": "short_answer",
      "chapter": "第二章 数学公式示例",
      "stem": "简述二次方程求根公式。",
      "stemRich": [
        { "type": "text", "text": "写出一般一元二次方程的求根公式：" },
        { "type": "math", "display": "block", "latex": "ax^2 + bx + c = 0 \\quad (a \\ne 0)" }
      ],
      "answer": ["x = (-b ± √(b² - 4ac)) / (2a)"],
      "explanation": "当判别式 Δ = b² - 4ac ≥ 0 时方程有实数根。"
    },
    {
      "type": "single_choice",
      "chapter": "第三章 带图与材料题示例",
      "materialKey": "case-circuit-1",
      "material": "观察下方电路图回答问题。",
      "materialRich": [
        { "type": "text", "text": "观察下方电路图回答问题。" },
        { "type": "image", "localPath": "./circuit.png", "alt": "串联电路图" }
      ],
      "stem": "若开关 S 闭合，灯泡 L1 的亮度如何变化？",
      "options": [
        { "key": "A", "text": "变亮" },
        { "key": "B", "text": "变暗" },
        { "key": "C", "text": "不变" },
        { "key": "D", "text": "熄灭" }
      ],
      "answer": ["A"],
      "explanation": "开关闭合后短路旁路电阻，回路总电阻减小，电流增大，L1 变亮。"
    }
  ]
}
```

## 4. RichBlock 富文本块类型

| `type` | 字段 | 说明 |
| --- | --- | --- |
| `text` | `text` 或 `children` | 普通段落或行内混排 |
| `math` | `latex`, `display` (`inline`/`block`) | LaTeX 数学公式 |
| `image` | `url`（或 CLI 专用 `localPath`）, `alt` | 题目图片（仅允许题小通图片接口返回的 HTTPS URL） |
| `code` | `language`, `text` | 代码块 |
| `table` | `rows` (`RichInline[][]`) | 表格 |

## 5. 开放导入 API 端点一览

基础地址：`https://tixiaotong-backend.ucanrich.com/api/v1`  
鉴权请求头：`Authorization: Bearer txt_pat_xxx` 或 `X-API-Key: txt_pat_xxx`

| 方法与路径 | 用途 |
| --- | --- |
| `GET /open/me` | 查询账号、会员权限、支持格式与当日剩余配额 |
| `GET /open/banks` | 列出自己创建的题库 |
| `POST /open/banks` | 创建新题库（`title`, `description`，默认私有仅自己可见） |
| `GET /open/banks/{bankId}` | 查看单个题库详情与直达链接 |
| `POST /open/banks/{bankId}/images` | 上传题目图片（`multipart/form-data`, 字段 `file`, 支持 JPG/PNG/WebP/GIF ≤ 8MB） |
| `POST /open/banks/{bankId}/import` | 模板结构化导入（支持 JSON 直传或 `multipart` 上传 `.json`/`.xlsx`/`.xlsm`/`.csv`/`.md`/`.txt`，免费） |

> 说明：开放 API 仅提供结构化模板导入能力，不提供云端原始文档 AI 智能导入接口；遇到 PDF、Word、PPT、截图或课堂笔记时，请由本地 AI Agent 先整理成上述 JSON 或标准表格再导入。

## 6. 字段边界、配额与审核说明

- **单题长度上限**：题干 `stem` ≤ 4,000 字、共用材料 `material` ≤ 8,000 字、解析 `explanation` ≤ 6,000 字、单选项 ≤ 1,000 字、每题最多 10 个选项、最多 8 张配图、最多 12 个标签。
- **容量与每日限额**：单题库最多 10,000 题，单次导入最多 3,000 题；24 小时配额免费用户 10 套题库 / 20,000 题，会员用户 30 套题库 / 20,000 题，图片上传不限张数与总流量（单张 ≤ 8MB）。
- **默认私有保护**：通过开放 API 创建的题库一律默认私有，仅本人可见，不会进入公开题库广场、全站搜索或公开网页，本人立即可在网页与微信小程序正常刷题。
