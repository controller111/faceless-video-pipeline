#!/usr/bin/env python3
"""Runtime check for a narration script.

Usage: python3 src/check_script.py inputs/video1/script.txt [target_runtime_mm:ss]

Prints word count, runtime at 140/145/150 wpm and at the pipeline's calm read (124 wpm),
and tells you how many words the target runtime needs. Rule: fix the script, never the speed.
"""
import sys

def mmss(sec):
    return f"{int(sec//60)}:{int(round(sec%60)):02d}"

def parse(t):
    if ':' in t:
        m, s = t.split(':')
        return int(m) * 60 + int(s)
    return int(t)

def main():
    if len(sys.argv) < 2:
        print(__doc__); sys.exit(1)
    text = open(sys.argv[1], encoding='utf-8').read()
    words = len(text.split())
    print(f"script: {sys.argv[1]}")
    print(f"words:  {words}")
    for wpm in (124, 140, 145, 150):
        tag = " (pipeline calm read, -10%)" if wpm == 124 else ""
        print(f"  {wpm} wpm -> {mmss(words / wpm * 60)}{tag}")
    if len(sys.argv) > 2:
        target = parse(sys.argv[2])
        need = target / 60 * 145
        print(f"target {mmss(target)}: needs about {int(round(need))} words at 145 wpm")
        gap = int(round(need)) - words
        if gap > 0:
            print(f"SHORT by {gap} words - write more script, do not speed up the voice")
        else:
            print("script is long enough for the target")

if __name__ == '__main__':
    main()
