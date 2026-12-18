from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, Iterable, List, Optional

from .action import extract_chat_item


def _coerce_text(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, str):
        return value
    return str(value)


def _extract_shortcut(emoji: Dict[str, Any]) -> str:
    shortcuts = emoji.get("shortcuts") or []
    if shortcuts:
        return shortcuts[0]
    emoji_id = emoji.get("emojiId")
    if emoji_id:
        return emoji_id
    return ""


def _extract_emoji_payload(emoji: Dict[str, Any]) -> Dict[str, Any]:
    image = emoji.get("image") or {}
    thumbs = image.get("thumbnails") or []
    url = thumbs[0].get("url") if thumbs else ""
    shortcut = _extract_shortcut(emoji)
    return {
        "emojiId": emoji.get("emojiId"),
        "shortcuts": emoji.get("shortcuts") or [],
        "text": shortcut,
        "url": url,
    }


def _find_emoji_fountain_entity(value: Any) -> Optional[Dict[str, Any]]:
    if isinstance(value, dict):
        entity = value.get("emojiFountainDataEntity")
        if isinstance(entity, dict):
            return entity
        for child in value.values():
            found = _find_emoji_fountain_entity(child)
            if found is not None:
                return found
    elif isinstance(value, list):
        for child in value:
            found = _find_emoji_fountain_entity(child)
            if found is not None:
                return found
    return None


def _read_text(value: Any) -> str:
    if not isinstance(value, dict):
        return ""
    if isinstance(value.get("simpleText"), str):
        return value["simpleText"]
    runs = value.get("runs") or []
    return "".join(
        run.get("text", "")
        for run in runs
        if isinstance(run, dict) and isinstance(run.get("text"), str)
    )


def _parse_poll_action(action: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    show_action = action.get("showLiveChatActionPanelAction")
    if isinstance(show_action, dict):
        panel = show_action.get("panelToShow") or {}
        panel_renderer = panel.get("liveChatActionPanelRenderer") or {}
        contents = panel_renderer.get("contents") or {}
        poll = contents.get("pollRenderer")
        event_type = "poll"
    else:
        update_action = action.get("updateLiveChatPollAction")
        if not isinstance(update_action, dict):
            return None
        poll = (update_action.get("pollToUpdate") or {}).get("pollRenderer")
        event_type = "poll_update"

    if not isinstance(poll, dict):
        return None

    header = poll.get("header") or {}
    header_renderer = header.get("pollHeaderRenderer") or {}
    metadata = _read_text(header_renderer.get("metadataText"))
    choices = []
    for choice in poll.get("choices") or []:
        if not isinstance(choice, dict):
            continue
        percentage = _read_text(choice.get("votePercentage"))
        choices.append({
            "text": _read_text(choice.get("text")),
            "selected": choice.get("selected"),
            "voteRatio": choice.get("voteRatio"),
            "votePercentage": percentage,
        })

    return {
        "type": event_type,
        "pollId": poll.get("liveChatPollId") or action.get("id"),
        "question": _read_text(header_renderer.get("pollQuestion")),
        "metadataText": metadata,
        "pollType": header_renderer.get("liveChatPollType"),
        "choices": choices,
        "raw": poll,
    }


def _parse_poll_result(action: Dict[str, Any],
                       renderer: Dict[str, Any]) -> Dict[str, Any]:
    message = _read_text(renderer.get("message"))
    lines = message.splitlines()
    result_lines = [
        line for line in lines[1:]
        if line.strip() and not line.strip().lower().startswith("poll complete:")
    ]
    completion = next(
        (line.strip() for line in lines if line.strip().lower().startswith("poll complete:")),
        "",
    )
    return {
        "type": "poll_result",
        "id": renderer.get("id") or action.get("clientId"),
        "question": lines[0].strip() if lines else "",
        "results": result_lines,
        "completion": completion,
        "message": message,
        "raw": renderer,
    }


def parse_raw_chat_action(action: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    if not isinstance(action, dict):
        return None

    remove_item = action.get("removeChatItemAction")
    if isinstance(remove_item, dict):
        return {
            "type": "chat_item_removed",
            "targetItemId": remove_item.get("targetItemId"),
            "raw": remove_item,
        }

    remove_by_author = action.get("removeChatItemByAuthorAction")
    if isinstance(remove_by_author, dict):
        return {
            "type": "chat_items_removed_by_author",
            "externalChannelId": remove_by_author.get("externalChannelId"),
            "raw": remove_by_author,
        }

    add_banner = action.get("addBannerToLiveChatCommand")
    if isinstance(add_banner, dict):
        banner = (
            (add_banner.get("bannerRenderer") or {})
            .get("liveChatBannerRenderer") or {}
        )
        header = (
            (banner.get("header") or {})
            .get("liveChatBannerHeaderRenderer") or {}
        )
        contents = add_banner.get("contents")
        parsed_contents = None
        if isinstance(contents, dict):
            parsed_contents = parse_raw_chat_action({
                "addChatItemAction": {"item": contents},
            })
        return {
            "type": "banner_added",
            "actionId": add_banner.get("actionId"),
            "bannerType": banner.get("bannerType"),
            "targetId": add_banner.get("targetId"),
            "header": _read_text(header.get("text")),
            "contents": parsed_contents,
            "raw": add_banner,
        }

    close_panel = action.get("closeLiveChatActionPanelAction")
    if isinstance(close_panel, dict):
        return {
            "type": "poll_panel_closed",
            "targetPanelId": close_panel.get("targetPanelId"),
            "raw": close_panel,
        }

    remove_banner = action.get("removeBannerForLiveChatCommand")
    if isinstance(remove_banner, dict):
        return {
            "type": "banner_removed",
            "targetActionId": remove_banner.get("targetActionId"),
            "raw": remove_banner,
        }

    entity = _find_emoji_fountain_entity(action)
    if entity is None and "reactionBuckets" in action and "updateTimeUsec" in action:
        entity = action
    if entity is not None:
        buckets = []
        for bucket in entity.get("reactionBuckets") or []:
            if not isinstance(bucket, dict):
                continue
            duration = bucket.get("duration") or {}
            buckets.append({
                "totalReactions": bucket.get("totalReactions", 0),
                "durationSeconds": duration.get("seconds"),
                "intensityScore": bucket.get("intensityScore"),
                "reactionsData": [
                    {
                        "unicodeEmojiId": reaction.get("unicodeEmojiId"),
                        "reactionCount": reaction.get("reactionCount", 0),
                    }
                    for reaction in bucket.get("reactionsData") or []
                    if isinstance(reaction, dict)
                ],
            })
        return {
            "type": "emoji_fountain_update",
            "key": entity.get("key"),
            "reactionBuckets": buckets,
            "updateTimeUsec": entity.get("updateTimeUsec"),
            "raw": entity,
        }

    poll = _parse_poll_action(action)
    if poll is not None:
        return poll

    item = extract_chat_item(action)
    if item is None:
        return None

    renderer = None
    for key in (
        "liveChatTextMessageRenderer",
        "liveChatPaidMessageRenderer",
        "liveChatPaidStickerRenderer",
        "liveChatMembershipItemRenderer",
        "liveChatDonationAnnouncementRenderer",
        "liveChatViewerEngagementMessageRenderer",
        "liveChatModeChangeMessageRenderer",
        "liveChatSponsorshipsGiftPurchaseAnnouncementRenderer",
        "liveChatSponsorshipsGiftRedemptionAnnouncementRenderer",
    ):
        if key in item:
            renderer = item[key]
            break

    if renderer is None:
        return None

    if ("liveChatViewerEngagementMessageRenderer" in item
            and renderer.get("icon", {}).get("iconType") == "POLL"):
        return _parse_poll_result(action, renderer)

    author_name = ""
    author_name_block = renderer.get("authorName") or {}
    if isinstance(author_name_block, dict):
        author_name = author_name_block.get("simpleText") or ""

    message_runs = (renderer.get("message") or {}).get("runs") or []
    message_parts: List[str] = []
    message_ex: List[Any] = []
    emojis: List[Dict[str, Any]] = []

    for run in message_runs:
        if not isinstance(run, dict):
            continue

        if "emoji" in run:
            emoji = run["emoji"]
            shortcut = _extract_shortcut(emoji)
            if shortcut:
                message_parts.append(shortcut)
            payload = _extract_emoji_payload(emoji)
            if payload.get("emojiId") or payload.get("text"):
                emojis.append(payload)
            message_ex.append(payload)
            continue

        text = run.get("text")
        if text:
            message_parts.append(text)
            message_ex.append(text)

    if not message_parts and "text" in (renderer.get("message") or {}):
        message_parts.append(_coerce_text((renderer.get("message") or {}).get("text")))

    message = "".join(message_parts)
    author_photo = ""
    author_photo_block = renderer.get("authorPhoto") or {}
    thumbs = author_photo_block.get("thumbnails") or []
    if thumbs:
        author_photo = thumbs[-1].get("url") or ""

    timestamp_usec = renderer.get("timestampUsec")
    if timestamp_usec is None:
        timestamp_usec = action.get("timestampUsec")
    if timestamp_usec is not None:
        try:
            timestamp_usec = int(timestamp_usec)
        except (TypeError, ValueError):
            timestamp_usec = None

    dt_value = None
    if timestamp_usec is not None:
        dt_value = datetime.fromtimestamp(timestamp_usec / 1000000).strftime("%Y-%m-%d %H:%M:%S")

    return {
        "type": "textMessage",
        "id": renderer.get("id"),
        "message": message,
        "messageEx": message_ex,
        "emojis": emojis,
        "timestampUsec": timestamp_usec,
        "datetime": dt_value,
        "author": {
            "name": author_name,
            "channelId": renderer.get("authorExternalChannelId"),
            "photoUrl": author_photo,
        },
    }
