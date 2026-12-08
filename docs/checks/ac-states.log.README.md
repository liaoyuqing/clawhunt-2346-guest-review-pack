# docs/checks/

| 文件 | 内容 | 生成命令 |
| --- | --- | --- |
| `ac-states.log` | 42 条 AC 判据固定字段记录 `AC= CHECK= EXPECTED= ACTUAL= 结果=`，末行 `TOTAL=42 FAILED=0`；验收驱动用 `PACK_FIXED_NOW` 把 `app/services/clock.py` 钉在 2026-12-07 17:08 UTC，PDF 因此逐字节可复现；记录对应的是**验收判据 PDF**（`guest-a-pack.pdf`，页眉 2026-12-07 17:08 UTC，40972 字节 / `323c02e2…`），与样例产物不是同一份 | `python scripts/run_code_acceptance.py --out docs/checks` |
| `acceptance-run.log` | 同一次验收的完整 PASS/FAIL 明细（与 `ac-states.log` 同源，脚本以 UTF-8 直写） | `python scripts/run_code_acceptance.py --out docs/checks --log docs/checks/acceptance-run.log` |
| `guest-a-pack.pdf` / `guest-a-pack.txt` | 验收判据 PDF：验收脚本当场生成并下载的确认包（嘉宾 G1）及其 pypdf 文本层；页眉 `2026-12-07 17:08 UTC`，40972 字节 | 同上 |
| `impl-digest.md` | 正文「关键实现摘录」逐字副本 + 行号区间（9 节，含 clock.py 与审计动态导入） | 手工维护，与正文同步 |
| `verify_digest.py` | 校验摘录每一行在源文件里逐字存在（`checked=99 mismatch=0`） | `python docs/checks/verify_digest.py` |
| `run_pytest.py` / `pytest-junit.xml` / `pytest.log` | 全量用例的真实计数（45 collected / 45 passed / 0 failed / 0 skipped，exit_code=0） | `python docs/checks/run_pytest.py` |
| `audit.log` | 对外通道静态审计：静态导入 2 种 + 动态导入 2 种 + 调用点，`forbidden_imports=27`、`findings=0` | `python -m scripts.audit_outbound` |
| `pdf-digest.log` | 不连库、不改系统时钟核对两份已提交 PDF，各一段：验收判据 `guest-a-pack.pdf` 40972 字节 / `323c02e2…80bd1a59` / 页眉 2026-12-07 17:08 UTC；样例 `samples/guest-review-pack-sample.pdf` 40974 字节 / `9b61f955…a02d38` / 页眉 2026-12-08 02:30 UTC | `python docs/checks/run_pdf_digest.py` 与 `python docs/checks/run_pdf_digest.py --sample` |
| `sample-build.log` | 样例产物 `samples/guest-review-pack-sample.pdf` 的重现记录（1 页 / 40974 字节 / `9b61f955…a02d38` / 页眉 2026-12-08 02:30 UTC，取自 `app/demo_data.py` 的 `SAMPLE_GENERATED_AT`） | `python -m app.cli build-pack --reset --out samples/guest-review-pack-sample.pdf` |

需要连库的命令用 `TEST_DATABASE_URL` / `DATABASE_URL` 指向 PostgreSQL 16；缺失时 `tests/conftest.py` 整模块 skip 并打印原因，不回落 SQLite。
