#!/bin/bash
# Only one heavy job at a time on this 16 GB Mac: scripts/heavy.sh <command...>
exec /usr/bin/lockf -k /tmp/luxe-heavy.lock "$@"
