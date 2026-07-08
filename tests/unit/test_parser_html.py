from datetime import datetime, timezone

from place_extractor.parsers.instagram_html import InstagramHtmlParser


def _html() -> str:
    return """
    <html><body><main class="_a706">
      <h1>Ay\u015fe</h1>
      <div class="_a6-g">
        <div class="_2ph_ _a6-h">Do\u011fukan</div>
        <div class="_2ph_ _a6-p">Walter's Coffee Roastery deniyor san\u0131r\u0131m</div>
        <div class="_3-94 _a6-o">2025-06-15T12:30:00+00:00</div>
      </div>
      <div class="_a6-g">
        <div class="_2ph_ _a6-h">Do\u011fukan</div>
        <div class="_2ph_ _a6-p">ok</div>
        <div class="_3-94 _a6-o">2025-06-15T12:20:00+00:00</div>
      </div>
      <div class="_a6-g">
        <div class="_2ph_ _a6-h">Ay\u015fe</div>
        <div class="_2ph_ _a6-p">
          Buray\u0131 kesin gidelim, \u00e7ok g\u00fczel g\u00f6z\u00fck\u00fcyor
          <br><a href="https://www.instagram.com/reel/ABC123/">Kad\u0131k\u00f6y'de harika bir kahveci</a>
        </div>
        <div class="_3-94 _a6-o">2025-06-15T12:00:00+00:00</div>
      </div>
    </main></body></html>
    """


def test_parses_single_html_file_into_normalized_messages(tmp_path):
    file = tmp_path / "message_1.html"
    file.write_text(_html(), encoding="utf-8")

    messages, errors = InstagramHtmlParser().parse(file)

    assert errors == []
    assert len(messages) == 2
    share_msg, text_msg = messages
    assert share_msg.conversation == "Ay\u015fe"
    assert share_msg.sender == "Ay\u015fe"
    assert share_msg.sent_at == datetime(2025, 6, 15, 12, 0, tzinfo=timezone.utc)
    assert share_msg.shared_url == "https://www.instagram.com/reel/ABC123/"
    assert share_msg.share_title == "Kad\u0131k\u00f6y'de harika bir kahveci"
    assert share_msg.text == "Buray\u0131 kesin gidelim, \u00e7ok g\u00fczel g\u00f6z\u00fck\u00fcyor"
    assert text_msg.sender == "Do\u011fukan"
    assert text_msg.text == "Walter's Coffee Roastery deniyor san\u0131r\u0131m"


def test_html_turkish_text_is_read_as_utf8_without_json_mojibake_fixture(tmp_path):
    file = tmp_path / "message_1.html"
    file.write_text(_html(), encoding="utf-8")

    messages, _ = InstagramHtmlParser().parse(file)

    assert "\u00e7ok g\u00fczel" in messages[0].text
    assert "Kad\u0131k\u00f6y" in messages[0].share_title
    assert messages[1].sender == "Do\u011fukan"


def test_malformed_html_becomes_stage_error_not_crash(tmp_path):
    file = tmp_path / "message_1.html"
    file.write_text("<html><body>not an Instagram export</body></html>", encoding="utf-8")

    messages, errors = InstagramHtmlParser().parse(file)

    assert messages == []
    assert len(errors) == 1
    assert errors[0].stage == "parse"
    assert "no Instagram message blocks" in errors[0].error
