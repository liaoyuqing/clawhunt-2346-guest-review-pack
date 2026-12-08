# 关键实现摘录（impl-digest）

本文件是交付正文「关键实现摘录」一节的仓库副本：正文为避开平台对双引号的 HTML 转义，把字符串引号写作单引号；把单引号换回双引号即与本文件逐字相同。行号以仓库 `main` 为准。

## 1. review_pack.py select_guest_outputs()（102–115 行）

```python
def select_guest_outputs(db: Session, org_id: uuid.UUID, project_id: uuid.UUID, guest_code: str):
    stmt = (
        select(IpOutput)
        .where(
            IpOutput.org_id == org_id,
            IpOutput.project_id == project_id,
            IpOutput.guest_code == guest_code,
            IpOutput.review_status == "approved",
            IpOutput.deleted_at.is_(None),
        )
        .order_by(IpOutput.kind, IpOutput.title)
    )
    return list(db.scalars(stmt))
```

## 2. review_pack.py changes_requested 分支（296–306 行）

```python
    reverted: list[str] = []
    if result == "changes_requested":
        # only changes_requested sends rows back for rework; rejected is recorded as-is
        for out in items or guest_outputs(db, org_id, project_id, guest.guest_code):
            out.review_status = "draft"
            out.body = {**out.body, "rework_note": note}
            out.version += 1
            out.guest_confirmed = False
            reverted.append(str(out.id))
    db.flush()
    flags = recompute_guest_confirmed(db, org_id=org_id, project_id=project_id)
```

## 3. review_pack.py recompute_guest_confirmed()（317–337 行）

```python
    confirmed_count = sum(1 for g in guests if latest.get(g.id) == "confirmed")
    all_confirmed = bool(guests) and confirmed_count == len(guests)
# …（见 app/services/review_pack.py:324-331）
    for out in rows:
        keep = bool(all_confirmed and out.review_status == "approved")
        out.guest_confirmed = keep
# …（见 app/services/review_pack.py:336-337）
```

## 4. audit_outbound.py · 导入与调用扫描（41–45、53–56 行）

```python
        for name in names:
            if name in ALLOWED:  # urllib.parse only quotes strings, it cannot open anything
                continue
            if name.split(".")[0] in FORBIDDEN_IMPORTS or name in FORBIDDEN_IMPORTS:
                hits.append(f"{rel}: import {name} (line {node.lineno})")
# …（见 scripts/audit_outbound.py:46-52）
    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            label = getattr(node.func, "attr", None) or getattr(node.func, "id", None)
            if label in SENDER_CALLS:
                hits.append(f"{rel}: call {label}() (line {node.lineno})")
```

## 5. pdf_builder.py · 确定性（59–60 行）

```python
        self.creation_date = datetime.fromtimestamp(int(SOURCE_DATE_EPOCH), tz=timezone.utc)
        self.file_id = lambda: f"<{PDF_FILE_ID}><{PDF_FILE_ID}>"
```

## 6. run_code_acceptance.py · PDF 文本层与 AC1 排除断言（64–65、110–111 行）

```python
def text_of(data: bytes) -> str:
    return "\n".join(page.extract_text() or "" for page in PdfReader(io.BytesIO(data)).pages)
```

```python
        for needle in (GUEST_B["display_name"], GUEST_B_ONLY, UNAPPROVED, THIRD_PARTY):
            check("AC1", f"pdf_text_excludes::{needle}", False, needle in text)
```

## 7. schemas/guest.py · evidence_key 校验（53–68 行）

```python
    @field_validator("evidence_key")
    @classmethod
    def _evidence_key(cls, value: str | None) -> str | None:
        if value is None:
            return None
        if value != value.strip():
            raise ValueError("evidence_key must not start or end with whitespace")
        if value.startswith("/"):
            raise ValueError("evidence_key must be a relative object key, not an absolute path")
# …（见 app/schemas/guest.py:62-65）
        if any(part in ("", ".", "..") for part in value.split("/")):
            raise ValueError("evidence_key must not contain empty, . or .. path segments")
        if _OBJECT_KEY.match(value) is None:
```
