#!/bin/sh
set -e
if [ -f /etc/nginx/certs/fullchain.pem ] && [ -f /etc/nginx/certs/privkey.pem ]; then
  cp /etc/nginx/ssl.conf.available /etc/nginx/conf.d/ssl.conf
fi
