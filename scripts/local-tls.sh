#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
umask 077
mkdir -p .local/tls
if [ -e .local/tls/localhost.crt ] || [ -e .local/tls/localhost.key ]; then
    test -s .local/tls/localhost.crt && test -s .local/tls/localhost.key
    exit
fi
openssl req -x509 -newkey rsa:3072 -nodes -sha256 -days 45 \
    -keyout .local/tls/localhost.key -out .local/tls/localhost.crt \
    -subj '/CN=localhost' -addext 'subjectAltName=DNS:localhost,IP:127.0.0.1' \
    -addext 'extendedKeyUsage=serverAuth'
