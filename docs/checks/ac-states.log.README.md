# docs/checks/

| 文件 | 内容 | 生成命令 |
| --- | --- | --- |
| `ac-states.log` | 40 条 AC 判据固定字段记录 `AC= CHECK= EXPECTED= ACTUAL= 结果=`，末行 `TOTAL=40 FAILED=0` | `python scripts/run_code_acceptance.py --out docs/checks` |
| `guest-a-pack.pdf` / `guest-a-pack.txt` | 验收脚本当场生成并下载的确认包（嘉宾 G1）及其 pypdf 文本层 | 同上 |
| `impl-digest.md` | 正文「关键实现摘录」逐字副本 + 行号区间 | 手工维护，与正文同步 |
| `verify_digest.py` | 校验摘录每一行在源文件里逐字存在（`checked=45 mismatch=0`） | `python docs/checks/verify_digest.py` |
| `run_pytest.py` / `pytest-junit.xml` / `pytest.log` | 全量用例的真实计数（32 collected / 32 passed / 0 failed / 0 skipped，exit_code=0） | `python docs/checks/run_pytest.py` |
| `audit.log` | 对外通道静态审计（`findings=0`） | `python -m scripts.audit_outbound` |
| `sample-build.log` | 样例 PDF 重现生成的页数/字节数/sha256 | `python -m app.cli build-pack --reset --out samples/guest-review-pack-sample.pdf` |

需要连库的命令用 `TEST_DATABASE_URL` / `DATABASE_URL` 指向 PostgreSQL 16；缺失时 `tests/conftest.py` 整模块 skip 并打印原因，不回落 SQLite。
