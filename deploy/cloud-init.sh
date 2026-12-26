#!/bin/bash
# Oracle Cloud: instance yaradarkən "cloud-init script" sahəsinə yapışdırılır. Yalnız PASSWORD sətrini doldurun.
REPO="https://github.com/ShahinSalimov/Reklam-sistemi.git"
PASSWORD="DEYISIN"

set -eux
exec > /var/log/reklam-setup.log 2>&1
if [ "$PASSWORD" = "DEYISIN" ] || [ ${#PASSWORD} -lt 10 ]; then echo "Parol ən azı 10 simvol olmalıdır"; exit 1; fi
apt-get update
DEBIAN_FRONTEND=noninteractive apt-get install -y docker.io git curl
# Oracle-ın Ubuntu şəklində 80 və 443 portları bağlı gəlir
iptables -I INPUT 1 -p tcp -m multiport --dports 80,443 -j ACCEPT
netfilter-persistent save || true
git clone --depth 1 "$REPO" /opt/studio
docker build -t studio /opt/studio
docker run -d --name studio --restart always -p 127.0.0.1:8000:8000 -e APP_PASSWORD="$PASSWORD" -v studio-data:/srv/data \
  -e HF_HOME=/srv/data/models -e HF_HUB_DISABLE_XET=1 studio
IP=$(curl -fsS https://api.ipify.org)
# pulsuz HTTPS ünvanı: https://<IP-tire-ilə>.sslip.io
docker run -d --name caddy --restart always --network host -v caddy-data:/data caddy:2 \
  caddy reverse-proxy --from "${IP//./-}.sslip.io" --to 127.0.0.1:8000
echo "HAZIRDIR: https://${IP//./-}.sslip.io"
