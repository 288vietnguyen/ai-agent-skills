#!/usr/bin/env bash
# Generate RSA-2048 key pair for JWT RS256 signing.
# Run once before starting the service:  bash generate_keys.sh
set -euo pipefail

mkdir -p keys
openssl genrsa -out keys/private.pem 2048
openssl rsa -in keys/private.pem -pubout -out keys/public.pem
chmod 600 keys/private.pem
echo "Keys written to keys/private.pem and keys/public.pem"
