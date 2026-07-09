from datetime import datetime, timezone

from place_extractor.parsers.instagram_md import InstagramMdParser


def _md() -> str:
    return (
        "\n\n# \n\n"
        "aysem\n\n"
        "7 Temmuz 2026 tarihinde oluşturuldu  \n"
        "veri dönemi bilgisi\n\n"
        "## \n\n"
        "aysem\n\n"
        "---\n\n"
        "aysem bir dosya eki gönderdi.  \n"
        "Walter's Coffee Roastery'de harika bir köşe buldum ☕  \n"
        "walterscoffee  \n"
        "[https://www.instagram.com/reel/ABC123/?id=1](https://www.instagram.com/reel/ABC123/?id=1)  \n"
        "Tem 07, 2026 11:56 am\n\n"
        "## \n\n"
        "Doğukan\n\n"
        "---\n\n"
        "Burayı kesin gidelim, çok güzel gözüküyor  \n"
        "Tem 07, 2026 3:05 am\n\n"
        "## \n\n"
        "aysem\n\n"
        "---\n\n"
        "Liked a message  \n"
        "Tem 06, 2026 1:28 pm\n\n"
        "## \n\n"
        "Doğukan\n\n"
        "---\n\n"
        "Bir dosya eki gönderdin.  \n"
        "keepinno13  \n"
        "[https://www.instagram.com/p/XYZ789/?carousel_share_child_media_id=1](https://www.instagram.com/p/XYZ789/?carousel_share_child_media_id=1)  \n"
        "❤aysem  \n"
        "Tem 06, 2026 12:24 am\n"
    )


def test_parses_single_md_file_into_normalized_messages(tmp_path):
    file = tmp_path / "aysemMessages.md"
    file.write_text(_md(), encoding="utf-8")

    messages, errors = InstagramMdParser().parse(file)

    assert errors == []
    # "Liked a message" and the caption-less carousel share are both filtered
    # out (no text, no meaningful caption) except the carousel share is kept
    # because it has a shared_url even with no caption.
    assert [m.sender for m in messages] == ["Doğukan", "Doğukan", "aysem"]

    carousel_msg, text_msg, share_msg = messages
    assert carousel_msg.sent_at == datetime(2026, 7, 6, 0, 24, tzinfo=timezone.utc)
    assert carousel_msg.shared_url == "https://www.instagram.com/p/XYZ789/?carousel_share_child_media_id=1"
    assert carousel_msg.share_title is None

    assert text_msg.sent_at == datetime(2026, 7, 7, 3, 5, tzinfo=timezone.utc)
    assert text_msg.text == "Burayı kesin gidelim, çok güzel gözüküyor"
    assert text_msg.shared_url is None

    assert share_msg.conversation == "aysem"
    assert share_msg.sender == "aysem"
    assert share_msg.sent_at == datetime(2026, 7, 7, 11, 56, tzinfo=timezone.utc)
    assert share_msg.shared_url == "https://www.instagram.com/reel/ABC123/?id=1"
    assert share_msg.share_title == "Walter's Coffee Roastery'de harika bir köşe buldum ☕"


def test_md_turkish_text_is_read_as_utf8_without_json_mojibake(tmp_path):
    file = tmp_path / "aysemMessages.md"
    file.write_text(_md(), encoding="utf-8")

    messages, _ = InstagramMdParser().parse(file)

    share_msg = next(m for m in messages if m.shared_url and "ABC123" in m.shared_url)
    assert "köşe" in share_msg.share_title
    text_msg = next(m for m in messages if m.text)
    assert "çok güzel" in text_msg.text


def test_md_strips_poster_handle_and_trailing_reaction_from_caption(tmp_path):
    file = tmp_path / "aysemMessages.md"
    file.write_text(_md(), encoding="utf-8")

    messages, _ = InstagramMdParser().parse(file)

    share_msg = next(m for m in messages if m.shared_url and "ABC123" in m.shared_url)
    assert "walterscoffee" not in share_msg.share_title

    carousel_msg = next(m for m in messages if m.shared_url and "XYZ789" in m.shared_url)
    assert carousel_msg.share_title is None


def test_md_messages_are_sorted_ascending_by_sent_at(tmp_path):
    file = tmp_path / "aysemMessages.md"
    file.write_text(_md(), encoding="utf-8")

    messages, _ = InstagramMdParser().parse(file)

    assert messages == sorted(messages, key=lambda m: m.sent_at)


def test_md_non_html_file_is_stage_error(tmp_path):
    file = tmp_path / "not_md.txt"
    file.write_text("hello", encoding="utf-8")

    messages, errors = InstagramMdParser().parse(file)

    assert messages == []
    assert len(errors) == 1
    assert errors[0].stage == "parse"


def test_md_file_with_no_message_blocks_is_stage_error(tmp_path):
    file = tmp_path / "empty.md"
    file.write_text("# just a title\n\nno blocks here\n", encoding="utf-8")

    messages, errors = InstagramMdParser().parse(file)

    assert messages == []
    assert len(errors) == 1
    assert errors[0].stage == "parse"
