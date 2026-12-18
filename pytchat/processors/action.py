from typing import Any, Dict, Optional


def extract_chat_item(action: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    if not isinstance(action, dict):
        return None

    add_action = action.get("addChatItemAction")
    if isinstance(add_action, dict):
        item = add_action.get("item")
        if isinstance(item, dict):
            return item

    replace_action = action.get("replaceChatItemAction")
    if isinstance(replace_action, dict):
        item = replace_action.get("replacementItem")
        if isinstance(item, dict):
            return item

    return None
