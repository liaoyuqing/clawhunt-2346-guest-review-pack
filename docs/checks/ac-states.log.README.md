# docs/checks/

| 文件 | 内容 | 生成命令 |
| --- | --- | --- |
| `ac-states.log` | 40 条 AC 判据的固定字段记录：`AC= CHECK= EXPECTED= ACTUAL= 结果=`，末行 `TOTAL=40 FAILED=0` | `python scripts/run_code_acceptance.py --out docs/checks` |
| `guest-a-pack.pdf` | 验收脚本当场生成并下载到的确认包（嘉宾 G1），与 `samples/` 下的样例同为 1 页 | 同上 |
| `guest-a-pack.txt` | 上一步 PDF 的文本层抽取结果（pypdf），用于核对「包含 / 不包含」 | 同上 |
| `pytest.log` | 全量用例输出（36 passed） | `python -m pytest -q` |
| `audit.log` | 对外通道静态审计 | `python -m scripts.audit_outbound` |
| `sample-build.log` | 样例 PDF 重现生成的输出（页数、字节数、sha256） | `python -m app.cli build-pack --reset --out samples/guest-review-pack-sample.pdf` |

所有命令都需要 `TEST_DATABASE_URL` 指向 PostgreSQL 16（用例库），示例见仓库根 README。
