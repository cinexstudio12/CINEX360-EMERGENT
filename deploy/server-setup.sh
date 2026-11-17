#!/usr/bin/env bash
# One-time setup of a fresh Ubuntu 24.04 server (e.g. Oracle Cloud's free Ampere instance).
# deploy.sh runs it automatically with --setup; it's safe to run again.
set -euo pipefail

echo "== Updates and Docker"
sudo apt-get update -y
sudo DEBIAN_FRONTEND=noninteractive apt-get upgrade -y
sudo DEBIAN_FRONTEND=noninteractive apt-get install -y docker.io docker-compose-v2 unattended-upgrades netfilter-persistent iptables-persistent
sudo systemctl enable --now docker
sudo usermod -aG docker "$USER"

echo "== Open the web ports"
# Oracle's Ubuntu images block everything except SSH with local firewall rules, on top of the cloud Security List.
for proto_port in tcp:80 tcp:443 udp:443; do
  proto=${proto_port%%:*}; port=${proto_port##*:}
  sudo iptables -C INPUT -p "$proto" --dport "$port" -m conntrack --ctstate NEW -j ACCEPT 2>/dev/null \
    || sudo iptables -I INPUT 1 -p "$proto" --dport "$port" -m conntrack --ctstate NEW -j ACCEPT
done
sudo netfilter-persistent save

echo "== Swap (helps when building the website on a small server)"
if [ ! -f /swapfile ]; then
  sudo fallocate -l 4G /swapfile
  sudo chmod 600 /swapfile
  sudo mkswap /swapfile
  sudo swapon /swapfile
  echo '/swapfile none swap sw 0 0' | sudo tee -a /etc/fstab
fi

echo "== Automatic security updates"
sudo dpkg-reconfigure -f noninteractive unattended-upgrades

echo "== SSH: keys only, no root login"
# Oracle's images already work this way; this makes it explicit and survives image changes.
# The config is checked before SSH is reloaded, so a mistake can't lock us out.
sudo tee /etc/ssh/sshd_config.d/60-cinex360.conf >/dev/null <<'SSHD'
PasswordAuthentication no
KbdInteractiveAuthentication no
PermitRootLogin no
MaxAuthTries 4
X11Forwarding no
SSHD
if sudo sshd -t; then
  sudo systemctl reload ssh || sudo systemctl reload sshd
else
  echo "!! sshd config check failed; removing the change" && sudo rm -f /etc/ssh/sshd_config.d/60-cinex360.conf
fi

echo "== fail2ban (blocks IPs that keep failing SSH logins)"
sudo DEBIAN_FRONTEND=noninteractive apt-get install -y fail2ban
sudo tee /etc/fail2ban/jail.d/cinex360.local >/dev/null <<'JAIL'
[sshd]
enabled = true
backend = systemd
maxretry = 5
findtime = 10m
bantime = 1h
JAIL
sudo systemctl enable --now fail2ban
sudo systemctl restart fail2ban

echo "== App folder"
sudo mkdir -p /opt/cinex360
sudo chown "$USER":"$USER" /opt/cinex360

echo "Server ready."
