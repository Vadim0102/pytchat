from unittest.mock import Mock

from pytchat.core.pytchat import PytchatCore
from pytchat.parser.live import Parser
from pytchat.processors.raw_parser import parse_raw_chat_action


RAW_ACTION = {
    'addChatItemAction': {
        'item': {
            'liveChatTextMessageRenderer': {
                'message': {
                    'runs': [
                        {'text': 'Why DID YOUTUBE HAVE TO BAN OMG'},
                        {'emoji': {'emojiId': '😢', 'shortcuts': [':crying_face:'], 'image': {'thumbnails': [{'url': 'https://example.test/emoji.png'}]}}},
                        {'emoji': {'emojiId': '😢', 'shortcuts': [':crying_face:'], 'image': {'thumbnails': [{'url': 'https://example.test/emoji.png'}]}}},
                        {'emoji': {'emojiId': '😢', 'shortcuts': [':crying_face:'], 'image': {'thumbnails': [{'url': 'https://example.test/emoji.png'}]}}},
                        {'text': ' THE SSSSTTRRREEAAMMM'},
                    ]
                },
                'authorName': {'simpleText': '@CyreneLavender'},
                'authorExternalChannelId': 'UC123',
                'authorPhoto': {'thumbnails': [{'url': 'https://example.test/avatar.png'}]},
                'id': 'msg-1',
                'timestampUsec': '1582402421197748',
            }
        }
    }
}


def test_parse_raw_chat_action_with_reactions():
    parsed = parse_raw_chat_action(RAW_ACTION)

    assert parsed is not None
    assert parsed['id'] == 'msg-1'
    assert parsed['author']['name'] == '@CyreneLavender'
    assert parsed['message'] == 'Why DID YOUTUBE HAVE TO BAN OMG:crying_face::crying_face::crying_face: THE SSSSTTRRREEAAMMM'
    assert len(parsed['emojis']) == 3
    assert parsed['emojis'][0]['emojiId'] == '😢'
    assert parsed['emojis'][0]['text'] == ':crying_face:'
    assert parsed['timestampUsec'] == 1582402421197748
    assert parsed['datetime']


def test_parse_emoji_fountain_update():
    update = {
        'payload': {
            'emojiFountainDataEntity': {
                'key': 'opaque-key',
                'reactionBuckets': [
                    {
                        'totalReactions': 7,
                        'duration': {'seconds': '1'},
                        'intensityScore': 2,
                        'reactionsData': [
                            {'unicodeEmojiId': '🎉', 'reactionCount': 7},
                        ],
                    }
                ],
                'updateTimeUsec': '1794654639868520',
            }
        }
    }

    parsed = parse_raw_chat_action(update)

    assert parsed['type'] == 'emoji_fountain_update'
    assert parsed['key'] == 'opaque-key'
    assert parsed['reactionBuckets'] == [{
        'totalReactions': 7,
        'durationSeconds': '1',
        'intensityScore': 2,
        'reactionsData': [
            {'unicodeEmojiId': '🎉', 'reactionCount': 7},
        ],
    }]
    assert parsed['updateTimeUsec'] == '1794654639868520'


def test_parse_live_chat_poll():
    action = {
        "id": "poll-id",
        "showLiveChatActionPanelAction": {
            "panelToShow": {
                "liveChatActionPanelRenderer": {
                    "contents": {
                        "pollRenderer": {
                            "liveChatPollId": "poll-id",
                            "header": {
                                "pollHeaderRenderer": {
                                    "pollQuestion": {"runs": [{"text": "Question?"}]},
                                    "metadataText": {"runs": [{"text": "@creator • 0 votes"}]},
                                    "liveChatPollType": "LIVE_CHAT_POLL_TYPE_CREATOR",
                                }
                            },
                            "choices": [
                                {
                                    "text": {"runs": [{"text": "Yes"}]},
                                    "selected": False,
                                },
                                {
                                    "text": {"runs": [{"text": "No"}]},
                                    "selected": True,
                                    "voteRatio": 0.25,
                                    "votePercentage": {"simpleText": "25%"},
                                },
                            ],
                        }
                    }
                }
            }
        },
    }

    parsed = parse_raw_chat_action(action)

    assert parsed["type"] == "poll"
    assert parsed["pollId"] == "poll-id"
    assert parsed["question"] == "Question?"
    assert parsed["metadataText"] == "@creator • 0 votes"
    assert parsed["choices"] == [
        {"text": "Yes", "selected": False, "voteRatio": None, "votePercentage": ""},
        {"text": "No", "selected": True, "voteRatio": 0.25, "votePercentage": "25%"},
    ]


def test_parse_live_chat_poll_update():
    action = {
        "updateLiveChatPollAction": {
            "pollToUpdate": {
                "pollRenderer": {
                    "liveChatPollId": "poll-id",
                    "header": {
                        "pollHeaderRenderer": {
                            "pollQuestion": {"simpleText": "Question?"},
                        }
                    },
                    "choices": [
                        {
                            "text": {"simpleText": "Yes"},
                            "voteRatio": 1,
                            "votePercentage": {"simpleText": "100%"},
                        },
                    ],
                }
            }
        }
    }

    parsed = parse_raw_chat_action(action)

    assert parsed["type"] == "poll_update"
    assert parsed["pollId"] == "poll-id"
    assert parsed["choices"][0]["votePercentage"] == "100%"


def test_parse_completed_poll_viewer_engagement():
    action = {
        "addChatItemAction": {
            "item": {
                "liveChatViewerEngagementMessageRenderer": {
                    "id": "result-id",
                    "icon": {"iconType": "POLL"},
                    "message": {"runs": [
                        {"text": "Question?", "bold": True},
                        {"text": "\n"},
                        {"text": "Yes (100%)"},
                        {"text": "\n"},
                        {"text": "No (0%)"},
                        {"text": "\n\n"},
                        {"text": "Poll complete: 1 vote"},
                    ]},
                }
            }
        }
    }

    parsed = parse_raw_chat_action(action)

    assert parsed["type"] == "poll_result"
    assert parsed["id"] == "result-id"
    assert parsed["question"] == "Question?"
    assert parsed["results"] == ["Yes (100%)", "No (0%)"]
    assert parsed["completion"] == "Poll complete: 1 vote"


def test_parse_poll_panel_close_and_banner_removal():
    assert parse_raw_chat_action({
        "closeLiveChatActionPanelAction": {"targetPanelId": "poll-id"},
    })["type"] == "poll_panel_closed"
    assert parse_raw_chat_action({
        "removeBannerForLiveChatCommand": {"targetActionId": "poll-id"},
    })["type"] == "banner_removed"


def test_parse_chat_item_removal_actions():
    removed = parse_raw_chat_action({
        "removeChatItemAction": {"targetItemId": "message-id"},
    })
    assert removed["type"] == "chat_item_removed"
    assert removed["targetItemId"] == "message-id"

    removed_by_author = parse_raw_chat_action({
        "removeChatItemByAuthorAction": {
            "externalChannelId": "UC123",
        },
    })
    assert removed_by_author["type"] == "chat_items_removed_by_author"
    assert removed_by_author["externalChannelId"] == "UC123"


def test_parse_pinned_message_banner():
    parsed = parse_raw_chat_action({
        "addBannerToLiveChatCommand": {
            "bannerRenderer": {
                "liveChatBannerRenderer": {
                    "header": {
                        "liveChatBannerHeaderRenderer": {
                            "text": {"runs": [
                                {"text": "Pinned by "},
                                {"text": "@creator"},
                            ]},
                        },
                    },
                    "bannerType": "LIVE_CHAT_BANNER_TYPE_PINNED_MESSAGE",
                },
            },
            "contents": {
                "liveChatTextMessageRenderer": {
                    "id": "message-id",
                    "message": {"runs": [{"text": "Pinned text"}]},
                    "authorName": {"simpleText": "@author"},
                    "authorExternalChannelId": "UC123",
                },
            },
            "actionId": "banner-id",
            "targetId": "live-chat-banner",
        },
    })

    assert parsed["type"] == "banner_added"
    assert parsed["actionId"] == "banner-id"
    assert parsed["bannerType"] == "LIVE_CHAT_BANNER_TYPE_PINNED_MESSAGE"
    assert parsed["header"] == "Pinned by @creator"
    assert parsed["contents"]["type"] == "textMessage"
    assert parsed["contents"]["message"] == "Pinned text"


def test_compatible_processor_recognizes_moderator_icon_type():
    from pytchat.processors.compatible.processor import CompatibleProcessor

    action = {
        "addChatItemAction": {
            "item": {
                "liveChatTextMessageRenderer": {
                    "id": "message-id",
                    "timestampUsec": "1797459658099093",
                    "message": {"runs": [{"text": "hello"}]},
                    "authorName": {"simpleText": "@author"},
                    "authorExternalChannelId": "UC123",
                    "authorPhoto": {"thumbnails": [
                        {"url": "https://example.test/32.png"},
                        {"url": "https://example.test/64.png"},
                    ]},
                    "authorBadges": [{
                        "liveChatAuthorBadgeRenderer": {
                            "icon": {"iconType": "MODERATOR"},
                            "tooltip": "Moderator",
                            "accessibility": {
                                "accessibilityData": {"label": "Moderator"},
                            },
                        },
                    }],
                },
            },
        },
    }

    parsed = CompatibleProcessor().parse(action)

    assert parsed["authorDetails"]["isChatModerator"] is True


def test_parser_preserves_emoji_fountain_updates_from_response():
    response = {
        'continuationContents': {
            'liveChatContinuation': {
                'continuations': [{'timedContinuationData': {
                    'timeoutMs': 1000,
                    'continuation': 'next',
                }}],
                'actions': [],
            }
        },
        'payload': {
            'emojiFountainDataEntity': {
                'key': 'opaque-key',
                'reactionBuckets': [],
                'updateTimeUsec': '1794654639868520',
            }
        },
    }

    parser = Parser(is_replay=False)
    contents, _ = parser.get_contents(response)
    metadata, chatdata = parser.parse(contents)

    assert chatdata == []
    assert metadata['updates'][0]['key'] == 'opaque-key'
    assert parse_raw_chat_action(metadata['updates'][0])['type'] == 'emoji_fountain_update'


def test_empty_chat_batch_is_iterable():
    chat = object.__new__(PytchatCore)
    chat.continuation = 'continuation'
    chat._is_alive = True
    chat._video_id = 'video-id'
    chat._client = Mock()
    chat.processor = Mock()
    chat._logger = Mock()
    chat._parser = Mock()
    chat._parser.parse.return_value = (
        {'timeoutMs': 1000, 'continuation': 'next-continuation'},
        None,
    )
    chat._get_contents = Mock()

    component = chat._get_chat_component()

    assert component['chatdata'] == []
