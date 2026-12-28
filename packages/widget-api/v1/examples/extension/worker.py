"""Pentad v1 extension scaffold. No network, clipboard, disk writes, or child processes."""
import json
import sys


def main(event):
    if event == {"apiVersion": 1, "event": "background.tick"}:
        return 0  # one bounded tick; only after the separate background opt-in
    if (event.get("apiVersion") == 1 and event.get("event") == "spotlight.result"
            and event.get("actionId") == "hello" and event.get("context") in ({"kind": "app"}, {"kind": "file"})):
        return 0  # the host displays completion; replace with your reviewed action
    return 1


if __name__ == "__main__":
    sys.exit(main(json.load(sys.stdin)))
