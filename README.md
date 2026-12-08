# 嘉宾确认包 PDF 生成与确认结果登记（IP-027）

后端服务：FastAPI + SQLAlchemy 2 + Alembic，PostgreSQL 16。两个业务接口：

| 方法 | 路径 | 作用 |
| --- | --- | --- |
| POST | `/api/ip/projects/{project_id}/guest-review-packs` | 为**一位**嘉宾生成确认包 PDF（只用 `review_status=approved` 的产出），存对象存储并签发 1 小时签名链接 |
| POST | `/api/ip/projects/{project_id}/guest-confirmations` | 登记嘉宾确认结果（`confirmed` / `changes_requested` / `rejected`）并推进状态机 |
| GET | `/api/ip/projects/{project_id}/guest-review-state` | 只读台账（嘉宾最新结果、每个产出的 `review_status` 与 `guest_confirmed`） |
| GET | `/api/ip/guest-review-packs/download` | 签名链接下载入口（篡改 403、过期 410、缺失 404） |
| GET | `/api/health` | 健康检查（返回 `{"status":"ok"}` 与数据库版本） |

## 状态机（写死在代码里，有专门用例）

1. `confirmed`：只接受本嘉宾名下的产出条目；项目内**所有**活跃嘉宾的最新结果都是 `confirmed` 时，
   才把本项目 `review_status=approved` 的 `ip_outputs.guest_confirmed` 置 `true`；只确认了一位时全部仍为 `false`。
2. `changes_requested`：把**被点名**的产出 `review_status` 回到 `draft`、`version + 1`、
   修改意见写进 `body.rework_note`、`guest_confirmed=false`；未点名的产出不动。
   `changes_requested` 必须至少点名一条；`rejected` 只登记结果，不改任何产出的
   `review_status` 与 `version`（工单没要求，按字面口径实现）。
3. 打回后再次生成确认包，被退回的产出不会再出现（因为已不是 `approved`）。

## 安装与运行

```bash
python -m venv .venv && . .venv/Scripts/activate      # Windows PowerShell: .venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

配置全部来自环境变量（`.env.example` 列出了全部键，示例里口令一律写 `<password>`）：

```bash
export DATABASE_URL="postgresql+psycopg://<user>:<password>@<db-host>:<db-port>/<database>"
export APP_ORG_ID=... APP_SITE_ID=... APP_CREATED_BY=...     # 租户与操作人（真实部署由鉴权中间件给出）
export STORAGE_BACKEND=local STORAGE_LOCAL_ROOT=./var/storage
export SIGNED_URL_TTL_SECONDS=3600
python -m alembic upgrade head
python -m app.cli seed                                        # 写入虚构演示数据（固定 UUID）
python -m uvicorn app.main:app --port 8000                    # 监听本机 8000 端口
```

预期输出：`alembic upgrade head` 退出版本 `0001_guest_review`；`seed` 打印
`{'project_id': ..., 'guests': 2, 'outputs': 7}`；`uvicorn` 启动后 `/api/docs` 可见三条业务路由。

## 测试

```bash
export TEST_DATABASE_URL="postgresql+psycopg://<user>:<password>@<db-host>:<db-port>/<database>"
python -m pytest -q
```

`tests/conftest.py` **只**读取 `TEST_DATABASE_URL`：没有该变量时整个测试模块 `skip` 并打印原因，
不会退回 SQLite（本单用到的 JSONB、部分唯一索引、timestamptz 都与 SQLite 语义不同）。
测试会话开始时 DROP 本单六张表再跑 `alembic upgrade head`，结束时再 DROP，库里不留垃圾。

用例按验收面分四组：`tests/test_guest_review_pack.py`（确认包，四类内容各有章节断言与条目断言，
另有两类「某类没有 approved 行」与「approved 行条目为空」的用例）、`tests/test_confirmation_state.py`
（确认登记状态机）、`tests/test_no_outbound_channel.py`（无对外通道）、`tests/test_storage_signed_link.py`
（签名链接）。证据目录 `docs/checks/` 另有一套不依赖测试框架的复跑脚本：

```bash
python scripts/run_code_acceptance.py --out docs/checks   # 走真实 ASGI 的逐条 AC 判据
python -m scripts.audit_outbound                          # 对外通道静态审计
python docs/checks/verify_digest.py                       # 摘录与源码逐字一致
python docs/checks/run_pdf_digest.py                      # 校验验收基准 PDF
python docs/checks/run_pdf_digest.py --sample             # 校验交付样例 PDF
python docs/checks/compare_pack_pdfs.py                   # 两份 PDF 相差 2 字节的确切来源
```

## PDF 生成

- 引擎 fpdf2 2.8.2（纯 Python，离线），字体用 `app/assets/fonts/` 里的 TrueType 子集（随仓库提交），
  构建与运行**都不联网下载字体**。
- 页眉固定为「待嘉宾确认稿 ｜ <项目名>」并标注「生成时间 YYYY-MM-DD HH:MM UTC」和第二行「嘉宾：<姓名>」，页脚「第 N 页」。
- **确认包内容分四类**，与工单一致：一、节目介绍；二、章节时间轴；三、入选金句；四、切片字幕文本。
  章节标题是模板常量（`app/services/pdf_glyphs.py`），四类各由一条 `approved` 的 `ip_outputs` 渲染：
  `program_intro` / `chapter_timeline` / `selected_quotations` / `clip_subtitles`（`app/services/docs_render.py`）。
  - 某类没有 `approved` 行时**该章节整节不渲染**，其余三类照常渲染（用例
    `test_class_without_approved_row_is_absent_and_the_others_stay`）。
  - 某类有 `approved` 行但条目列表为空时，该章节照常渲染标题 + 「本次无该项目产出」标记，
    便于确认人区分「这一类没有内容」和「这一类根本没产出」（用例
    `test_approved_row_with_empty_payload_prints_the_no_item_marker`）。
- 版面确定性：`SOURCE_DATE_EPOCH` 固定 `/Info CreationDate`，`PDF_FILE_ID` 固定 trailer `/ID`，
  页眉的生成时间由 `app/services/clock.py` 提供（默认真实 UTC，设 `PACK_FIXED_NOW` 或用
  `clock.fixed_clock()` 才冻结），章节按 `kind` → `title` 排序，因此同一输入两次生成的字节完全一致
  （有用例断言 sha256 相同）。
- 重新生成字体子集（只有换字体时才需要；需要 fonttools）：
  `python tools/build_pdf_font.py <regular.ttf-or-ttc> <bold.ttf-or-ttc>`，再 `python tools/shape_pdf_fonts.py`。
  字体来源必须是有嵌入许可的字体，本仓库不附带字体许可证说明，部署方自行确认授权。
- 样例：`samples/guest-review-pack-sample.pdf`（1 页，40974 字节），重现命令
  `python -m app.cli build-pack --out samples/guest-review-pack-sample.pdf`。

### 两份 PDF 的关系（哪一份是验收基准）

仓库里有两份确认包 PDF，是**两份不同产物**，不是同一份文件的两种说法：

| 角色 | 文件 | 生成方式 | 页眉时刻 | 字节 / sha256 | 一键校验命令 |
| --- | --- | --- | --- | --- | --- |
| **验收基准** | `docs/checks/guest-a-pack.pdf` | 验收驱动自己渲染，`PACK_FIXED_NOW` 钉死时钟 | 2026-12-07 17:08 UTC | 40972 / `323c02e2…80bd1a59` | `python docs/checks/run_pdf_digest.py` |
| 交付样例 | `samples/guest-review-pack-sample.pdf` | `python -m app.cli build-pack`，取 `app/demo_data.py` 的 `SAMPLE_GENERATED_AT` | 2026-12-08 02:30 UTC | 40974 / `9b61f955…a02d38` | `python docs/checks/run_pdf_digest.py --sample` |

工单 AC1「附样例 PDF」的判定**以验收基准为准**：它是验收流程当场产出的那一份，重跑验收会逐字节重现。
两份相差 2 字节的确切来源由 `python docs/checks/compare_pack_pdfs.py` 实测给出（不连库、不改时钟）：
20 个 PDF 对象里只有 4（页面内容流）不同；解压后 51 行里只有 1 行不同，即页眉的生成时刻；
文本层其余 26 行逐行相同；字节账目是 1（对象字典 `/Length` 从 999 变 1000，多一位）+ 1（deflate 压缩流多一字节）；
两份的 `/CreationDate` 与 trailer `/ID` 完全一致，所以差异既不来自数据也不来自逻辑。

## 对象存储对接点

`app/storage/base.py` 定义 `ObjectStorage`：

```python
class ObjectStorage:
    def for_org(self, org_id) -> "ObjectStorage": ...          # 只可达 org/<org_id>/ 下的对象
    def put(self, key: str, data: bytes, content_type: str) -> StoredObject: ...
    def sign(self, key: str, ttl_seconds: int) -> SignedLink: ...   # SignedLink.expires_in / expires_at / url
    def open(self, query: str) -> tuple[str, bytes]: ...            # 校验签名与过期
```

`app/storage/local.py` 是本地文件实现（签名是 HMAC + 过期时间戳），用于本单验收。
接真实对象存储时**只需要**再实现一个类并通过 `create_app(settings, storage=...)` 注入，
`sign()` 换成 OSS/COS/MinIO 的预签名 URL（TTL 仍传 3600），业务代码与用例不用改。
本实现没有引入任何云厂商 SDK，也没有向后发送数据的第三方 SDK。

## 不对外发送（硬约束）

`app/` 下没有任何邮件/短信/IM/HTTP 客户端模块：`smtplib`、`email`、`requests`、`httpx`、`urllib.request`、
`http.client`、`socket`、`twilio`、`sendgrid` 等都不被导入，也没有 `sendmail`/`send_message`/`urlopen` 之类的调用点。
`tests/test_no_outbound_channel.py` 用 AST 静态扫描 + 运行时「socket 一律拒绝仍能建包」双重断言。
确认包离开系统只有一条路：人从签名链接下载。

## 依赖的其他工单 / 接口桩

- 产出数据（`ip_outputs`）本应由上游「内容生产」工单写入；本仓库内置虚构演示数据 `app/demo_data.py` 与
  `python -m app.cli seed` 作为**接口桩**，字段结构按工单约定（`kind` 四类 + `review_status` + `body` JSONB），
  上游只需按同样结构写入即可，无需改本单代码。
- 鉴权：真实部署由平台中间件注入 org/site/操作人；本单从 `APP_ORG_ID` / `APP_SITE_ID` / `APP_CREATED_BY` 读取，
  所有写入行仍带 `org_id`、`site_id`、`created_by`。
- 未接 Redis：本单没有需要跨进程共享的状态，未引入缓存。
