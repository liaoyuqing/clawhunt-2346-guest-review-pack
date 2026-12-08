# docs/checks/

| 文件 | 内容 | 生成命令 |
| --- | --- | --- |
| `ac-states.log` | 54 条 AC 判据固定字段记录 `AC= CHECK= EXPECTED= ACTUAL= 结果=`，末行 `TOTAL=54 FAILED=0`；验收驱动用 `PACK_FIXED_NOW` 把 `app/services/clock.py` 钉在 2026-12-07 17:08 UTC，PDF 因此逐字节可复现；记录对应的是**验收基准 PDF**（`guest-a-pack.pdf`，页眉 2026-12-07 17:08 UTC，40972 字节 / `323c02e2…`），与样例产物不是同一份 | `python scripts/run_code_acceptance.py --out docs/checks` |
| `acceptance-run.log` | 同一次验收的完整 PASS/FAIL 明细（与 `ac-states.log` 同源，脚本以 UTF-8 直写） | `python scripts/run_code_acceptance.py --out docs/checks --log docs/checks/acceptance-run.log` |
| `guest-a-pack.pdf` / `guest-a-pack.txt` | **验收基准 PDF**：验收脚本当场生成并下载的确认包（嘉宾 G1）及其 pypdf 文本层；页眉 `2026-12-07 17:08 UTC`，40972 字节 | 同上 |
| `impl-digest.md` | 正文「关键实现摘录」逐字副本 + 行号区间 | 手工维护，与正文同步 |
| `verify_digest.py` | 校验摘录每一行在源文件里逐字存在 | `python docs/checks/verify_digest.py` |
| `run_pytest.py` / `pytest-junit.xml` / `pytest.log` | 全量用例的真实计数（55 collected / 55 passed / 0 failed / 0 skipped，exit_code=0；确认包 17 / 确认状态 21 / 无外发 9 / 对象存储 8） | `python docs/checks/run_pytest.py` |
| `audit.log` | 对外通道静态审计：静态导入 2 种 + 动态导入 2 种 + 调用点，`forbidden_imports=27`、`sender_call_names=12`、`findings=0` | `python -m scripts.audit_outbound` |
| `pdf-digest.log` | 三段记录：①验收基准 `guest-a-pack.pdf` 40972 字节 / `323c02e2…80bd1a59` / 页眉 2026-12-07 17:08 UTC；②样例 `samples/guest-review-pack-sample.pdf` 40974 字节 / `9b61f955…a02d38` / 页眉 2026-12-08 02:30 UTC；③两份 PDF 相差 2 字节的确切来源（见下） | `python docs/checks/run_pdf_digest.py`、`python docs/checks/run_pdf_digest.py --sample`、`python docs/checks/compare_pack_pdfs.py` |
| `compare_pack_pdfs.py` | 逐字节解释两份 PDF 为什么差 2 字节：20 个对象里只有 4（页面内容流）不同；解压后 51 行里只有 1 行不同（页眉时刻）；文本层正文逐行相同；字节账目 = 1（对象字典 `/Length` 多一位）+ 1（deflate 流多一字节）；`/CreationDate` 与 trailer `/ID` 两份完全一致 | `python docs/checks/compare_pack_pdfs.py` |
| `sample-build.log` | 样例产物 `samples/guest-review-pack-sample.pdf` 的重现记录（1 页 / 40974 字节 / `9b61f955…a02d38` / 页眉 2026-12-08 02:30 UTC，取自 `app/demo_data.py` 的 `SAMPLE_GENERATED_AT`） | `python -m app.cli build-pack --reset --out samples/guest-review-pack-sample.pdf` |

## 两份 PDF：哪一份是验收基准

- **验收基准 = `docs/checks/guest-a-pack.pdf`**（默认模式 `python docs/checks/run_pdf_digest.py` 校验它）。它是验收驱动自己渲染出来的那一份，`PACK_FIXED_NOW` 钉死时钟，所以重跑验收会逐字节重现它；工单 AC1「附样例 PDF」的判定以它为准。
- **交付样例 = `samples/guest-review-pack-sample.pdf`**（`--sample` 模式校验它），给买方直接打开看确认包长什么样，取 `app/demo_data.py` 的 `SAMPLE_GENERATED_AT`。
- 两份相差 2 字节（40972 / 40974）**不是同一份文件的两种说法**，而是两份页眉时刻不同的产物。差在哪里由 `compare_pack_pdfs.py` 实测给出：只有页面内容流对象不同，解压后只有页眉那一行不同（生成时刻 17:08 对 02:30），文本层其余 26 行逐行相同；字节账目是 1（对象字典 `/Length` 从 999 变 1000 多一位）+ 1（deflate 压缩流多一字节）；两份的 `/CreationDate`（D:20250101000000Z）与 trailer `/ID` 完全一致，所以差异既不来自数据也不来自逻辑。

需要连库的命令用 `TEST_DATABASE_URL` / `DATABASE_URL` 指向 PostgreSQL 16；缺失时 `tests/conftest.py` 整模块 skip 并打印原因，不回落 SQLite。
