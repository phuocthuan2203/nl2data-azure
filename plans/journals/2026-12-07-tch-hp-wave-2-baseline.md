---
title: Tích hợp Wave 2 Baseline
date: 2026-12-07
summary: "Tích hợp các revision Wave 2, xác minh HTTP với model thật và snapshot Financial local."
---

# Tích hợp Wave 2 Baseline

## Diễn biến

Merge đúng các revision được giao; pin dependency và nối API/UI, Run Manager, Baseline, Search và SQL Executor. Smoke qua HTTP dùng Azure OpenAI thật với một chat request, Financial snapshot local và chế độ schema-only.

## Quyết định

Run Manager xác minh và đánh dấu delivery trong cùng transaction với response cuối; test tiêm lỗi persistence xác nhận không công bố result thất bại. Proposed chưa được đăng ký làm engine.

## Tiếp theo

Kiểm chứng hybrid Search, PostgreSQL Azure và các cổng MS-01/MS-02 còn thiếu; xem Work Board và tài liệu startup hiện hành.

> Historical work record — not durable authority. Prefer docs/specs/ADRs for current decisions.
