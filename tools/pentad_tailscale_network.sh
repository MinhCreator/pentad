#!/bin/sh
# Called by the optional system unit. Keep the output filter in the app namespace until it dies.
set -eu
export PATH=/usr/sbin:/usr/bin:/sbin:/bin

namespace=pentad-tailscale
host_link=pentad-ts-host
peer_link=pentad-ts-peer
ready=/run/pentad-tailscale/network-ready

case "${1:-}" in
down)
    [ -f "$ready" ] || exit 0
    ip link delete "$host_link" 2>/dev/null || true
    nft delete table inet pentad_ts_uplink 2>/dev/null || true
    ip netns delete "$namespace" 2>/dev/null || true
    rm -f "$ready"
    exit 0
    ;;
up) ;;
*) exit 2 ;;
esac

# The admin supplies an unused /30 (three octets, followed here by .0/30).
case "${PENTAD_TAILSCALE_PREFIX:-}" in
    ''|*[!0-9.]*) exit 2 ;;
esac
case "${PENTAD_TAILSCALE_UPLINK:-}" in
    ''|*[!a-zA-Z0-9_.:-]*) exit 2 ;;
esac
prefix=$PENTAD_TAILSCALE_PREFIX
uplink=$PENTAD_TAILSCALE_UPLINK
if [ "$(cat /proc/sys/net/ipv4/ip_forward)" != 1 ]; then
    echo 'The Tailscale namespace needs IPv4 forwarding on the host.' >&2
    exit 1
fi
ip link show dev "$uplink" >/dev/null
if ip link show dev "$host_link" >/dev/null 2>&1 || nft list table inet pentad_ts_uplink >/dev/null 2>&1; then
    echo 'The Pentad Tailscale interface or firewall table already exists.' >&2
    exit 1
fi

ip netns add "$namespace"
link_created=0
table_created=0
rollback() {
    if [ "$link_created" = 1 ]; then ip link delete "$host_link" || true; fi
    if [ "$table_created" = 1 ]; then nft delete table inet pentad_ts_uplink || true; fi
    ip netns delete "$namespace" || true
}
trap rollback EXIT
trap 'exit 1' HUP INT TERM
ip netns exec "$namespace" test /etc/resolv.conf -ef "/etc/netns/$namespace/resolv.conf"
ip netns exec "$namespace" test /etc/nsswitch.conf -ef "/etc/netns/$namespace/nsswitch.conf"
ip netns exec "$namespace" nft -f - <<'EOF'
table inet pentad_app {
    chain output {
        type filter hook output priority filter; policy drop;
        oifname "lo" accept
        meta skuid 0 accept
        ip daddr 100.64.0.0/10 drop
        ip6 daddr fd7a:115c:a1e0::/48 drop
        oifname "tailscale0" accept
    }
}
EOF

ip link add "$host_link" type veth peer name "$peer_link" netns "$namespace"
link_created=1
ip address add "$prefix.1/30" dev "$host_link"
ip -n "$namespace" address add "$prefix.2/30" dev "$peer_link"
ip -n "$namespace" link set lo up
ip -n "$namespace" link set "$peer_link" up
ip -n "$namespace" route add default via "$prefix.1"

nft -f - <<EOF
table inet pentad_ts_uplink {
    chain input {
        type filter hook input priority filter; policy accept;
        iifname "$host_link" drop
    }
    chain forward {
        type filter hook forward priority filter; policy accept;
        iifname "$host_link" oifname "$uplink" ip saddr $prefix.2 accept
        iifname "$host_link" drop
        iifname "$uplink" oifname "$host_link" ip daddr $prefix.2 ct state established,related accept
        oifname "$host_link" drop
    }
    chain postrouting {
        type nat hook postrouting priority srcnat; policy accept;
        oifname "$uplink" ip saddr $prefix.2 masquerade
    }
}
EOF
table_created=1
ip link set "$host_link" up
touch "$ready"
trap - EXIT HUP INT TERM
