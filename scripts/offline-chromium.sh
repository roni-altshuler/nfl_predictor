#!/bin/sh
set -eu
# The server fixture cannot intercept browser requests for live scores or images.
# Keep Playwright's local routes and synthetic responses, and disable remote DNS.
browser=${AUDIT_CHROMIUM_BIN:-$(node -p 'require("playwright").chromium.executablePath()')}
exec "$browser" --no-proxy-server --host-resolver-rules="MAP * ~NOTFOUND, EXCLUDE 127.0.0.1, EXCLUDE localhost" "$@"
