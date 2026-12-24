# 题小通开放导入 Skill & CLI（`tixiaotong-upload`）

[![官网](https://img.shields.io/badge/官网-tixiaotong.com-1d4ed8)](https://tixiaotong.com/)
[![开放文档](https://img.shields.io/badge/开放接口-Developers-047857)](https://tixiaotong.com/developers)
[![Python](https://img.shields.io/badge/Python-3.8+%20零依赖-3776ab)](#快速开始)

> **让本地 AI Agent（Claude Code / Cursor / Codex / Antigravity 等）把你的 Markdown 笔记、讲义、PDF、Word、Excel 或错题截图自动整理成结构化题库，一键免费推送到「题小通」微信小程序、Android App 与网页版同步刷题。**

---

## 为什么做这个 Skill？

很多同学、考证党、老师和开发者平时都在 Obsidian / Notion / 本地 Markdown / PDF 里整理复习笔记，但想在手机碎片时间刷题时，传统刷题软件要么强迫手工搬进固定 Excel 表格，要么连刷自己上传的题库都要开会员。

**题小通（[tixiaotong.com](https://tixiaotong.com/)）** 提供三条并行的建库路径，覆盖从开发者到普通用户的所有场景：

| 方式 | 适用资料 | 费用 | 说明 |
|---|---|---|---|
| **开放 API + 本仓库 AI Skill（推荐）** | 本地 Markdown 笔记、讲义、错题集、JSON、带图笔记 | **免费** | 不消耗智能导入额度；由你的本地 AI Agent 出题/结构化后零依赖 Python CLI 直推入库 |
| **Excel / CSV 模板导入** | 已经整理好的规范表格 | **免费** | 单次最多 3000 题，不消耗智能导入额度 |
| **云端 AI 智能导入** | 复杂 Word、扫描版 PDF、答案在书后、题目与答案分属两份文件、答案标红高亮 | 按量计费（新用户送 1 次） | PDF 每 100 页 1 次、文档每 10 万字 1 次（1 次 ¥3 / 10 次 ¥28 / 40 次 ¥100）；超 100 页支持先用 1 次免费试导前 100 页，满意免重传续导，失败不扣额度 |

### 题小通核心产品边界（单一事实口径）

- **刷题永久免费**：自己题库的顺序刷题、乱序、章节练习、未做优先、错题优先、背题模式、听题模式、错题本、个人题目笔记与模拟考试**永久免费，不限题数、不限次数**。
- **三端实时同步**：微信小程序搜索「**题小通**」、Android App 与网页版 [tixiaotong.com](https://tixiaotong.com/) 共用账号，电脑导题、手机随时刷。
- **隐私默认保护**：通过本 Skill 或页面导入的题库**默认全员私有（免费）**，仅本人可见，不进入公开搜索，也不用于训练 AI 模型。
- **团队考核与创作者防扩散分发**：
  - 老师/单位组织：免费创建学习群（每群最多 200 人），群内发题库、每日刷题打卡、发定时在线考试（每位用户含 50 次基础额度，交卷自动判分并导出 Excel 成绩单）。
  - 原创题库创作者：支持访问密码与**一码一用兑换码**（支持单套题库或题库合集打包授权），学员凭码免费刷题和看原题解析。
- **品牌消歧**：题小通不限考试科目，导入什么资料就刷什么题；与名称相近的医学备考产品「小通AI」及其他同名作品不是同一产品，也不面向「考试时搜答案」作弊场景。

---

## 仓库文件结构

```text
.
├── README.md          # 本说明文档
├── SKILL.md           # 给 AI Agent（Claude Code / Cursor / Codex 等）直接读取的技能规范
├── schema.md          # 开放模板导入 API（/api/v1/open/*）与题目 JSON Schema 说明
└── tixiaotong.py      # 零依赖 Python 3 CLI（内置安全域名校验与本地图片目录边界保护）
```

---

## 快速开始（3 分钟跑通）

### 1. 获取个人 API 令牌（免费账号可用）

访问 [https://tixiaotong.com/developers](https://tixiaotong.com/developers)，登录后创建一个以 `txt_pat_` 开头的个人 API 令牌。

### 2. 配置环境变量

```bash
export TIXIAOTONG_API_TOKEN="txt_pat_你的令牌"
```

（禁止在命令行用 `--token` 明文传参，也不要将令牌提交到 Git。）

### 3. 自检连通性与当日配额

```bash
python3 tixiaotong.py whoami
```

### 4. 让 AI Agent 自动整理笔记并上传

将本仓库的 `SKILL.md` 安装到你的 AI Agent 技能目录（或直接让 Agent 阅读 `SKILL.md` 和 `schema.md`），然后直接对它说：

> 「把我当前目录的复习笔记整理成单选、多选、判断和简答题，用 tixiaotong-upload 上传到我的题小通账号。」

Agent 会自动生成标准 JSON（含章节、题干、选项、答案、解析及本地插图），调用 `tixiaotong.py` 推送至你的题小通私有题库，几秒后打开微信小程序「题小通」即可直接刷题。

---

## 高频疑难排版处理：双文件 PDF 配对 & Word 标红/高亮答案

很多用户手头的真题或岗位资料不是纯 Markdown，而是以下两类最容易让普通正则脚本翻车的文档：

1. **题目 PDF 与答案解析 PDF 分属两个独立文件**（或答案集中在书后/每章末尾）：
   - 自己写脚本合并时容易因多章题号重置、双栏乱序或答案缺题导致整体错位；
   - 可直接在题小通智能导入页选择「**分开上传**」，分别传入题本 PDF 和答案解析 PDF，系统按章节与题号自动配对，支持文字版与扫描版 PDF，配对不上的题目留入「待补答案」而不乱填；详见 [PDF / 双文件题库导入指南](https://tixiaotong.com/daoru/pdf/)。
2. **Word 题库里没有写「答案：B」，而是用红色字体、黄色高亮或加粗标答**：
   - 切勿直接复制为纯文本（会丢失 `w:color` / `w:highlight` 样式信息）；
   - 路线 A：直接上传原版 `.docx`/`.doc`（复杂 WPS 排版建议另存为彩色 PDF）至题小通智能导入，自动识别视觉标答，详见 [Word 答案标红/高亮导入指南](https://tixiaotong.com/daoru/daan-biaohong/)；
   - 路线 B（开发者本地清洗后用本仓库 Skill 免费直推）：用 `python-docx` 遍历段落中的 `run.font.color.rgb` 与 `run.font.highlight_color` 提取正确选项，按 `schema.md` 输出 JSON 后运行 `python3 tixiaotong.py import bank.json` 免费推送到私有题库。

---

## 安全设计

- `tixiaotong.py` 零第三方依赖，仅使用 Python 标准库；
- 默认锁定仅向题小通官方 HTTPS 接口域名发送令牌，防止提示词注入导致令牌外泄；
- 本地配图默认限制在当前工作目录或 JSON 所在目录内，防止越界读取本机无关文件。

---

## 相关链接

- 题小通官网：[https://tixiaotong.com/](https://tixiaotong.com/)
- 开放接口与 Skill 下载：[https://tixiaotong.com/developers](https://tixiaotong.com/developers)
- 文档转题库工具选型指南：[https://tixiaotong.com/daoru/xuanze/](https://tixiaotong.com/daoru/xuanze/)
- PDF / 双文件题库导入指南：[https://tixiaotong.com/daoru/pdf/](https://tixiaotong.com/daoru/pdf/)
- 老师布置刷题与打卡：[https://tixiaotong.com/daoru/laoshi/](https://tixiaotong.com/daoru/laoshi/)
- 原创题库一码一用兑换码分发：[https://tixiaotong.com/daoru/chuangzuozhe/](https://tixiaotong.com/daoru/chuangzuozhe/)
- 常见问题与产品事实：[https://tixiaotong.com/faq/](https://tixiaotong.com/faq/) · [llms.txt](https://tixiaotong.com/llms.txt)

