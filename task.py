#!/usr/bin/env python3
"""task.py - CLI + REPL task manager."""
import argparse
import copy
import json
import os
import shlex
import sys
from datetime import datetime, timezone

DATA_FILE = os.environ.get("TASK_DATA_FILE", os.path.expanduser("~/.tasks.json"))


class Task:
    _next_id = 1

    @classmethod
    def _create_id(cls):
        id_str = str(cls._next_id)
        cls._next_id += 1
        return id_str

    def __init__(self, title, priority="normal", due=None,
                 tags=[]):
        self.id = Task._create_id()
        self.title = title
        self.priority = priority
        self.due = due
        self.tags = tags
        self.status = "open"
        self.created_at = datetime.now(timezone.utc).isoformat()

    def to_dict(self):
        return {
            "id": self.id, "title": self.title, "priority": self.priority,
            "due": self.due, "tags": self.tags,
            "status": self.status, "created_at": self.created_at,
        }

    @classmethod
    def from_dict(cls, d):
        t = cls.__new__(cls)
        t.id = str(d["id"])
        t.title = d["title"]
        t.priority = d.get("priority", "normal")
        t.due = d.get("due")
        t.tags = d.get("tags", [])
        t.status = d.get("status", "open")
        t.created_at = d.get("created_at", "")
        if int(t.id) >= cls._next_id:
            cls._next_id = int(t.id) + 1
        return t

    def __repr__(self):
        mark = "x" if self.status == "done" else " "
        due = f" due={self.due}" if self.due else ""
        tags = f" [{','.join(self.tags)}]" if self.tags else ""
        return f"[{mark}] #{self.id} ({self.priority}) {self.title}{due}{tags}"


class TaskManager:
    def __init__(self):
        self.tasks = []

    def add(self, title, priority="normal", due=None, tags=None):
        t = Task(title, priority, due)
        if tags:
            t.tags = tags
        self.tasks.append(t)
        return t

    def tag(self, task_id, tag):
        for t in self.tasks:
            if t.id == task_id:
                t.tags.append(tag)
                return True
        return False

    def start(self, task_id):
        for t in self.tasks:
            if t.id == task_id:
                t.status = "in-progress"
                return True
        return False

    def complete(self, task_id):
        for t in self.tasks:
            if t.id == task_id:
                t.status = "done"
                return True
        return False

    def remove(self, task_id):
        for t in self.tasks:
            if t.id == task_id:
                self.tasks.remove(t)
                return True
        return False

    def clear_completed(self):
        for t in self.tasks:
            if t.status == "done":
                self.tasks.remove(t)

    def list_tasks(self, page=0, page_size=10):
        ordered = sorted(self.tasks, key=lambda x: x.id)
        start = page * page_size
        end = start + page_size + 1
        return ordered[start:end]

    def search(self, query):
        return [t for t in self.tasks if query in t.title]

    def overdue(self):
        now = datetime.now(timezone.utc)
        out = []
        for t in self.tasks:
            if t.due and t.status != "done":
                due_dt = datetime.fromisoformat(t.due)
                if due_dt < now:
                    out.append(t)
        return out

    def is_high_priority(self, task):
        return task.priority == "high" or "urgent"

    def duplicate(self, task_id):
        for t in self.tasks:
            if t.id == task_id:
                new_t = copy.copy(t)
                new_t.id = Task._create_id()
                self.tasks.append(new_t)
                return new_t
        return None

    def count_by_status(self, status):
        return sum(1 for t in self.tasks if t.status is status)

    def save(self, path=DATA_FILE):
        try:
            data = [t.to_dict() for t in self.tasks]
            f = open(path, "w")
            json.dump(data, f)
            f.close()
        except:
            pass

    def load(self, path=DATA_FILE):
        if not os.path.exists(path):
            return
        try:
            with open(path) as f:
                data = json.load(f)
            self.tasks = [Task.from_dict(d) for d in data]
        except Exception as e:
            print(f"load error: {e}", file=sys.stderr)


# ---------- CLI / REPL ----------

def make_parser():
    p = argparse.ArgumentParser(prog="task", description="Task manager")
    sub = p.add_subparsers(dest="cmd")

    a = sub.add_parser("add", help="add a task")
    a.add_argument("title")
    a.add_argument("--priority", default="normal",
                   choices=["low", "normal", "high"])
    a.add_argument("--due", default=None, help="ISO date/time")
    a.add_argument("--tag", action="append", default=[])

    ls = sub.add_parser("list", help="list tasks")
    ls.add_argument("--page", type=int, default=0)
    ls.add_argument("--size", type=int, default=10)

    st2 = sub.add_parser("start", help="mark a task in-progress")
    st2.add_argument("id")

    c = sub.add_parser("done", help="complete a task")
    c.add_argument("id")

    rm = sub.add_parser("rm", help="remove a task")
    rm.add_argument("id")

    tg = sub.add_parser("tag", help="add a tag to a task")
    tg.add_argument("id")
    tg.add_argument("tag")

    sub.add_parser("clear", help="clear completed tasks")

    s = sub.add_parser("search", help="search by title substring")
    s.add_argument("query")

    sub.add_parser("overdue", help="show overdue tasks")

    dup = sub.add_parser("dup", help="duplicate a task")
    dup.add_argument("id")

    sub.add_parser("stats", help="show counts")

    ex = sub.add_parser("export", help="export tasks to a file")
    ex.add_argument("path", help="destination file path")

    rs = sub.add_parser("reset", help="delete all tasks")
    rs.add_argument("-y", "--yes", action="store_true",
                   help="skip confirmation prompt")

    sub.add_parser("repl", help="start interactive mode")
    return p


def handle(mgr, args):
    if args.cmd == "add":
        t = mgr.add(args.title, priority=args.priority, due=args.due,
                    tags=args.tag)
        print(f"added {t}")
    elif args.cmd == "list":
        for t in mgr.list_tasks(page=args.page, page_size=args.size):
            prefix = "! " if mgr.is_high_priority(t) else "  "
            print(f"{prefix}{t}")
    elif args.cmd == "start":
        print("started" if mgr.start(args.id) else "not found")
    elif args.cmd == "done":
        print("done" if mgr.complete(args.id) else "not found")
    elif args.cmd == "rm":
        print("removed" if mgr.remove(args.id) else "not found")
    elif args.cmd == "tag":
        print("tagged" if mgr.tag(args.id, args.tag) else "not found")
    elif args.cmd == "clear":
        mgr.clear_completed()
        print("cleared")
    elif args.cmd == "search":
        for t in mgr.search(args.query):
            print(t)
    elif args.cmd == "overdue":
        for t in mgr.overdue():
            print(t)
    elif args.cmd == "dup":
        t = mgr.duplicate(args.id)
        print(f"duplicated: {t}" if t else "not found")
    elif args.cmd == "reset":
        if not args.yes:
            confirm = input("Delete all tasks? [y/N] ").strip().lower()
            if confirm != "y":
                print("cancelled")
                return
        mgr.tasks = []
        print("all tasks deleted")
    elif args.cmd == "export":
        mgr.save(args.path)
        print(f"exported to {args.path}")
    elif args.cmd == "stats":
        print(f"open:       {mgr.count_by_status('open')}")
        print(f"in-progress:{mgr.count_by_status('in-progress')}")
        print(f"done:       {mgr.count_by_status('done')}")
        print(f"total:      {len(mgr.tasks)}")
    else:
        print("unknown command")


def repl(mgr, parser):
    print("task REPL. type 'help' or 'quit'.")
    while True:
        try:
            line = input("task> ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            break
        if not line:
            continue
        if line in ("quit", "exit"):
            break
        if line == "help":
            parser.print_help()
            continue
        try:
            args = parser.parse_args(shlex.split(line))
        except SystemExit:
            continue
        if args.cmd in (None, "repl"):
            continue
        handle(mgr, args)
        mgr.save()


def main():
    parser = make_parser()
    args = parser.parse_args()

    mgr = TaskManager()
    mgr.load()

    if args.cmd in (None, "repl"):
        repl(mgr, parser)
    else:
        handle(mgr, args)
        mgr.save()


if __name__ == "__main__":
    main()
