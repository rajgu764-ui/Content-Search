"""Remove all __pycache__ / .pyc entries from the git index."""
import subprocess

out = subprocess.run(["git", "ls-files", "--cached", "--others", "--exclude-standard"],
                     capture_output=True, text=True)

targets = [p for p in out.stdout.splitlines()
           if "__pycache__" in p or p.endswith(".pyc")]

if targets:
    subprocess.run(["git", "rm", "--cached", "-q"] + targets, check=True)
    print(f"Removed {len(targets)} pycache entries from index")
else:
    print("No pycache entries found")
