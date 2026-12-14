"""Replication only: accept SDK 1.69's exact error marker before the exit code."""
from contextlib import contextmanager
import re
import middleware as relay

RESULT=re.compile(r'^EXECUTION RESULT of \[(?:shell|function)\]:\s*'
                  r'(?:\[An error occurred during execution\.\]\s*)?exit=([1-9]\d*)\b')

@contextmanager
def active():
    # The original code is sealed. One process, one relay, one trial at a time.
    old=relay.RESULT
    relay.RESULT=RESULT
    try:yield
    finally:relay.RESULT=old
