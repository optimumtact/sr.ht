#!/bin/sh
set -eu

SNIPPETS=/etc/nginx/snippets/srht
RUNTIME_SNIPPETS=/etc/nginx/snippets/srht-runtime
mkdir -p "$RUNTIME_SNIPPETS"

case "${NGINX_BEHIND_TRAEFIK:-false}" in
    true|1|yes|on)
        PORT_IN_REDIRECT="$SNIPPETS/port-in-redirect-off.conf"
        ;;
    false|0|no|off|'')
        PORT_IN_REDIRECT="$SNIPPETS/port-in-redirect-on.conf"
        ;;
    *)
        echo "NGINX_BEHIND_TRAEFIK must be true or false" >&2
        exit 2
        ;;
esac

REMOTE_USER="$SNIPPETS/remote-user-clear.conf"
UPLOAD_POLICY="$SNIPPETS/upload-policy-public.conf"
case "${NGINX_BEHIND_AUTH_PROXY:-false}" in
    true|1|yes|on)
        # Trust Remote-User only when the upstream authentication proxy is trusted.
        REMOTE_USER="$SNIPPETS/remote-user-pass.conf"
        UPLOAD_POLICY="$SNIPPETS/upload-policy-auth.conf"
        # Do not let a fresh browser/shared cache bypass proxy authentication.
        ;;
    false|0|no|off|'')
        ;;
    *)
        echo "NGINX_BEHIND_AUTH_PROXY must be true or false" >&2
        exit 2
        ;;
esac

ln -sfn "$PORT_IN_REDIRECT" "$RUNTIME_SNIPPETS/port-in-redirect.conf"
ln -sfn "$REMOTE_USER" "$RUNTIME_SNIPPETS/remote-user.conf"
ln -sfn "$UPLOAD_POLICY" "$RUNTIME_SNIPPETS/upload-policy.conf"

exec nginx -g 'daemon off;'
