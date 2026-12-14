"""Summarize the gateway's status and timing records from stdin."""

import re
import sys


def main():
    requests = errors_4xx = errors_5xx = total_ms = peak_ms = 0
    pattern = re.compile(r"stand_http status=(\d{3}) seconds=(\d+)\.(\d{3})")
    for line in sys.stdin:
        match = pattern.fullmatch(line.strip())
        if not match:
            continue
        status, seconds, millis = map(int, match.groups())
        duration = 1000 * seconds + millis
        requests += 1
        errors_4xx += 400 <= status < 500
        errors_5xx += 500 <= status < 600
        total_ms += duration
        peak_ms = max(peak_ms, duration)
    mean_ms = total_ms / requests if requests else 0
    print(f"requests={requests} 4xx={errors_4xx} 5xx={errors_5xx} "
          f"mean_ms={mean_ms:.1f} max_ms={peak_ms}")


if __name__ == "__main__":
    main()
