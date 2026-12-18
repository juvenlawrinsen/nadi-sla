"""Curated public services and their request metadata."""

from typing import NamedTuple

from psycopg import Connection
from psycopg.types.json import Jsonb

INDONESIA = "Indonesia Public"
CLOUD = "Cloud & DNS"
DEVELOPER = "Developer Ecosystem"
GLOBAL = "Global Core"


class Target(NamedTuple):
    slug: str
    name: str
    url: str
    category: str
    region_label: str = "Global"
    accept: str | None = None


TARGETS = (
    Target(
        "bmkg-open-data",
        "BMKG Open Data",
        "https://data.bmkg.go.id/DataMKG/TEWS/autogempa.json",
        INDONESIA,
        "Indonesia",
    ),
    Target("bps-webapi", "BPS Web API Portal", "https://webapi.bps.go.id/", INDONESIA, "Indonesia"),
    # Both original portals (untan.ac.id and www.komdigi.go.id) repeatedly
    # returned 403 to the probe. Keep the slugs and use their public data portals.
    Target(
        "untan-portal",
        "Repository Universitas Tanjungpura",
        "https://repository.untan.ac.id/",
        INDONESIA,
        "Indonesia",
    ),
    Target(
        "komdigi-portal",
        "Satu Data Komdigi",
        "https://data.komdigi.go.id/",
        INDONESIA,
        "Indonesia",
    ),
    Target(
        "cloudflare-dns",
        "Cloudflare DNS",
        "https://cloudflare-dns.com/dns-query?name=example.com&type=A",
        CLOUD,
        accept="application/dns-json",
    ),
    Target("google-dns", "Google DNS", "https://dns.google/resolve?name=example.com&type=A", CLOUD),
    Target("cloudflare-trace", "Cloudflare Trace", "https://1.1.1.1/cdn-cgi/trace", CLOUD),
    Target("aws-health", "AWS Health", "https://health.aws.amazon.com/health/status", CLOUD),
    Target("github-api", "GitHub API", "https://api.github.com/zen", DEVELOPER),
    Target("pypi-simple", "PyPI Simple", "https://pypi.org/simple/", DEVELOPER),
    Target("npm-registry", "npm registry", "https://registry.npmjs.org/-/ping", DEVELOPER),
    Target("osv-api", "OSV API", "https://api.osv.dev/", DEVELOPER),
    Target(
        "vercel-status", "Vercel Status", "https://www.vercel-status.com/api/v2/status.json", GLOBAL
    ),
    Target(
        "github-status", "GitHub Status", "https://www.githubstatus.com/api/v2/status.json", GLOBAL
    ),
    Target("wikimedia-api", "Wikimedia API", "https://en.wikipedia.org/api/rest_v1/", GLOBAL),
    Target("httpbin-edge", "HTTPBin Edge", "https://httpbin.org/status/200", GLOBAL),
)


def seed_targets(conn: Connection) -> None:
    # Keep operator changes to is_active, expected_status and slo_target on reruns.
    with conn.cursor() as cur:
        cur.executemany(
            """
            INSERT INTO targets (slug, name, url, category, region_label, request_headers)
            VALUES (%s, %s, %s, %s, %s, %s)
            ON CONFLICT (slug) DO UPDATE SET
                name = EXCLUDED.name,
                url = EXCLUDED.url,
                category = EXCLUDED.category,
                region_label = EXCLUDED.region_label,
                request_headers = EXCLUDED.request_headers
            """,
            (
                (
                    target.slug,
                    target.name,
                    target.url,
                    target.category,
                    target.region_label,
                    Jsonb({"Accept": target.accept} if target.accept else {}),
                )
                for target in TARGETS
            ),
        )
