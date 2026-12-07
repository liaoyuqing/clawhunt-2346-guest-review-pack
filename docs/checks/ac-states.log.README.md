# docs/checks/

| 文件 | 内容 | 生成命令 |
| --- | --- | --- |
| `ac-states.log` | 40 条 AC 判据固定字段记录 `AC= CHECK= EXPECTED= ACTUAL= 结果=`，末行 `TOTAL=40 FAILED=0` | `python scripts/run_code_acceptance.py --out docs/checks` |
| `guest-a-pack.pdf` | 验收脚本当场生成并下载的确认包（嘉宾 G1） | 同上 |
| `guest-a-pack.txt` | 上述 PDF 的文本层（pypdf 抽取），用于核对包含/不包含 | 同上 |
| `impl-digest.md` | 正文「关键实现摘录」逐字副本 + 行号区间 | 手工维护，与正文同步 |
| `pytest.log` | 全量用例输出（32 passed，退出码 0） | `python -m pytest -q` |
| `audit.log` | 对外通道静态审计（`findings=0`） | `python -m scripts.audit_outbound` |
| `sample-build.log` | 样例 PDF 重现生成的页数/字节数/sha256 | `python -m app.cli build-pack --reset --out samples/guest-review-pack-sample.pdf` |

除 UNIT 类用例外都需要 `TEST_DATABASE_URL` 指向 PostgreSQL 16；缺失时 `tests/conftest.py` 整模块 skip 并打印原因，不回落 SQLite。