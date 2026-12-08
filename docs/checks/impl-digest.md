# 关键实现摘录（impl-digest）

本文件是交付正文「关键实现摘录」一节的仓库副本：正文为避开平台对双引号的 HTML 转义，把字符串引号写作单引号；把单引号换回双引号即与本文件逐字相同。行号以仓库 `main` 为准（第 4 轮，2026-12-08）。

## 1. review_pack.py select_guest_outputs()（103–116 行）

```python
def select_guest_outputs(db: Session, org_id: uuid.UUID, project_id: uuid.UUID, guest_code: str):
    """The ONLY rows a pack may render: this guest's rows AND review_status == "approved"."""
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

## 2. review_pack.py changes_requested 分支（297–307 行）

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

## 3. review_pack.py recompute_guest_confirmed()（318–338 行）

```python
    confirmed_count = sum(1 for g in guests if latest.get(g.id) == "confirmed")
    all_confirmed = bool(guests) and confirmed_count == len(guests)
# …（见 app/services/review_pack.py:325-332）
    for out in rows:
        keep = bool(all_confirmed and out.review_status == "approved")
        out.guest_confirmed = keep
# …（见 app/services/review_pack.py:337-338）
```

## 4. audit_outbound.py · 静态导入、动态导入与调用点（47–72、78–82 行）

```python
        if isinstance(node, ast.Import):
            names = [a.name for a in node.names]
        elif isinstance(node, ast.ImportFrom) and node.module:
            names = [node.module]
        for name in names:
            if name in ALLOWED:  # urllib.parse only quotes strings, it cannot open anything
                continue
            if name.split(".")[0] in FORBIDDEN_IMPORTS or name in FORBIDDEN_IMPORTS:
                hits.append(f"{rel}: import {name} (line {node.lineno})")
# …（见 scripts/audit_outbound.py:57-72）
        if getattr(node.func, "id", None) == DYNAMIC_NAME:
            hits.append(f"{rel}: dynamic __import__() (line {node.lineno})")
            continue
        owner = getattr(getattr(node.func, "value", None), "id", None)
        attr = getattr(node.func, "attr", None)
        if owner == "importlib" and attr in DYNAMIC_ATTRS:
            hits.append(f"{rel}: dynamic importlib.{attr}() (line {node.lineno})")
# …（见 scripts/audit_outbound.py:78-82）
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

## 6. run_code_acceptance.py · PDF 文本层与 AC1 排除断言（53–54、99–100 行）

```python
def text_of(data: bytes) -> str:
    return "\n".join(page.extract_text() or "" for page in PdfReader(io.BytesIO(data)).pages)
```

```python
        for needle in (GUEST_B["display_name"], GUEST_B_ONLY, UNAPPROVED, THIRD_PARTY):
            check("AC1", f"pdf_text_excludes::{needle}", False, needle in text)
```

## 7. schemas/guest.py · evidence_key 校验（53–79 行）

```python
    @field_validator("evidence_key")
    @classmethod
    def _evidence_key(cls, value: str | None) -> str | None:
        if value is None:
            return None
        if value != value.strip():
            raise ValueError("evidence_key must not start or end with whitespace")
        if "\\" in value:
            raise ValueError("evidence_key must use / as the only separator")
        if "://" in value:
            raise ValueError("evidence_key must be an object key, not a URL")
        if any(ch in value for ch in "?#%"):
            raise ValueError("evidence_key must not contain ? # or %")
        if value.startswith("/"):
            raise ValueError("evidence_key must be a relative object key, not an absolute path")
        if len(value) > 1 and value[1] == ":":
            raise ValueError("evidence_key must not look like a Windows drive path")
        if any(part in ("", ".", "..") for part in value.split("/")):
            raise ValueError(
                "evidence_key must not contain empty, . or .. segments after normalization"
            )
```

## 8. clock.py · 可固定的时钟（32–49 行）

```python
@contextmanager
def fixed_clock(value: datetime | str) -> Iterator[datetime]:
    """Freeze utcnow() inside the block; nested blocks restore the previous override."""
    global _override
    previous = _override
    _override = _as_utc(value)
    try:
        yield _override
    finally:
        _override = previous


def utcnow() -> datetime:
    """Pinned instant from fixed_clock() / PACK_FIXED_NOW, else the real UTC clock."""
    if _override is not None:
        return _override
    raw = os.environ.get(FIXED_NOW_ENV, "").strip()
    return _as_utc(raw) if raw else datetime.now(timezone.utc)
```

## 9. run_pdf_digest.py · 一键核对两份 PDF（42–57 行）

```python
    sample = "--sample" in sys.argv[1:]
    pdf = SAMPLE if sample else PDF
    size = SAMPLE_BYTES if sample else EXPECTED_BYTES
    expected = SAMPLE_SHA256 if sample else EXPECTED_SHA256
    stamp = SAMPLE_STAMP if sample else EXPECTED_STAMP
# …（见 docs/checks/run_pdf_digest.py:47-51）
    ok_bytes = len(data) == size and digest == expected
    ok_stamp = stamp in text
    print(f"expected_size_bytes={size} expected_sha256={expected}")
    print(f"generated_at_stamp={stamp} present={ok_stamp}")
    print("RESULT=" + ("PASS" if ok_bytes and ok_stamp else "FAIL"))
    return 0 if ok_bytes and ok_stamp else 1
```

## 10. docs_render.py · 四类内容的空列表处理（50–74 行）

```python
def _empty(doc: RenderedDoc) -> None:
    """Marker for an approved row whose payload list carries no item."""
    doc.add("paragraph", g.label("empty"))
```

```python
def _program_intro(doc: RenderedDoc, out: IpOutput) -> None:
    doc.add("heading", section_title("section_intro", out.title))
    body = out.body or {}
    lines = []
    if body.get("summary"):
        lines.append(body["summary"])
    pairs = (
        ("hosts", "hosts"),
        ("recording_date", "recording_date"),
        ("duration", "duration"),
    )
    for key, label_key in pairs:
        value = body.get(key)
        if value:
            lines.append(_line(label_key, value))
    if not lines:
        _empty(doc)
        return
    for line in lines:
        doc.add("paragraph", line)
```

## 11. run_code_acceptance.py · 四类内容的章节与条目断言（61–73、118–124 行）

```python
SECTION_HEADINGS = {
    "program_intro": "一、节目介绍",
    "chapter_timeline": "二、章节时间轴",
    "selected_quotations": "三、入选金句",
    "clip_subtitles": "四、切片字幕文本",
}
SECTION_ITEMS = {
    "program_intro": "主创： 主持人 陈默",
    "chapter_timeline": "06:20 第一段：100 家会员的分层方法",
    "selected_quotations": "· 会员不是收租的对象，是可以互相介绍生意的邻居。",
    "clip_subtitles": "切片 2： 对接会复盘",
}
```

```python
        for kind, heading in SECTION_HEADINGS.items():
            check("AC1", f"pdf_text_contains_section::{kind}", True, heading in text)
        # and one item assertion per class, so the section really carries its payload
        for kind, item in SECTION_ITEMS.items():
            check("AC1", f"pdf_text_contains_item::{kind}", True, item in text)
```

## 12. compare_pack_pdfs.py · 两份 PDF 相差 2 字节的实测（131–140 行）

```python
    base_head, base_stream = split_object(base_objects[4])
    sample_head, sample_stream = split_object(sample_objects[4])
    head_delta = len(sample_head) - len(base_head)
    stream_delta = len(sample_stream) - len(base_stream)
    base_length = re.search(rb"/Length (\d+)", base_head)
    sample_length = re.search(rb"/Length (\d+)", sample_head)
# …（见 docs/checks/compare_pack_pdfs.py:136-140）
    if head_delta + stream_delta != delta:
        problems.append(
            f"object delta {head_delta}+{stream_delta} does not add up to the file delta {delta}"
        )
```
