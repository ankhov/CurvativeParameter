"""Summarize the gateway's status and timing records from stdin."""

import argparse
import re
import sys


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--alert-5xx", action="store_true",
                        help="Exit 1 on server errors, 2 if no gateway records were read")
    args = parser.parse_args()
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
    if args.alert_5xx:
        if not requests:
            print("gateway status=no_data", file=sys.stderr)
            return 2
        if errors_5xx:
            print("gateway status=server_error", file=sys.stderr)
            return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
