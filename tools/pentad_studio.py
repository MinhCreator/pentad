#!/usr/bin/env python3
"""A data-only Studio card transport. All schema and placement checks run in the shell."""
from __future__ import annotations
import argparse
import json
import subprocess
import sys
from pathlib import Path
sys.path.append(str(Path(__file__).resolve().parent))
from pentad_desktop import decode, read_import, run

MAX_CARD = 16 * 1024
MAX_REQUEST = 24 * 1024
HELP = """Usage:
  pentad studio preview FILE
  pentad studio apply FILE --confirm
  pentad studio undo --confirm
  pentad studio status TICKET
Adds a data-only visual card to the right menu; no software is installed.
Preview shows the exact design. Add/undo wait for a durable shell receipt."""
def payload(args):
    parser=argparse.ArgumentParser(prog="pentad studio",description=HELP)
    sub=parser.add_subparsers(dest="action",required=True)
    sub.add_parser("preview").add_argument("file")
    apply=sub.add_parser("apply");apply.add_argument("file");apply.add_argument("--confirm",required=True,action="store_true")
    undo=sub.add_parser("undo");undo.add_argument("--confirm",required=True,action="store_true")
    sub.add_parser("status").add_argument("ticket")
    values=parser.parse_args(args); result={"action":values.action}
    if values.action in ("preview","apply"):result["file"]=read_import(values.file,MAX_CARD)
    if values.action in ("apply","undo"):result["confirmed"]=True
    if values.action=="status":result["ticket"]=values.ticket
    return result

def main(args):
    try:
        if not args:
            request=decode(sys.stdin.buffer.read(MAX_REQUEST+1),MAX_REQUEST)
            if set(request)!={"operation","path"} or request["operation"]!="read-import":raise ValueError("unsupported")
            print(json.dumps({"ok":True,"file":read_import(request["path"],MAX_CARD)},ensure_ascii=False));return 0
        if args[0]=="payload":
            if len(args)==1 or args[1] in ("help","-h","--help"):print(HELP);return 0
            print(json.dumps(payload(args[1:]),ensure_ascii=False,separators=(",",":")));return 0
        if args[0]=="run" and len(args)==4:
            request=decode(sys.stdin.buffer.read(MAX_REQUEST+1),MAX_REQUEST)
            reply=run(args[1],args[2],request,namespace="studio")
            print(json.dumps(reply,ensure_ascii=False,indent=2),file=sys.stdout if reply.get("ok") else sys.stderr)
            return 0 if reply.get("ok") else 1
        raise ValueError("unsupported")
    except (OSError,ValueError,UnicodeError,RecursionError,RuntimeError,subprocess.TimeoutExpired):
        if not args:print('{"ok":false,"reason":"invalid-card"}')
        else:print("Studio card could not complete. Check the file or running shell.",file=sys.stderr)
        return 1
if __name__=="__main__":raise SystemExit(main(sys.argv[1:]))
