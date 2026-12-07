# 关键实现摘录（impl-digest）

与 `solutions/ValueForge/2346-v1.md` 的「关键实现摘录」一节逐字一致；行号以仓库 `main` 为准。

## 关键实现摘录

## 1. review_pack.py select_guest_outputs()（101–114 行）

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

## 2. review_pack.py changes_requested 分支（296–305 行）

```python
    if result in ("changes_requested", "rejected"):
# …（见 app/services/review_pack.py:296-305）
        for out in items or guest_outputs(db, org_id, project_id, guest.guest_code):
            out.review_status = "draft"
            out.body = {**out.body, "rework_note": note}
            out.version += 1
            out.guest_confirmed = False
            reverted.append(str(out.id))
    db.flush()
    flags = recompute_guest_confirmed(db, org_id=org_id, project_id=project_id)
```

## 3. review_pack.py recompute_guest_confirmed()（321–337 行）

```python
    confirmed_count = sum(1 for g in guests if latest.get(g.id) == "confirmed")
    all_confirmed = bool(guests) and confirmed_count == len(guests)
# …（见 app/services/review_pack.py:323-330）
    for out in rows:
        keep = bool(all_confirmed and out.review_status == "approved")
        out.guest_confirmed = keep
# …（见 app/services/review_pack.py:335-337）
```

## 4. audit_outbound.py · 导入与调用扫描（41–46、52–58 行）

```python
        for name in names:
            if name in ALLOWED:  # urllib.parse only quotes strings, it cannot open anything
                continue
            if name.split(".")[0] in FORBIDDEN_IMPORTS or name in FORBIDDEN_IMPORTS:
                hits.append(f"{rel}: import {name} (line {node.lineno})")
# …（见 scripts/audit_outbound.py:45-58）

    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            label = getattr(node.func, "attr", None) or getattr(node.func, "id", None)
            if label in SENDER_CALLS:
                hits.append(f"{rel}: call {label}() (line {node.lineno})")
# …（见 scripts/audit_outbound.py:57-58）
```

## 5. pdf_builder.py · 页眉与确定性（59、60、67、73 行）

```python
        self.creation_date = datetime.fromtimestamp(int(SOURCE_DATE_EPOCH), tz=timezone.utc)
        self.file_id = lambda: f"<{PDF_FILE_ID}><{PDF_FILE_ID}>"
        self.cell(width * 0.62, 6, f"{pack_mark()} {g.label('separator')} {self.project_title}")
        self.cell(width, 6, f"{g.label('guest')}{g.label('colon')} {self.guest_name}")
```
## 6. run_code_acceptance.py · AC1 与 AC3 断言（91–93、152–157 行）

```python
        check("AC1", "header_mark_present_on_every_page", len(reader.pages), text.count("待嘉宾确认稿"))
        for needle in (GUEST_B["display_name"], GUEST_B_ONLY, UNAPPROVED, THIRD_PARTY):
            check("AC1", f"pdf_text_excludes::{needle}", False, needle in text)
```
```python
        check("AC3", "flagged_equals_approved_rows",
              sum(1 for o in s2["outputs"] if o["review_status"] == "approved"),
              sum(1 for o in s2["outputs"] if o["guest_confirmed"]))
# …（见 scripts/run_code_acceptance.py:155-157）
```