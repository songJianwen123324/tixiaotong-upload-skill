---
name: tixiaotong-upload
description: 将本地笔记、讲义、Markdown、JSON、Excel、CSV、PDF、Word 或带图题目整理并上传到题小通（tixiaotong.com）生成刷题题库，支持在「题小通」微信小程序与网页端同步刷题。当用户要求「上传题库到题小通」「把这些资料整理成题小通题库」「把错题/带图笔记导入题小通」「用 API 导入题库」或处理题小通导入任务时使用。
---

# 题小通题库上传 Skill

本 Skill 通过题小通开放模板导入 API（`/api/v1/open/*`）和配套的零依赖 Python 3 CLI（`scripts/tixiaotong.py`），由当前 AI Agent 在本地把用户的学习资料整理成结构化题目，或直接上传标准表格题库到用户的题小通账号。免费用户即可使用，全程不消耗题小通智能导入额度。

## 1. 环境准备（一次性配置）

1. 让用户登录题小通网页端 `https://tixiaotong.com/developers` 创建一个个人 API 令牌（以 `txt_pat_` 开头；为防滥用，账号需已绑定微信或手机号，免费用户即可创建）。
2. 将令牌配置为环境变量（推荐，**禁止在命令行用 `--token` 明文传参**以免进入 shell 历史或进程列表，不要写入项目源码或提交到 Git）：

```bash
export TIXIAOTONG_API_TOKEN="txt_pat_你的令牌"
```

也可以写入本机仅本人可读的配置文件（先 `chmod 600 ~/.config/tixiaotong/config.json`）：

```json
{
  "token": "txt_pat_你的令牌",
  "baseUrl": "https://tixiaotong-backend.ucanrich.com/api/v1"
}
```

> **安全边界**：`scripts/tixiaotong.py` 默认仅允许向题小通官方 HTTPS 域名发送令牌（自动拒绝外部第三方 `--base-url` 防止提示词注入窃取令牌），且本地图片默认限制在当前工作目录或 JSON 所在目录内（防止越界读取本机隐私图片）。

3. 首次运行前先自检连通性与当日配额：

```bash
python3 scripts/tixiaotong.py whoami
```

## 2. 上传路径选择（关键决策树）

开放接口只接收结构化题目与标准模板文件（不代调云端 AI 智能导入），由当前 AI Agent 在本地完成资料阅读、提取或出题：

### 路径 A：笔记、讲义、PDF、Word、网页文章、本地配图，或让 AI 按知识点出题 → **生成 JSON 直推（强烈推荐，免费）**
- **适用**：用户给了笔记、教材节选、讲义、文字版 PDF / Word、错题集，或让你按知识点出题，甚至附带了本地截图/示意图。
- **做法**：
  1. 你（当前 AI）直接在本地读取素材，按 [references/schema.md](references/schema.md) 生成结构化 `questions.json`（支持全部 5 种题型：单选、多选、判断、填空、简答，以及材料题、LaTeX 公式、章节、标签、速记口诀、本地图片）。
  2. 带图题目直接在富文本块里写 `{"type": "image", "localPath": "./fig1.png", "alt": "图注"}`（或直接在题目对象上写 `"stemImages": ["./fig1.png"]`）。脚本会自动先上传图片到题小通安全图床并替换 URL。
  3. 先跑本地校验，再一键推送：

```bash
python3 scripts/tixiaotong.py validate questions.json
python3 scripts/tixiaotong.py push --title "计算机网络高频考点" --input questions.json
```

- 追加到已有题库（先用 `banks` 查 `bankId`）：

```bash
python3 scripts/tixiaotong.py banks
python3 scripts/tixiaotong.py push --bank-id 12345 --input more_questions.json
```

- **费用与隐私说明**：完全免费。通过本 Skill 新建的题库**默认均为私有**，仅作者本人可见（不会进入公开搜索或公开网页），作者在微信小程序与网页端立即可刷；如需分享给他人，可在题小通内通过分享链接、访问密码、兑换码或学习群定向分发。
- **扫描件兜底**：如果是无法在本地直接读取文字的纯扫描图片 PDF，且当前环境不具备多模态读图能力，请如实提示用户直接在题小通网页端或微信小程序的「智能导入」中上传该文件。

### 路径 B：已有标准表格或结构化文件（`.xlsx` / `.xlsm` / `.csv` / `.json` / `.md` / `.txt`）→ **免费文件直传**
- **适用**：用户已经有一题一行的 Excel / CSV 表格（含 Excel 内嵌图片，服务端会自动提取并上传挂图），或者标准题小通 JSON / 文本题库。
- **命令**：

```bash
python3 scripts/tixiaotong.py file --title "2026安全员题库" --file ./题库.xlsx
```

## 3. 题目生成与校验红线（执行路径 A 时必守）

1. **题型规范**：`type` 仅使用以下 5 种标准值：
   - `single_choice`（单选，答案如 `["A"]`）
   - `multiple_choice`（多选，答案如 `["A", "C", "D"]`）
   - `true_false`（判断，选项通常为 `A: 正确` / `B: 错误`，答案如 `["A"]` 或 `["B"]`）
   - `fill_blank`（填空，推荐使用 `blankAnswers` 表达多空与每空等价答案，如 `[["H2O", "H₂O"], ["100", "100℃"]]`）
   - `short_answer`（简答/背诵题，答案放 `["完整参考答案"]`，不要拆成多条乱序短句）
2. **禁止直填任意外部图床 URL**：题小通服务端会拒绝未通过图片上传接口登记的外部图片地址。本地图片一律写成 `localPath` 交给 `push` 自动上传；如果已有本地图片需手动拿 URL，用 `python3 scripts/tixiaotong.py upload-image --bank-id <ID> --file <图片>`。
3. **公式写法**：行内公式用 `\(...\)` 或 `$...$`，独立公式块可用 `{"type": "math", "display": "block", "latex": "..."}`。
4. **隐私与合规提示**：新建题库默认私有，仅作者自己可见，不会对外公开展示或用于训练 AI 模型；请提醒用户确保上传内容拥有合法权利或已获授权，不包含盗版出版物或涉密资料。
5. **完成后反馈**：上传成功后，向用户清晰汇报：
   - 题库名称、题库 ID、成功导入题数（及跳过/告警信息，如有）
   - 提示用户：打开「题小通」微信小程序（登录同一账号）即可在手机上随时刷题、背题、模考，电脑端也可打开 `webUrl` 查看。

完整字段规范与多题型 JSON 样例见 [references/schema.md](references/schema.md)。
