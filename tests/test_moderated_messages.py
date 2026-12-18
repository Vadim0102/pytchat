from pytchat.processors.compatible.processor import CompatibleProcessor
from pytchat.processors.default.processor import DefaultProcessor
from pytchat.processors.raw_parser import parse_raw_chat_action


REPLACEMENT_ACTION = {
    "replaceChatItemAction": {
        "targetItemId": "approved-message",
        "replacementItem": {
            "liveChatTextMessageRenderer": {
                "message": {"runs": [{"text": "approved message"}]},
                "authorName": {"simpleText": "@viewer"},
                "authorPhoto": {"thumbnails": [{"url": "avatar-small"}, {"url": "avatar"}]},
                "authorExternalChannelId": "channel-id",
                "id": "approved-message",
                "timestampUsec": "1797456333636529",
            }
        },
    }
}


def test_default_processor_includes_moderated_message():
    result = DefaultProcessor().process([{
        "timeout": 1,
        "chatdata": [REPLACEMENT_ACTION],
    }])

    assert len(result.items) == 1
    assert result.items[0].id == "approved-message"
    assert result.items[0].message == "approved message"
    assert result.items[0].author.name == "@viewer"


def test_default_processor_emits_moderation_replacement_for_seen_id():
    processor = DefaultProcessor()
    original = {
        "addChatItemAction": {
            "item": {
                "liveChatTextMessageRenderer": {
                    **REPLACEMENT_ACTION["replaceChatItemAction"]["replacementItem"][
                        "liveChatTextMessageRenderer"
                    ],
                    "message": {"runs": [{"text": "held message"}]},
                }
            }
        }
    }

    assert processor.process([{"chatdata": [original]}]).items[0].message == "held message"
    result = processor.process([{"chatdata": [REPLACEMENT_ACTION]}])

    assert len(result.items) == 1
    assert result.items[0].message == "approved message"


def test_compatible_processor_includes_moderated_message():
    result = CompatibleProcessor().process([{
        "timeout": 1,
        "chatdata": [REPLACEMENT_ACTION],
    }])

    assert result["pageInfo"]["totalResults"] == 1
    assert result["items"][0]["id"] == "LCC.approved-message"
    assert result["items"][0]["snippet"]["textMessageDetails"]["messageText"] == "approved message"


def test_raw_parser_parses_moderated_message():
    result = parse_raw_chat_action(REPLACEMENT_ACTION)

    assert result["type"] == "textMessage"
    assert result["id"] == "approved-message"
    assert result["message"] == "approved message"
