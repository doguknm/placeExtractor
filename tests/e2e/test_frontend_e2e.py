"""Browser E2E tests for the review SPA (tests lane, Plans/review-frontend-rules/tests.md).

A real uvicorn server serves the real service/static frontend; only the extraction
pipeline and the LLM client are faked (no API keys, no network). Playwright drives
Chromium headless.
"""

import json
import re
import socket
import threading
import time
from datetime import UTC, datetime
from pathlib import Path

import pytest
import uvicorn
from playwright.sync_api import expect

from place_extractor.models import (
    ExtractionResult,
    NormalizedMessage,
    PlaceCandidate,
    ResolvedPlace,
)
from service.app.db import create_review_engine
from service.app.main import create_app
from service.app.settings import ServiceSettings

STATIC_DIR = Path(__file__).parents[2] / "service" / "static"
FAKE_ZIP = ("export.zip", b"PK\x05\x06" + b"\x00" * 18, "application/zip")


def _place(name: str, *, place_id: str | None, comment: str) -> ResolvedPlace:
    return ResolvedPlace(
        candidate=PlaceCandidate(
            name=name,
            category_hint="cafe",
            keywords=["kahve"],
            user_comment=comment,
            confidence=0.8,
            source=NormalizedMessage(
                conversation="Ayşe",
                sender="Ayşe",
                sent_at=datetime(2026, 7, 6, tzinfo=UTC),
                text=comment,
                shared_url=f"https://instagram.com/reel/{name.replace(' ', '')}",
                share_title=name,
            ),
        ),
        provider="fake",
        place_id=place_id,
        resolved_name=name if place_id else None,
        address="Kadıköy, İstanbul" if place_id else None,
        lat=40.99 if place_id else None,
        lng=29.03 if place_id else None,
        resolution_confidence=0.95 if place_id else 0.0,
    )


def _fake_runner(export_path, city_hint=None, rules=None, **kwargs) -> ExtractionResult:
    if city_hint == "FAIL":
        raise RuntimeError("forced pipeline failure for E2E")
    if city_hint == "THREE":
        return ExtractionResult(
            places=[
                _place("Walter's Coffee Roastery", place_id="ChIJ1", comment="Kadıköy'de çok güzel"),
                _place("Gizli Bahçe", place_id=None, comment="sup board kiralanıyor"),
                _place("Ada Kahve", place_id="ChIJ3", comment="sakin bir kose"),
            ]
        )
    return ExtractionResult(
        places=[
            _place("Walter's Coffee Roastery", place_id="ChIJ1", comment="Kadıköy'de çok güzel"),
            _place("Gizli Bahçe", place_id=None, comment="sup board kiralanıyor"),
        ]
    )


class _FakeLLM:
    """One valid rule proposal + one malformed (skipped) proposal."""

    def complete(self, system: str, user: str) -> str:
        return json.dumps(
            {
                "rules": [
                    {
                        "rule_type": "keyword",
                        "pattern": "sup board",
                        "field": "category_hint",
                        "action": "set_category",
                        "value": "beach",
                        "rationale": "Reviewer categorized sup-board mentions as beach areas.",
                    },
                    {"rule_type": "keyword", "pattern": "x", "field": "keywords", "action": "set_category"},
                ]
            }
        )


@pytest.fixture(scope="module")
def server_url(tmp_path_factory):
    tmp = tmp_path_factory.mktemp("e2e")
    settings = ServiceSettings(
        review_db_path=tmp / "review.db",
        upload_dir=tmp / "uploads",
        static_dir=STATIC_DIR,
        service_max_upload_mb=5,
    )
    app = create_app(
        service_settings=settings,
        engine=create_review_engine(settings.review_db_path),
        runner=_fake_runner,
        llm_client_factory=lambda _settings: _FakeLLM(),
    )
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning"))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    deadline = time.time() + 15
    while not server.started:
        if time.time() > deadline:
            raise RuntimeError("uvicorn did not start")
        time.sleep(0.05)
    yield f"http://127.0.0.1:{port}"
    server.should_exit = True
    thread.join(timeout=5)


def _upload_and_wait(page, server_url, city_hint=None):
    page.goto(server_url)
    page.set_input_files(
        "#file-input", files=[{"name": FAKE_ZIP[0], "mimeType": FAKE_ZIP[2], "buffer": FAKE_ZIP[1]}]
    )
    if city_hint:
        page.fill("#city-hint-input", city_hint)
    page.click("#upload-button")


def test_upload_review_edit_suggest_and_approve_flow(server_url, page):
    _upload_and_wait(page, server_url, city_hint="Istanbul")

    # AC1 + AC2: status panel reaches Succeeded via polling, stats render
    expect(page.locator("#status-label")).to_have_text("Succeeded", timeout=15_000)
    expect(page.locator("#stat-extracted")).to_have_text("2")
    expect(page.locator("#stat-resolved")).to_have_text("1")

    # AC3: review table renders one row per place, Turkish text intact (mojibake smoke-check)
    page.click("#view-review-button")
    expect(page.locator("#panel-review")).to_be_visible()
    rows = page.locator("#review-table-body tr")
    expect(rows).to_have_count(2)
    expect(page.locator("#review-table-body")).to_contain_text("Kadıköy'de çok güzel")

    # AC3: edit a cell, blur persists it and marks it edited
    address = page.locator('td[data-field="address"]').first
    address.click()
    address.fill("Moda Sahili, Kadıköy")
    page.locator('td[data-field="place_id"]').first.click()  # focusout -> PATCH
    expect(address).to_have_class(re.compile(r"\bedited-cell\b"))
    expect(page.locator(".toast-success").last).to_contain_text("Change saved")

    # persistence across a full page reload (localStorage rehydration)
    page.reload()
    expect(page.locator("#panel-review")).to_be_visible(timeout=10_000)
    expect(page.locator('td[data-field="address"]').first).to_have_text("Moda Sahili, Kadıköy")

    # AC7: suggest rules from edits -> pending LLM rule appears on Rules tab
    suggest = page.locator("#suggest-rules-button")
    expect(suggest).to_be_enabled()
    suggest.click()
    expect(page.locator("#panel-rules")).to_be_visible(timeout=10_000)
    rule_row = page.locator("#rules-table-body tr", has_text="sup board")
    expect(rule_row).to_have_count(1)
    expect(rule_row.locator(".badge-pending")).to_be_visible()

    # AC5: approve the pending rule in place
    rule_row.get_by_role("button", name="Approve rule: keyword 'sup board'").click()
    expect(
        page.locator("#rules-table-body tr", has_text="sup board").locator(".badge-approved")
    ).to_be_visible(timeout=10_000)

    # AC4: approve batch downloads the contract and clears the session
    page.click("#tab-review")
    with page.expect_download() as download_info:
        page.click("#approve-button")
    assert download_info.value.suggested_filename.startswith("extraction_result_")
    expect(page.locator("#panel-upload")).to_be_visible()
    page.click("#tab-review")
    expect(page.locator("#review-table-body")).to_contain_text("No active review session")
    assert page.evaluate("localStorage.getItem('place_extractor_job_id')") is None


def test_search_filters_rows_and_column_sort_reorders(server_url, page):
    _upload_and_wait(page, server_url, city_hint="THREE")
    expect(page.locator("#status-label")).to_have_text("Succeeded", timeout=15_000)
    page.click("#view-review-button")
    expect(page.locator("#review-table-body tr")).to_have_count(3)

    # AC1: search filters to the row(s) whose user_comment matches
    page.fill("#review-search-input", "sakin bir kose")
    expect(page.locator("#review-table-body tr")).to_have_count(1)
    expect(page.locator("#review-table-body")).to_contain_text("Ada Kahve")

    page.fill("#review-search-input", "")
    expect(page.locator("#review-table-body tr")).to_have_count(3)

    # AC1: clicking the Name header sorts ascending, clicking again reverses
    name_header = page.locator('th[data-sort-key="candidate.name"]')
    name_header.click()
    expect(name_header).to_have_attribute("aria-sort", "ascending")
    first_cell = page.locator('td[data-field="candidate.name"]').first
    expect(first_cell).to_have_text("Ada Kahve")

    name_header.click()
    expect(name_header).to_have_attribute("aria-sort", "descending")
    expect(page.locator('td[data-field="candidate.name"]').first).to_have_text("Walter's Coffee Roastery")


def test_include_checkbox_persists_and_bulk_delete_removes_checked_rows(server_url, page):
    _upload_and_wait(page, server_url, city_hint="THREE")
    expect(page.locator("#status-label")).to_have_text("Succeeded", timeout=15_000)
    page.click("#view-review-button")
    rows = page.locator("#review-table-body tr")
    expect(rows).to_have_count(3)

    # AC2: unchecking a row persists (PATCH) and survives a reload
    first_checkbox = rows.nth(0).locator('input[type="checkbox"]')
    first_checkbox.uncheck()
    expect(page.locator(".toast-success").last).to_be_visible(timeout=10_000)
    page.reload()
    expect(page.locator("#panel-review")).to_be_visible(timeout=10_000)
    expect(page.locator("#review-table-body tr").nth(0).locator('input[type="checkbox"]')).not_to_be_checked()

    # AC4: bulk-delete button disabled with zero checked; enabled otherwise.
    # Row 0 is unchecked from above; rows 1 and 2 remain checked.
    bulk_button = page.locator("#bulk-delete-button")
    expect(bulk_button).to_be_enabled()

    page.on("dialog", lambda dialog: dialog.accept())
    bulk_button.click()
    expect(page.locator("#review-table-body tr")).to_have_count(1, timeout=10_000)
    # The unchecked row (never included in the bulk request) is the one that remains.
    expect(bulk_button).to_be_disabled()


def test_delete_icon_confirm_and_cancel(server_url, page):
    _upload_and_wait(page, server_url)
    expect(page.locator("#status-label")).to_have_text("Succeeded", timeout=15_000)
    page.click("#view-review-button")
    expect(page.locator("#review-table-body tr")).to_have_count(2)

    # Cancelling the confirm dialog leaves the row untouched.
    def dismiss(dialog):
        dialog.dismiss()

    page.on("dialog", dismiss)
    page.locator(".btn-icon-delete").first.click()
    expect(page.locator("#review-table-body tr")).to_have_count(2)
    page.remove_listener("dialog", dismiss)

    # Accepting removes exactly that row.
    page.on("dialog", lambda dialog: dialog.accept())
    page.locator(".btn-icon-delete").first.click()
    expect(page.locator("#review-table-body tr")).to_have_count(1, timeout=10_000)


def test_ingest_accepts_html_single_file(server_url, page):
    page.goto(server_url)
    page.set_input_files(
        "#file-input",
        files=[{"name": "message_1.html", "mimeType": "text/html", "buffer": b"<html></html>"}],
    )
    page.click("#upload-button")
    expect(page.locator("#status-label")).to_have_text("Succeeded", timeout=15_000)


def test_ingest_accepts_md_single_file(server_url, page):
    page.goto(server_url)
    page.set_input_files(
        "#file-input",
        files=[{"name": "aysemMessages.md", "mimeType": "text/markdown", "buffer": b"# hi\n"}],
    )
    page.click("#upload-button")
    expect(page.locator("#status-label")).to_have_text("Succeeded", timeout=15_000)


def test_failed_job_shows_error_banner_not_blank_screen(server_url, page):
    _upload_and_wait(page, server_url, city_hint="FAIL")
    expect(page.locator("#status-label")).to_have_text("Failed", timeout=15_000)
    expect(page.locator("#error-banner")).to_be_visible()
    expect(page.locator("#error-text")).to_contain_text("forced pipeline failure")


def test_manual_rule_form_valid_and_invalid(server_url, page):
    page.goto(server_url)
    page.click("#tab-rules")

    # AC6 valid: keyword rule appears immediately with approved badge
    page.select_option("#rule-type-select", "keyword")
    page.select_option("#rule-action-select", "add_keyword")
    page.fill("#rule-pattern-input", "vegan")
    page.fill("#rule-value-input", "vegan-friendly")
    page.click("#add-rule-form button[type=submit]")
    vegan_row = page.locator("#rules-table-body tr", has_text="vegan")
    expect(vegan_row).to_have_count(1, timeout=10_000)
    expect(vegan_row.locator(".badge-approved")).to_be_visible()

    # AC6 invalid: bad regex -> visible error, no new row
    page.select_option("#rule-type-select", "regex")
    page.select_option("#rule-action-select", "set_category")
    page.fill("#rule-pattern-input", "([unclosed")
    page.fill("#rule-value-input", "beach")
    page.click("#add-rule-form button[type=submit]")
    expect(page.locator(".toast-danger").last).to_contain_text("Invalid regex")
    expect(page.locator("#rules-table-body tr", has_text="([unclosed")).to_have_count(0)


def test_visual_snapshots(server_url, page, tmp_path):
    """Capture screenshots of all three tabs for human visual verification."""
    out = Path(__file__).parents[2] / "Plans" / "review-frontend-rules" / "screenshots"
    out.mkdir(exist_ok=True)

    _upload_and_wait(page, server_url)
    expect(page.locator("#status-label")).to_have_text("Succeeded", timeout=15_000)
    page.screenshot(path=out / "1-upload-status.png", full_page=True)

    page.click("#view-review-button")
    expect(page.locator("#review-table-body tr")).to_have_count(2)
    page.screenshot(path=out / "2-review-table.png", full_page=True)

    page.click("#tab-rules")
    expect(page.locator("#rules-table-body")).not_to_contain_text("Loading rules...")
    page.screenshot(path=out / "3-rules.png", full_page=True)
