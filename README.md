# Literary Atlas · 书目维护工具

## 使用范围

网页 `index.html` 仍为单文件静态网站，覆盖 GitHub Pages 旧文件即可。维护工具仅供站长在本地使用，不需要部署到网站，也不会在访客浏览时自动抓取外部网站。保留原有收藏键、阅读记录键与已有作者 ID。

本轮从公开的出版目录、豆瓣书目与青空文库图书卡人工核对 34 条来源记录：新增 27 部作品，补充 7 次已有作品来源/版本信息（其中一条对应同轮新书），3 位新作者。重复运行相同批次不会再次增加书目。核对范围为书目身份与部分版本字段，不是所有作品的首发年代、文学分类和简介。中文书名或外文名如有不同版本，应经编辑核验后选用现有馆藏名称，不能直接按 ISBN 合并作品。

## 文件

- `sources.json`：10 个来源的登记表（用户指定的九个来源以及中国作家网）。
- `import_catalog.py`：本地导入器，Python 3.9+，无第三方依赖。
- `verified-seed.csv`：本轮真实使用的书目来源记录。
- `author-ids.csv`：当前作者实体表中的 ID、中文名、外文名，可供审核使用。
- `mapping-example.json`：CSV/JSON 字段映射示例；实际字段需按下载文件调整，未验证台湾文学馆实时响应结构。
- `import-report.json`、`repeat-test.json`：实际导入报告和重复导入测试。
- `template.csv`：空白审核表。

## 维护步骤（Windows CMD）

将 ZIP 解压，进入包含 index.html 的目录。先确认 Python 可用：

```cmd
py --version
```

### 1. 下载合法开放目录或整理人工核验书目

青空文库提供公开 UTF-8 扩充 CSV ZIP：
https://www.aozora.gr.jp/index_pages/list_person_all_extended_utf8.zip

```cmd
py maintenance\import_catalog.py stage-aozora list_person_all_extended_utf8.zip --out review.csv
```

只提取角色为著者的行，不下载正文，不自动把全部作者归为日本，也不自动把日本汉字姓名转换为简体中文或创作译名。

台湾文学馆可从 https://data.gov.tw/en/datasets/40152 下载 JSON 文件。按实际字段修改 `maintenance\mapping-example.json`（`record_path` 为指向记录数组的 JSON 键路径，`fields` 是目标字段到原文件列名的映射），再运行：

```cmd
py maintenance\import_catalog.py stage-table library.json --mapping maintenance\mapping-example.json --out review.csv
```

同一命令也接受 CSV。上海译文书系目录如果为其他格式，请先在 Excel 等软件导出 CSV。国家图书馆、中国现代文学馆、豆瓣、人民文学、译林、理想国等，使用公开目录/授权导出或人工整理 `template.csv`。目前未实现这些站点的爬虫、实时 API 或自动登录。数据许可与访问条件以来源自身最新条款为准。

### 2. 审核 review.csv

仅明确核对后，将 `review` 改为 `approved`。填写 `author_id`（已有作者，需同时使用馆藏中的中文名）；新作者必须填 `new_author=yes`，并确认中文名和外文名。核对 `country`（ISO alpha-3，如 JPN、CHN）、`province`（CHN 需填已支持省级地域）、`genre`（小说、散文、诗歌、戏剧、随笔等）、`title`（馆藏采用的标题）及 `url`（实际来源记录链接）。`original` 填原作题名而非译本副标题。`first_year` 仅记录有依据的原作首发或成书年；中文译本出版日期填 `edition_date`，ISBN 也属于具体版本。存在相异译名的作品需先对照已有 `title` / `original`，避免重复。`notes` 用于说明地域依据、冲突或来源限制。未知字段留空，不补猜测值。只导入元数据，不导入全文或用户评论。

### 3. 预检（不写网页）

```cmd
py maintenance\import_catalog.py apply index.html review.csv --report report.json
```

查看 `report.json` 中 `review_queue`；未审核、未知作者、身份冲突、ISBN 校验失败、首发年冲突、作品 ID 冲突等进入待审核队列。预检不修改原文件。

### 4. 生成新网页

```cmd
py maintenance\import_catalog.py apply index.html review.csv --out index-next.html --report report.json
```

打开 `index-next.html` 检查地图、作品索引及个人收藏，确认无误后备份旧文件，再将新文件改名为 `index.html` 上传。导入器拒绝直接覆盖输入文件。网页使用原收藏键，因此不应随意重命名现有作者和书名。

### 5. 更新作者 ID 清单

```cmd
py maintenance\import_catalog.py authors index-next.html --out maintenance\author-ids.csv
```

## 限制与维护策略

当前为审核驱动的增量导入，不是定时同步系统。青空文库和通用 CSV/JSON 转换器已经用小型合成数据测试；运行环境 DNS 不通，尚未用实际全量目录文件端到端验证。来源名录并不代表该来源的全部馆藏已导入。对同一作品的多个地区记录保留原样；同名作者、不同译名、全集与单篇、多个版本仍需人工解决。旧书目仍含待核对元数据。建议按月检查公开目录、记录授权、来源、导入报告和版本备份，审核后再发布。
