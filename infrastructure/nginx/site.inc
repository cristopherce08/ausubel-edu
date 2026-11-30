server_tokens off;
root /usr/share/nginx/html;
client_max_body_size 64k;
add_header X-Content-Type-Options nosniff always;
add_header Referrer-Policy no-referrer always;
add_header Permissions-Policy "camera=(), microphone=(), geolocation=()" always;
add_header Content-Security-Policy "default-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self'; frame-ancestors 'none'; base-uri 'self'; form-action 'self'; object-src 'none'" always;

location /api/ {
    resolver 127.0.0.11 ipv6=off valid=10s;
    set $backend http://backend:8000;
    proxy_pass $backend;
    proxy_set_header Host $host;
    proxy_set_header X-Forwarded-Proto $scheme;
    proxy_http_version 1.1;
    proxy_buffering off;
    proxy_read_timeout 120s;
}

location = /api/library/upload {
    client_max_body_size 25m;
    client_body_timeout 20s;
    resolver 127.0.0.11 ipv6=off valid=10s;
    set $backend http://backend:8000;
    proxy_pass $backend;
    proxy_set_header Host $host;
    proxy_set_header X-Forwarded-Proto $scheme;
    proxy_http_version 1.1;
}

location /brand/ {
    try_files $uri =404;
    expires -1;
}

location / {
    try_files $uri $uri/ /index.html;
}
