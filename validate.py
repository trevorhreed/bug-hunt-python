#!/usr/bin/env python3
import os
import subprocess
import sys
import tempfile

_script = os.environ.get("TASK_SCRIPT", os.path.join(os.path.dirname(__file__), "task.py"))
TASK = [sys.executable, _script]
results = []


def check(num, description, expected, observed, passed):
    results.append((num, description, expected, observed, passed))


def fresh_file():
    tmp = tempfile.NamedTemporaryFile(suffix=".json", delete=False)
    tmp.close()
    os.unlink(tmp.name)
    return tmp.name


def cleanup(path):
    if os.path.exists(path):
        os.unlink(path)


def run(*args, data_file):
    env = {**os.environ, "TASK_DATA_FILE": data_file}
    return subprocess.run(TASK + list(args), capture_output=True, text=True, env=env)


def repl(commands, data_file):
    env = {**os.environ, "TASK_DATA_FILE": data_file}
    stdin = "\n".join(commands) + "\nquit\n"
    return subprocess.run(TASK + ["repl"], input=stdin,
                          capture_output=True, text=True, env=env)


def case_1():
    f = fresh_file()
    try:
        result = repl(['add "task a"', 'add "task b"', 'tag 1 work', 'list'], f)
        lines = [l for l in result.stdout.splitlines() if "task b" in l]
        task_b_line = lines[-1] if lines else ""
        observed = "[work]" in task_b_line
        check(1, "Mutable default tags",
              "task b has no tags after tagging task a",
              "task b also shows [work]" if observed else "task b has no tags",
              not observed)
    finally:
        cleanup(f)


def case_2():
    f = fresh_file()
    try:
        run("add", "task a", data_file=f)
        run("add", "task b", data_file=f)
        run("done", "1", data_file=f)
        run("done", "2", data_file=f)
        run("clear", data_file=f)
        out = run("list", "--size", "20", data_file=f).stdout
        lines = [l for l in out.splitlines() if l.strip()]
        observed = len(lines)
        check(2, "Mutating list while iterating",
              "0 tasks listed after clearing all completed",
              f"{observed} task(s) listed after clear",
              observed == 0)
    finally:
        cleanup(f)


def case_3():
    f = fresh_file()
    try:
        for i in range(11):
            run("add", f"task {i+1}", data_file=f)
        out = run("list", "--size", "10", data_file=f).stdout
        lines = [l for l in out.splitlines() if l.strip()]
        observed = len(lines)
        check(3, "Off-by-one in pagination",
              "10 tasks returned for --size 10",
              f"{observed} tasks returned for --size 10",
              observed == 10)
    finally:
        cleanup(f)


def case_4():
    f = fresh_file()
    try:
        for i in range(11):
            run("add", f"task {i+1}", data_file=f)
        out = run("list", "--size", "20", data_file=f).stdout
        ids = []
        for line in out.splitlines():
            line = line.strip()
            if not line:
                continue
            try:
                ids.append(int(line.split("#")[1].split()[0]))
            except (IndexError, ValueError):
                pass
        expected = list(range(1, 12))
        check(4, "String IDs sorted lexicographically",
              f"IDs in numeric order: {expected}",
              f"IDs returned:         {ids}",
              ids == expected)
    finally:
        cleanup(f)


def case_5():
    f = fresh_file()
    try:
        run("add", "Send Email to Bob", data_file=f)
        out = run("search", "email", data_file=f).stdout
        lines = [l for l in out.splitlines() if l.strip()]
        observed = len(lines)
        check(5, "Case-sensitive substring search",
              "1 result searching 'email' in 'Send Email to Bob'",
              f"{observed} result(s)",
              observed == 1)
    finally:
        cleanup(f)


def case_6():
    f = fresh_file()
    try:
        run("add", "submit report", "--due", "2026-01-01T09:00:00", data_file=f)
        result = run("overdue", data_file=f)
        crashed = result.returncode != 0 or "TypeError" in result.stderr
        observed_lines = [l for l in result.stdout.splitlines() if l.strip()]
        check(6, "Naive vs aware datetime comparison",
              "1 overdue task listed, no error",
              "crashed with TypeError" if crashed else f"{len(observed_lines)} task(s) listed",
              not crashed and len(observed_lines) == 1)
    finally:
        cleanup(f)


def case_7():
    f = fresh_file()
    try:
        run("add", "low priority task", "--priority", "low", data_file=f)
        run("add", "normal priority task", "--priority", "normal", data_file=f)
        out = run("list", "--size", "20", data_file=f).stdout
        flagged = [l for l in out.splitlines() if l.startswith("! ")]
        observed = len(flagged)
        check(7, "is_high_priority always truthy",
              "0 tasks flagged with ! (none are high priority)",
              f"{observed} task(s) flagged with !",
              observed == 0)
    finally:
        cleanup(f)


def case_8():
    f = fresh_file()
    try:
        result = repl([
            'add "task a" --tag work',
            'dup 1',
            'tag 2 personal',
            'list',
        ], f)
        lines = [l for l in result.stdout.splitlines() if "#1" in l and "task a" in l]
        task_a_line = lines[-1] if lines else ""
        observed = "personal" in task_a_line
        check(8, "Shallow copy shares mutable tags",
              "task 1 retains only [work] after tagging the duplicate",
              "task 1 also shows [personal]" if observed else "task 1 unaffected",
              not observed)
    finally:
        cleanup(f)


def case_9():
    f = fresh_file()
    try:
        run("add", "a task", data_file=f)
        run("start", "1", data_file=f)
        out = run("stats", data_file=f).stdout
        observed = 0
        for line in out.splitlines():
            if "in-progress:" in line:
                try:
                    observed = int(line.split(":")[1].strip())
                except ValueError:
                    pass
        check(9, "`is` used for string equality",
              "in-progress:1 after save/load round-trip",
              f"in-progress:{observed} after save/load round-trip",
              observed == 1)
    finally:
        cleanup(f)


def case_10():
    f = fresh_file()
    try:
        run("add", "a task", data_file=f)
        result = run("export", "/nonexistent/path/backup.json", data_file=f)
        error_reported = (
            result.returncode != 0 or
            "error" in result.stdout.lower() or
            "error" in result.stderr.lower()
        )
        check(10, "Bare except swallows save errors",
              "non-zero exit or error message on unwritable path",
              "error reported" if error_reported else "exited 0 with no error output",
              error_reported)
    finally:
        cleanup(f)


for fn in [case_1, case_2, case_3, case_4, case_5,
           case_6, case_7, case_8, case_9, case_10]:
    fn()

RED   = "\033[31m"
GREEN = "\033[32m"
BOLD  = "\033[1m"
RESET = "\033[0m"

WIDTH = 62
passed_count = sum(1 for r in results if r[4])
failed_count = len(results) - passed_count

print()
print("─" * WIDTH)
print(f"  {BOLD}task.py bug validation{RESET}")
print("─" * WIDTH)

for num, description, expected, observed, ok in results:
    if ok:
        print(f"\n  {GREEN}✅ PASS{RESET}  Bug {num:<3}  {description}")
    else:
        print(f"\n  {RED}❌ FAIL{RESET}  Bug {num:<3}  {description}")
        print(f"  {RED}         Expected:{RESET} {expected}")
        print(f"  {RED}         Observed:{RESET} {observed}")

print()
print("─" * WIDTH)
if failed_count:
    print(f"  {len(results)} bugs checked  ·  "
          f"{RED}{BOLD}{failed_count} failed{RESET}  ·  "
          f"{GREEN}{passed_count} passed{RESET}")
else:
    print(f"  {len(results)} bugs checked  ·  {GREEN}{BOLD}all passed ✅{RESET}")
print("─" * WIDTH)
print()

sys.exit(0 if failed_count == 0 else 1)
