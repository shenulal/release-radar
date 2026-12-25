"""Assigns a category and a licence model (open source, paid, ...) to every row.

Facts win over guesses: a licence declared by GitHub, a foundation or the curated
catalog is used as is; only then is the text searched for evidence.
"""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Iterable, Optional

OPEN, PAID, FREEMIUM, FREE, SOURCE_AVAILABLE, UNKNOWN = (
    "Open source", "Paid", "Freemium", "Free", "Source-available", "Unknown")
OTHER = "Other"

CATALOG = json.loads((Path(__file__).parent / "catalog.json").read_text("utf-8"))


def _words(*alternatives: str) -> "re.Pattern[str]":
    return re.compile(r"(?<![a-z0-9])(?:" + "|".join(alternatives) + r")(?![a-z0-9])", re.I)


# Ordered: specific subjects first, generic ones last. Most hits wins; order breaks ties.
RULES = [
    ("Web Browsers", _words("browsers?", "firefox", "chrom(e|ium)", "vivaldi", "brave", "opera", "safari",
                            "microsoft edge", "webkit")),
    ("Mobile", _words("mobile apps?", "(ios|android)( (and|&) (ios|android))? apps?", "flutter", "react native",
                      "swiftui", "kotlin multiplatform", "app store", "play store")),
    ("Operating Systems", _words("operating systems?", "linux distro(s)?", "linux distributions?", "distro", "kernel",
                                 "ubuntu", "debian", "fedora", "arch linux", "linux mint", "opensuse", "almalinux",
                                 "rocky linux", "rhel", "nixos", "freebsd", "openbsd", "netbsd", "windows (10|11)",
                                 "windows server", "macos", "ipados", "ios", "watchos", "tvos", "visionos",
                                 "chromeos", "android \\d+", "kde plasma", "gnome \\d+", "wine")),
    ("Databases & Storage", _words("databases?", "postgres(ql)?", "mysql", "mariadb", "sqlite", "mongodb", "redis",
                                   "valkey", "cassandra", "clickhouse", "duckdb", "elasticsearch", "opensearch",
                                   "sql", "nosql", "vector (store|db|search)", "key[- ]value", "object storage",
                                   "time[- ]series", "data ?store", "orm", "backups?", "file ?system", "storage")),
    ("Containers & Kubernetes", _words("kubernetes", "k8s", "docker", "containers?", "containerd", "podman", "helm",
                                       "service mesh", "istio", "cni", "openshift")),
    ("Security & Privacy", _words("security", "vulnerabilit(y|ies)", "cve", "encrypt(ion|ed)", "passwords?",
                                  "authentication", "authorization", "sso", "oauth", "identity", "firewall", "vpn",
                                  "privacy", "malware", "antivirus", "pentest(ing)?", "secrets?", "zero[- ]trust",
                                  "siem", "tls", "openssl", "ssh", "wireguard", "tor", "compliance")),
    ("AI & Machine Learning", _words("ai", "a\\.i\\.", "llms?", "gpt(-?\\d\\S*)?", "machine learning", "deep learning",
                                     "neural", "genai", "generative", "chatbots?", "agents?", "agentic", "copilot",
                                     "rag", "diffusion", "transformers?", "embeddings?", "inference", "prompts?",
                                     "hugging ?face", "openai", "chatgpt", "claude", "gemini", "mistral", "ollama", "langchain",
                                     "mcp", "text[- ]to[- ](speech|image|video)", "speech", "computer vision",
                                     "pytorch", "tensorflow", "fine[- ]tun(e|ing)", "models?")),
    ("Data & Analytics", _words("analytics", "big data", "etl", "data (pipelines?|engineering|warehouse|lake)",
                                "lakehouse", "stream(ing)? processing", "spark", "kafka", "flink", "airflow",
                                "business intelligence", "dashboards?", "visuali[sz]ation", "geospatial", "search")),
    ("DevOps & Observability", _words("ci/cd", "continuous (integration|delivery)", "devops", "deploy(ments?|s)?",
                                      "terraform", "ansible", "infrastructure as code", "iac", "gitops", "pipelines?",
                                      "monitoring", "observability", "metrics", "logging", "tracing", "telemetry",
                                      "prometheus", "grafana", "automation", "workflows?", "provisioning", "sre")),
    ("Cloud & Infrastructure", _words("cloud", "aws", "amazon (ec2|s3|rds|bedrock|eks|ecs)\\S*", "azure", "gcp",
                                      "serverless", "virtuali[sz]ation", "hypervisor", "virtual machines?", "vms?",
                                      "hosting", "cdn", "edge", "infrastructure", "cluster")),
    ("Networking & Web Servers", _words("network(ing|s)?", "prox(y|ies)", "load balanc(er|ing)", "dns", "http",
                                        "web server", "nginx", "routers?", "wi-?fi", "api gateway", "gateway", "mqtt",
                                        "messaging", "message (queue|broker)", "grpc", "rpc", "websockets?", "smtp",
                                        "e-?mail", "torrent", "bittorrent", "p2p", "ftp")),
    ("Mobile", _words("mobile", "ios apps?", "android", "flutter", "react native", "swiftui", "iphone", "ipad")),
    ("Games & Graphics", _words("games?", "gaming", "game engine", "godot", "unity", "unreal", "steam", "emulators?",
                                "3d", "render(ing|er)", "gpu", "graphics", "vulkan", "opengl", "shaders?", "mesa")),
    ("Design & Media", _words("design", "figma", "ui kit", "icons?", "fonts?", "photos?", "images?", "video", "audio",
                              "music", "podcasts?", "media", "animation", "drawing", "paint(ing)?", "svg", "pdf",
                              "screenshots?", "camera", "media (server|player|streaming)", "streaming")),
    ("Languages & Runtimes", _words("programming language", "language", "compilers?", "interpreters?", "runtime",
                                    "jdk", "jvm", "openjdk", "java \\d+", "python \\d\\S*", "rust \\d\\S*",
                                    "go \\d\\S*", "ruby \\d\\S*", "php \\d\\S*", "typescript", "node\\.?js", "wasm",
                                    "webassembly", "kotlin", "swift", "scala", "elixir", "zig", "llvm", "gcc")),
    ("Frameworks & Libraries", _words("frameworks?", "librar(y|ies)", "sdks?", "toolkit", "components?", "react",
                                      "vue", "angular", "svelte", "django", "rails", "laravel", "spring", "\\.net",
                                      "next\\.?js", "bindings", "xml", "json", "parser", "plugin")),
    ("Developer Tools", _words("developers?", "dev ?tools?", "ide", "code editor", "editor", "cli", "command[- ]line",
                               "terminal", "shell", "git", "github", "gitlab", "debugg(er|ing)", "linter",
                               "formatter", "testing", "tests?", "build (tool|system)", "package manager", "apis?",
                               "code review", "coding", "programming", "code", "open[- ]source", "repositor(y|ies)")),
    ("Productivity & Business", _words("productivity", "notes?", "note-taking", "knowledge base", "calendar", "todo", "tasks?",
                                       "project management", "crm", "erp", "invoic(e|ing)", "accounting",
                                       "e-?commerce", "marketing", "sales", "hr", "collaboration", "chat",
                                       "meetings?", "office", "spreadsheets?", "documents?", "wiki", "cms", "blog",
                                       "no-?code", "low-?code", "forms?", "scheduling", "finance", "startups?",
                                       "saas", "customers?", "teams?", "business", "content")),
    ("Hardware & Devices", _words("firmware", "drivers?", "raspberry pi", "arduino", "iot", "embedded", "devices?",
                                  "hardware", "bios", "uefi", "nvidia", "amd", "intel", "risc-v", "robot(ics|s)?",
                                  "3d print(ing|er)", "smart home", "home assistant")),
    ("Desktop Apps & Utilities", _words("utilit(y|ies)", "file manager", "desktop", "apps?", "tools?", "windows",
                                        "mac", "launcher", "clipboard", "converter", "downloader", "viewer", "client",
                                        "player", "manager")),
]
CATEGORIES = list(dict.fromkeys(name for name, _ in RULES)) + [OTHER]

_OPEN_TEXT = _words("open[- ]source(d)?", "foss", "floss", "free software", "libre", "a?gpl(v\\d)?", "lgpl",
                    "mit[- ]licen[sc]ed?", "apache[- ]licen[sc]ed?", "apache 2(\\.0)?", "bsd[- ]licen[sc]ed?",
                    "community edition", "self[- ]host(ed|able)")
_FREEMIUM_TEXT = _words("freemium", "free (tier|plan|trial)", "pro plan", "premium", "upgrade to pro")
_PAID_TEXT = _words("paid", "subscription", "commercial", "enterprise edition", "licen[sc]e required", "shareware",
                    "per (seat|user|month)", "\\$\\d+")
_FREE_TEXT = _words("free", "freeware", "no sign-?up", "at no cost")
_OPEN_HOSTS = re.compile(r"^https?://(www\.)?(github\.com|gitlab\.com|codeberg\.org|sourceforge\.net|sr\.ht)/", re.I)
_OSI = re.compile(r"^(apache|mit|bsd|gpl|lgpl|agpl|mpl|isc|unlicense|epl|cc0|zlib|artistic|bsl-1|0bsd|eupl|"
                  r"postgresql|python|ofl|wtfpl|cddl|upl|ncsa|openrail|cc-by)", re.I)
_NAME_KEY = re.compile(r"[^a-z0-9+#.]+")


def _best(text: str) -> Optional[str]:
    """The category with the most vocabulary hits; the earlier (more specific) rule wins a tie."""
    best, hits = None, 0
    for name, pattern in RULES:
        found = len({match.group(0).lower() for match in pattern.finditer(text)})
        if found > hits:
            best, hits = name, found
    return best


def categorize(text: str, default: str = OTHER, hint: str = "") -> str:
    """Category by what the row says about itself; topics (the hint) only break silence."""
    return _best(text) or (_best(hint) if hint else None) or default


def _known_products() -> "list[tuple[str, str]]":
    pairs = [(product, licence) for licence, products in CATALOG["known_products"].items() for product in products]
    return sorted(pairs, key=lambda pair: -len(pair[0]))  # longest name first: 'windows server' before 'windows'


_KNOWN = _known_products()


def known_license(name: str) -> Optional[str]:
    """Look a product up in the curated catalog by the start of its name."""
    key = " " + _NAME_KEY.sub(" ", name.lower()).strip() + " "
    for product, licence in _KNOWN:
        if key.startswith(" " + product + " "):
            return licence
    return None


def license_from_spdx(spdx: Optional[str]) -> str:
    """Map a declared licence identifier to a licence model."""
    if not spdx or spdx.upper() in ("NOASSERTION", "OTHER", "UNKNOWN"):
        return UNKNOWN
    if spdx.upper().startswith(("BUSL", "SSPL", "ELASTIC", "FSL", "RSAL", "CC-BY-NC", "POLYFORM")):
        return SOURCE_AVAILABLE
    return OPEN if _OSI.search(spdx) else SOURCE_AVAILABLE


def infer_license(name: str, text: str, url: str = "") -> str:
    """Best-effort licence model from the catalog, then wording, then the link."""
    found = known_license(name)
    if found:
        return found
    if _OPEN_TEXT.search(text):
        return OPEN
    if _FREEMIUM_TEXT.search(text):
        return FREEMIUM
    if _PAID_TEXT.search(text):
        return PAID
    if _OPEN_HOSTS.search(url):
        return OPEN
    return FREE if _FREE_TEXT.search(text) else UNKNOWN


def endoflife_license(slug: str, category: str, tags: Iterable[str]) -> str:
    """Licence model for an endoflife.date product: curated overrides, then vendor defaults."""
    rules = CATALOG["endoflife"]
    for licence, slugs in rules["overrides"].items():
        if slug in slugs:
            return licence
    if category in rules["paid_categories"] or set(tags) & set(rules["paid_vendors"]):
        return PAID
    return OPEN


def classify(row: dict, hint: str = "", category: str = "", licence: str = "",
             category_fallback: str = "", licence_fallback: str = "") -> dict:
    """Return a copy of the row with 'category' and 'license' filled in."""
    own = " ".join((row["name"], row["use"]))
    text = " ".join((own, hint))
    chosen = category or row.get("category") or categorize(own, category_fallback or OTHER, hint)
    model = licence or row.get("license") or infer_license(row["name"], text, row["url"])
    if model == UNKNOWN and licence_fallback:
        model = licence_fallback
    return {**row, "category": chosen, "license": model}
