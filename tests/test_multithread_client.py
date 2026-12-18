from unittest.mock import MagicMock, Mock

from pytchat.core_multithread.livechat import LiveChat


def test_listener_does_not_reenter_httpx_client():
    stream = object.__new__(LiveChat)
    stream._client = MagicMock()
    stream._client.__enter__.side_effect = RuntimeError(
        "Cannot open a client instance more than once."
    )
    stream._is_alive = False
    stream._video_id = "video-id"
    stream._logger = Mock()

    stream._listen(None)

    stream._client.__enter__.assert_not_called()
