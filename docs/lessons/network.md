# Network lessons

Reaching a home server from outside, and publishing a site from it, on a residential line.

## Publish a site through a Cloudflare Tunnel instead of a port forward

A proxied DNS record pointing at a router port forward depends on the router's dynamic DNS, an open
inbound port and a public address, and many residential lines (DS-Lite, CGNAT) have no public IPv4
at all. `cloudflared` dials out and forwards each hostname to the local reverse proxy, so the host
needs no inbound 443, no forward and no public address. Afterwards 443 needs an allow for the LAN at
most; remove the CDN-range allows the forward needed, and verify the origin certificate in the tunnel
rather than turning verification off.

In the blueprint: the `cloudflare_tunnel` role, and the `firewall` role's `firewall_https_sources`
(leave it at `[lan]` or empty with a tunnel).

## Keep the tunnel token off cloudflared's command line

The dashboard's run commands pass the token as `cloudflared tunnel run --token <token>`, which puts
it in the process list, readable by every local user; on a host where agents run as their own users
that is every agent, and whoever has the token can serve your hostnames. Give it to the service
through a root-only file instead: `cloudflared service install` writes `/etc/cloudflared/token` and
uses `--token-file`; a unit of your own can read a root-only environment file with `TUNNEL_TOKEN`,
which lets the process itself run as an unprivileged dynamic user. An apt upgrade leaves the old
process running either way; a systemd path unit on the binary restarts it.

In the blueprint: the `cloudflare_tunnel` role (`/etc/cloudflared/tunnel.env`, `cloudflared-upgrade.path`).

## The dashboard creates a tunnel CNAME only where no record exists

Adding a public hostname route in the Cloudflare dashboard creates the `<tunnel-id>.cfargotunnel.com`
CNAME only when the name has no DNS record, and saves the route either way. A host with an existing
record keeps using the old path; delete the record first and the host is offline until a CNAME is
added by hand. Add the route, then edit the existing CNAME's target to the tunnel, with no gap, and
check DNS afterwards.

## Prove a host uses the tunnel with cloudflared's request counter

Through the tunnel or through the old proxied record, the response looks the same: both arrive
through Cloudflare. Read `cloudflared`'s metrics endpoint (`/metrics`, `total_requests`) before and
after one request; if the counter did not move, the request took the old path. For cloudflared in a
container, run the `curl` in its network namespace (`nsenter -t <pid> -n`); the blueprint's role
serves the metrics on `cloudflare_tunnel_metrics` on the host.

## A resolver caches an early NXDOMAIN for a new name

Querying a hostname before its record exists makes your resolver cache the NXDOMAIN, and the name
keeps failing locally after the record is live. Test new names through DNS-over-HTTPS to bypass the
local cache: `curl --doh-url https://cloudflare-dns.com/dns-query https://new.example.com/`.

## Server-sent events stream through cloudflared without changing its settings

The risk for a streaming endpoint (an MCP server's SSE, say) is that the tunnel buffers it. Tested
with events a second apart, cloudflared delivered each one on time with the origin's
"Disable chunked encoding" option left unchecked, so do not reach for that option first. Keep a
small anonymous streaming probe on the server and time its events after any tunnel, proxy or DNS
change.

## Tailscale reaches a host on a line without a public IPv4

On DS-Lite or CGNAT a router VPN works over IPv6 only and fails from IPv4-only networks (many hotel
and mobile networks). Tailscale nodes dial out and traverse NAT or use relays, so no inbound port and
no public address are needed. Join a server as a tagged node (`--advertise-tags=tag:server`, declared
in `tagOwners`): the auth key is used once at join, and tagged nodes have key expiry off, so the
host never needs re-authentication. Plain key-based SSH over the tailnet avoids Tailscale SSH's
interactive `check` re-auth, which breaks unattended Ansible runs.

In the blueprint: the `tailscale` role.

## ufw drops tailnet traffic unless it trusts `tailscale0`

The node shows as connected, yet SSH over the tailnet times out: an SSH allowlist for the LAN does
not cover traffic arriving on `tailscale0` from `100.x` addresses. Allow the interface:
`ufw allow in on tailscale0` (`community.general.ufw` with `direction: in, interface: tailscale0`).
The failure is silent; nothing logs a refusal you would look for.

Trusting the interface makes the tailnet policy the only filter in front of the host, and
Tailscale's default policy allows everything: every device on the tailnet, a guest's or a shared
one included, reaches every port the host listens on. Narrow the policy before you rely on the
trust (next lesson).

In the blueprint: `firewall_trusted_interfaces: [tailscale0]` in the `firewall` role.

## Keep the tailnet policy in git, with tests, and push it through the API

Grant per destination (your own devices, the host's SSH and HTTPS, the exit node) and add `tests`:
Tailscale runs them on every change and rejects a policy that fails, so one test that proves your
own SSH access and one that proves the host's other ports stay closed guard both directions. Push
the file from the playbook with an OAuth client that has the `policy_file` scope: validate first,
then write with `If-Match` on the ETag you compared, so a console edit made in between fails the run
instead of being lost. Compare whitespace-blind: Tailscale stores the file in its own layout, and a
byte compare pushes on every deploy.

In the blueprint: `tailscale-policy.example.hujson` and the `tailscale` role (`tailscale_policy_file`).

## Trust an identity header only on a port that only the proxy's user can reach

`tailscale serve` sets `Tailscale-User-Login` and strips client copies, so an app behind it can admit
a user by that header. But any local process that can reach the app's loopback port can send the
header itself. Close the port to every uid except the proxy's (root, for `tailscaled`) with an
nftables `meta skuid` rule; requests from the server's own tagged node carry no user identity, so
test end to end from a user device.

In the blueprint: the `agent_browser` role's `cdp-guard` table applies the same per-uid rule to
DevTools ports; the same rule protects an app port of your own.

## Two interfaces in one subnet: a repeater makes the host lose its wired LAN route

A host on cable and Wi-Fi in the same subnet suddenly sends all LAN traffic over Wi-Fi: the wired
interface keeps its address and default route, but its LAN prefix route is gone. Linux answers ARP
for any of its addresses on any interface, so the Wi-Fi side also answers for the wired address; a
Wi-Fi repeater that rewrites its clients' MACs to its own passes that answer on, and
NetworkManager's address-conflict detection on the wired side sees its own address claimed by
another host and withdraws the route. The journal names it in one line,
`conflict detected for IP address ... with host <the repeater's MAC>`, often days before anyone
notices. `arp_ignore=1` and `arp_announce=2` end the flux, but did not hold after a power cut; only
keeping Wi-Fi off while the cable works did.

In the blueprint: `base_arp_strict` in the `base` role, `raspberry_pi_wifi_fallback` in the
`raspberry_pi` role.

## A VM on a Mac reaches the Mac's own `127.0.0.1`

A service that listens on the Mac's loopback looks private, and a page there may even trust a header that only a
local proxy is supposed to set. Lima answers the VM's gateway address (`host.lima.internal`) with the Mac's loopback,
so everything in the VM can open it, and through the Mac also the router, the home network and the tailnet. Agents that
read the open web should have none of that. Filter in the VM by user, reject the private ranges, and prove it
with a real attempt and a counter, because a refused connection may just be a closed port. Root in the VM stays
free, so a page on the Mac that trusts a header needs a secret of its own as well.

In the blueprint: the `net_guard` role.

## IPv6 forwarding for an exit node can take the host's own IPv6 away

A Tailscale exit node or subnet router needs IP forwarding, and guides turn it on for IPv4 and IPv6 alike. With IPv6
forwarding on, Linux ignores router announcements unless `accept_ra` is 2, so a host that learned its IPv6 route that way
can lose it, hours later, when the old one runs out. Where the host is itself reached over IPv6, leave it off; the exit
node then carries IPv4.

In the blueprint: `tailscale_ipv6_forwarding` in the `tailscale` role.
