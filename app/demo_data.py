"""Deterministic fictional demo data (no real person or company anywhere).

Used by tests, the evidence driver and `python -m app.cli`. Every UUID and timestamp here is
a constant, which is what makes the sample PDF identical between runs.
"""
from __future__ import annotations

import os
import uuid
from datetime import datetime, timezone

from app.core.ids import stable_uuid

# Only the three demo ids are read here; DATABASE_URL is not needed to import this module.
ORG_ID = uuid.UUID(os.environ.get("APP_ORG_ID", "00000000-0000-0000-0000-00000000a001"))
SITE_ID = uuid.UUID(os.environ.get("APP_SITE_ID", "00000000-0000-0000-0000-00000000a002"))
CREATOR_ID = uuid.UUID(os.environ.get("APP_CREATED_BY", "00000000-0000-0000-0000-00000000a003"))

PROJECT_ID = stable_uuid("project", "2346", "demo")
PROJECT_TITLE = "第 12 期：产业会员空间里的资源连接"

GUEST_A = {
    "id": stable_uuid("guest", "2346", "G1"),
    "code": "G1",
    "display_name": "林晚舟",
    "sort_order": 1,
}
GUEST_B = {
    "id": stable_uuid("guest", "2346", "G2"),
    "code": "G2",
    "display_name": "沈知衡",
    "sort_order": 2,
}
GUESTS = [GUEST_A, GUEST_B]

SAMPLE_GENERATED_AT = datetime(2026, 12, 8, 2, 30, tzinfo=timezone.utc)

# Guards that keep the pack assertions meaningful: the document must NOT contain these.
GUEST_B_ONLY = "嘉宾二从供应链角度补充了会员空间的服务边界。"
UNAPPROVED = "供应链服务商看会员空间，先看它有没有稳定的月度订单池。"
THIRD_PARTY = "第三方平台合作方 周岑"


def _out(guest: dict, kind: str, title: str, body: dict, status: str) -> dict:
    return {
        "id": stable_uuid("output", "2346", guest["code"], kind),
        "org_id": ORG_ID,
        "site_id": SITE_ID,
        "created_by": CREATOR_ID,
        "project_id": PROJECT_ID,
        "guest_code": guest["code"],
        "kind": kind,
        "title": title,
        "body": body,
        "review_status": status,
        "guest_confirmed": False,
        "version": 1,
    }


OUTPUTS = [
    _out(
        GUEST_A,
        "program_intro",
        "节目介绍",
        {
            "summary": (
                "本期围绕商务会员空间的真实运营场景，讨论如何在一年内把 100 家会员企业"
                "从场地使用者变成资源交换者，并复盘两次不成功的资源对接活动。"
            ),
            "hosts": "主持人 陈默",
            "recording_date": "2026-12-01",
            "duration": "58 分钟",
        },
        "approved",
    ),
    _out(
        GUEST_A,
        "chapter_timeline",
        "章节时间轴",
        {
            "chapters": [
                {"ts": "00:00", "title": "开场：为什么会员空间要做资源连接"},
                {"ts": "06:20", "title": "第一段：100 家会员的分层方法"},
                {"ts": "21:45", "title": "第二段：两次对接会的复盘"},
                {"ts": "38:10", "title": "结尾：明年的三件小事"},
            ]
        },
        "approved",
    ),
    _out(
        GUEST_A,
        "selected_quotations",
        "入选金句",
        {
            "quotes": [
                {
                    "text": "会员不是收租的对象，是可以互相介绍生意的邻居。",
                    "source": "06:20 第一段",
                },
                {
                    "text": "对接会办不成的根本原因，是我们没见过会员的真实订单。",
                    "source": "21:45 第二段",
                },
            ]
        },
        "approved",
    ),
    _out(
        GUEST_A,
        "clip_subtitles",
        "切片字幕文本",
        {
            "slides": [
                {
                    "idx": 1,
                    "title": "会员分层",
                    "subtitles": [
                        {"t": "00:00", "text": "我们先把 100 家会员按订单频次分成三档。"},
                        {"t": "00:07", "text": "高频的那一档，其实不到二十家。"},
                    ],
                },
                {
                    "idx": 2,
                    "title": "对接会复盘",
                    "subtitles": [
                        {"t": "00:00", "text": "第一次对接会来了四十个人，成交为零。"},
                        {"t": "00:09", "text": "原因是我们把方向和需求写得太笼统。"},
                    ],
                },
            ]
        },
        "approved",
    ),
    _out(
        GUEST_B,
        "program_intro",
        "节目介绍",
        {
            "summary": GUEST_B_ONLY,
            "hosts": "主持人 陈默",
            "recording_date": "2026-12-01",
            "duration": "58 分钟",
        },
        "approved",
    ),
    _out(
        GUEST_B,
        "selected_quotations",
        "入选金句",
        {
            "quotes": [
                {
                    "text": UNAPPROVED,
                    "source": "32:05",
                }
            ]
        },
        "pending_guest",
    ),
    _out(
        GUEST_B,
        "clip_subtitles",
        "切片字幕文本",
        {
            "slides": [
                {
                    "idx": 1,
                    "title": "订单池",
                    "subtitles": [
                        {"t": "00:00", "text": "没有订单池，服务商就不愿意进来。"},
                    ],
                }
            ]
        },
        "draft",
    ),
]

