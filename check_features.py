import argparse
import asyncio
import json
import sys
from datetime import datetime

import pytchat


COLORS = {
    "timestamp": "\033[90m",
    "raw": "\033[33m",
    "parsed": "\033[36m",
    "unknown": "\033[31m",
    "chat": "\033[32m",
    "update": "\033[35m",
    "processor": "\033[34m",
    "stats": "\033[90m",
}
RESET = "\033[0m"


class EventViewer:
    def __init__(self, color="auto"):
        self.use_color = color == "always" or (color == "auto" and sys.stdout.isatty())
        self.dummy_processor = pytchat.DummyProcessor()
        self.default_processor = pytchat.DefaultProcessor()
        self.compatible_processor = pytchat.CompatibleProcessor()
        self.simple_processor = pytchat.SimpleDisplayProcessor()
        self.speed_calculator = pytchat.SpeedCalculator()
        self.superchat_calculator = pytchat.SuperchatCalculator()

    def paint(self, text, color):
        if not self.use_color:
            return text
        return f"{COLORS[color]}{text}{RESET}"

    def print_json(self, label, value, color="parsed"):
        timestamp = self.paint(
            datetime.now().astimezone().isoformat(timespec="milliseconds"),
            "timestamp",
        )
        label = self.paint(label, color)
        print(
            f"{timestamp} {label}: {json.dumps(value, ensure_ascii=False, default=str)}",
            flush=True,
        )

    def show(self, components):
        if not components:
            self.print_json("[poll] no data", {}, "stats")
            return

        chatdata_count = 0
        updates_count = 0
        for component in components:
            actions = component.get("chatdata") or []
            updates = component.get("updates") or []
            chatdata_count += len(actions)
            updates_count += len(updates)

            for action in actions:
                self.print_json("[RAW event]", action, "raw")
                parsed = pytchat.parse_raw_chat_action(action)
                if parsed is None:
                    self.print_json("[UNKNOWN event]", {"raw": action}, "unknown")
                else:
                    self.print_json("[PARSED event]", parsed, "parsed")
                    if parsed.get("type") == "textMessage":
                        author = parsed.get("author", {}).get("name") or "?"
                        timestamp = self.paint(
                            datetime.now().astimezone().isoformat(timespec="milliseconds"),
                            "timestamp",
                        )
                        print(
                            f"{timestamp} {self.paint('[CHAT]', 'chat')} "
                            f"{self.paint(author, 'chat')}: {self.paint(parsed.get('message', ''), 'chat')}",
                            flush=True,
                        )
                    elif parsed.get("type") == "poll":
                        self.show_poll(parsed, "POLL")
                    elif parsed.get("type") == "poll_update":
                        self.show_poll(parsed, "POLL UPDATE")
                    elif parsed.get("type") == "poll_result":
                        self.show_poll_result(parsed)
                    elif parsed.get("type") == "poll_panel_closed":
                        self.print_json("[POLL PANEL CLOSED]", parsed, "update")
                    elif parsed.get("type") == "banner_removed":
                        self.print_json("[BANNER REMOVED]", parsed, "update")

            for update in updates:
                self.print_json("[RAW update]", update, "update")
                parsed = pytchat.parse_raw_chat_action(update)
                if parsed is None:
                    self.print_json("[UNKNOWN update]", {"raw": update}, "unknown")
                else:
                    self.print_json("[PARSED update]", parsed, "update")
                    if parsed.get("type") in ("poll", "poll_update"):
                        self.show_poll(parsed, "POLL UPDATE")
                    elif parsed.get("type") == "poll_result":
                        self.show_poll_result(parsed)

            if not actions and not updates:
                self.print_json("[poll]", {
                    "timeout": component.get("timeout"),
                    "chatdata": 0,
                    "updates": 0,
                }, "stats")

        default = self.default_processor.process(components)
        compatible = self.compatible_processor.process(components)
        simple = self.simple_processor.process(components)
        speed = self.speed_calculator.process(components)
        superchat = self.superchat_calculator.process(components)

        for chat in default.items:
            self.print_json("[DEFAULT chat]", json.loads(chat.json()), "processor")
        for chat in compatible["items"]:
            self.print_json("[COMPATIBLE chat]", chat, "processor")
        for line in simple["chatlist"]:
            self.print_json("[SIMPLE chat]", line, "processor")
        self.print_json("[processor stats]", {
            "raw_actions": chatdata_count,
            "updates": updates_count,
            "default_chats": len(default.items),
            "compatible_chats": compatible["pageInfo"]["totalResults"],
            "speed_per_minute": speed,
            "superchat_totals": superchat,
        }, "stats")

    def show_poll(self, poll, label):
        prefix = self.paint(f"[{label}]", "update")
        question = self.paint(poll.get("question") or "(no question)", "update")
        print(f"{prefix} {question}", flush=True)
        for choice in poll.get("choices") or []:
            percentage = choice.get("votePercentage") or ""
            if not percentage and choice.get("voteRatio") is not None:
                percentage = f"{choice['voteRatio']:.0%}"
            selected = " [selected]" if choice.get("selected") else ""
            print(
                f"  {self.paint(choice.get('text') or '(empty choice)', 'chat')}"
                f"  {percentage}{selected}",
                flush=True,
            )

    def show_poll_result(self, poll):
        prefix = self.paint("[POLL RESULT]", "update")
        question = self.paint(poll.get("question") or "(no question)", "update")
        print(f"{prefix} {question}", flush=True)
        for result in poll.get("results") or []:
            print(f"  {self.paint(result, 'chat')}", flush=True)
        if poll.get("completion"):
            print(f"  {self.paint(poll['completion'], 'stats')}", flush=True)


def create_stream(video_id, api, viewer, seektime):
    kwargs = {
        "video_id": video_id,
        "processor": viewer.dummy_processor,
        "seektime": seektime,
        "interruptable": False,
    }
    if api == "core":
        return pytchat.create(**kwargs)
    if api == "thread":
        return pytchat.LiveChat(**kwargs)
    return pytchat.LiveChatAsync(**kwargs)


async def run_async(video_id, batches, seektime, color):
    viewer = EventViewer(color)
    stream = create_stream(video_id, "async", viewer, seektime)
    try:
        number = 0
        while batches == 0 or number < batches:
            components = await stream.get()
            number += 1
            viewer.show(components)
    finally:
        stream.terminate()
        try:
            await stream.listen_task
        finally:
            await stream._client.aclose()


def run_sync(video_id, api, batches, seektime, color):
    viewer = EventViewer(color)
    stream = create_stream(video_id, api, viewer, seektime)
    try:
        number = 0
        while batches == 0 or number < batches:
            components = stream.get()
            stream.raise_for_status()
            number += 1
            viewer.show(components)
    finally:
        stream.terminate()


async def run_all(video_id, batches, seektime, color):
    viewer = EventViewer(color)
    core = create_stream(video_id, "core", viewer, seektime)
    thread = create_stream(video_id, "thread", viewer, seektime)
    async_stream = create_stream(video_id, "async", viewer, seektime)

    async def get_sync(stream, api):
        components = await asyncio.to_thread(stream.get)
        stream.raise_for_status()
        return api, components

    try:
        number = 0
        while batches == 0 or number < batches:
            results = await asyncio.gather(
                get_sync(core, "core"),
                get_sync(thread, "thread"),
                async_stream.get(),
            )
            for result, api in zip(results, ("core", "thread", "async")):
                components = result[1] if isinstance(result, tuple) else result
                print(f"\n{viewer.paint(f'--- {api} ---', 'stats')}", flush=True)
                viewer.show(components)
            number += 1
    finally:
        core.terminate()
        thread.terminate()
        async_stream.terminate()
        try:
            await async_stream.listen_task
        finally:
            await async_stream._client.aclose()
            core._client.close()
            thread.listen_task.result()


def main():
    parser = argparse.ArgumentParser(
        description="Live diagnostic viewer for raw YouTube chat events."
    )
    parser.add_argument("video_id", help="YouTube video ID or URL")
    parser.add_argument(
        "--mode", choices=("core", "thread", "async", "all"), default="thread",
        help="API to inspect; thread runs continuously by default (default: thread)",
    )
    parser.add_argument(
        "--batches", type=int, default=0,
        help="Number of polls to display; 0 means run until Ctrl+C (default: 0)",
    )
    parser.add_argument(
        "--seektime", type=int, default=-1,
        help="Replay seek position in seconds, if checking an archived chat",
    )
    parser.add_argument(
        "--color", choices=("auto", "always", "never"), default="auto",
        help="Colored output: detect terminal automatically, force on, or off",
    )
    args = parser.parse_args()
    if args.batches < 0:
        parser.error("--batches must be zero or greater")

    try:
        print(f"Starting {args.mode} viewer; press Ctrl+C to stop.", flush=True)
        if args.mode == "all":
            asyncio.run(run_all(
                args.video_id, args.batches, args.seektime, args.color
            ))
        elif args.mode == "async":
            asyncio.run(run_async(
                args.video_id, args.batches, args.seektime, args.color
            ))
        else:
            run_sync(
                args.video_id, args.mode, args.batches, args.seektime, args.color
            )
    except KeyboardInterrupt:
        print("\nStopped.", flush=True)


if __name__ == "__main__":
    main()
