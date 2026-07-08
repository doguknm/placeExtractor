import json
import zipfile

from place_extractor.parsers.instagram_json import InstagramJsonParser

from ..conftest import FIXTURE_EXPORT


def test_parses_fixture_and_fixes_turkish_mojibake():
    messages, errors = InstagramJsonParser().parse(FIXTURE_EXPORT)
    assert errors == []
    # 3 raw messages, "ok" is below the min-text threshold and has no share
    assert len(messages) == 2

    share_msg, text_msg = messages  # sorted ascending by sent_at
    assert share_msg.sender == "Ayşe"
    assert share_msg.conversation == "Ayşe"
    assert share_msg.shared_url == "https://www.instagram.com/reel/ABC123/"
    assert share_msg.share_title == "Kadıköy'de harika bir kahveci"
    assert share_msg.text == "Burayı kesin gidelim, çok güzel gözüküyor"
    assert text_msg.sender == "Doğukan"
    assert text_msg.text == "Walter's Coffee Roastery deniyor sanırım"
    assert share_msg.sent_at < text_msg.sent_at


def test_parses_zip_export(tmp_path):
    zip_path = tmp_path / "export.zip"
    with zipfile.ZipFile(zip_path, "w") as zf:
        for file in FIXTURE_EXPORT.glob("**/*.json"):
            zf.write(file, file.relative_to(FIXTURE_EXPORT))
    messages, errors = InstagramJsonParser().parse(zip_path)
    assert errors == []
    assert len(messages) == 2


def test_broken_file_becomes_stage_error_not_crash(tmp_path):
    thread = tmp_path / "messages" / "inbox" / "broken"
    thread.mkdir(parents=True)
    (thread / "message_1.json").write_text("{not json", encoding="utf-8")
    good = tmp_path / "messages" / "inbox" / "good"
    good.mkdir(parents=True)
    (good / "message_1.json").write_text(
        json.dumps(
            {
                "title": "good",
                "messages": [
                    {"sender_name": "a", "timestamp_ms": 1, "content": "some place tip"}
                ],
            }
        ),
        encoding="utf-8",
    )
    messages, errors = InstagramJsonParser().parse(tmp_path)
    assert len(messages) == 1
    assert len(errors) == 1
    assert errors[0].stage == "parse"
    assert "broken" in errors[0].item


def test_files_outside_inbox_are_ignored(tmp_path):
    other = tmp_path / "messages" / "message_requests" / "x"
    other.mkdir(parents=True)
    (other / "message_1.json").write_text(
        json.dumps({"title": "t", "messages": [{"sender_name": "a", "timestamp_ms": 1, "content": "hello there"}]}),
        encoding="utf-8",
    )
    messages, errors = InstagramJsonParser().parse(tmp_path)
    assert messages == []
    assert errors == []
