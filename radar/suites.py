"""Product suites that publish machine-readable release data:
Apache Software Foundation, endoflife.date, HashiCorp, JetBrains and the CNCF landscape."""
from __future__ import annotations

import re
import urllib.parse

from . import classify, github, net
from .text import PRERELEASE, clean, is_future, item, stamp

APACHE = "https://projects.apache.org/json/foundation/"
APACHE_CATEGORIES = {
    "big-data": "Data & Analytics", "data-engineering": "Data & Analytics", "hadoop": "Data & Analytics",
    "geospatial": "Data & Analytics", "search": "Data & Analytics", "database": "Databases & Storage",
    "sql": "Databases & Storage", "library": "Frameworks & Libraries", "xml": "Frameworks & Libraries",
    "web-framework": "Frameworks & Libraries", "javaee": "Frameworks & Libraries", "osgi": "Frameworks & Libraries",
    "build-management": "Developer Tools", "testing": "Developer Tools", "ide": "Developer Tools",
    "sdk": "Developer Tools", "network-server": "Networking & Web Servers", "network-client": "Networking & Web Servers",
    "http": "Networking & Web Servers", "httpd-module": "Networking & Web Servers", "mail": "Networking & Web Servers",
    "integration": "Networking & Web Servers", "cloud": "Cloud & Infrastructure", "kubernetes": "Containers & Kubernetes",
    "security": "Security & Privacy", "identity-management": "Security & Privacy", "ai": "AI & Machine Learning",
    "agentic runtime": "AI & Machine Learning", "mobile": "Mobile", "iot": "Hardware & Devices",
    "graphics": "Design & Media", "content": "Productivity & Business", "workflows": "DevOps & Observability"}
# The version starts at the first separator that is followed by a digit: 'Log4j-2.25.6' keeps its '4j'.
_RELEASE_NAME = re.compile(r"^(.*?)[-_ ]v?(\d[\w.+-]*)$")
_RELEASE_NAME_GLUED = re.compile(r"^(.*?[A-Za-z])v?(\d+\.\d[\w.+-]*)$")

EOL_CATEGORIES = {"os": "Operating Systems", "database": "Databases & Storage", "lang": "Languages & Runtimes",
                  "framework": "Frameworks & Libraries", "device": "Hardware & Devices",
                  "service": "Cloud & Infrastructure", "standard": "Security & Privacy"}
EOL_TAG_CATEGORIES = {"web-browser": "Web Browsers", "web-server": "Networking & Web Servers",
                      "kubernetes": "Containers & Kubernetes", "managed-kubernetes": "Containers & Kubernetes",
                      "llm": "AI & Machine Learning", "linux-distribution": "Operating Systems",
                      "java-distribution": "Languages & Runtimes", "build-tool": "Developer Tools",
                      "mobile-phone": "Hardware & Devices", "database": "Databases & Storage"}
EOL_KINDS = {"os": "Operating system", "database": "Database", "lang": "Programming language or runtime",
             "framework": "Framework or library", "device": "Hardware device", "service": "Managed cloud service",
             "server-app": "Server application", "app": "Application", "standard": "Standard"}
EOL_TAG_KINDS = {"linux-distribution": "Linux distribution", "java-distribution": "Java distribution (JDK build)",
                 "web-server": "Web server", "web-browser": "Web browser", "build-tool": "Build tool",
                 "managed-kubernetes": "Managed Kubernetes service", "llm": "AI model service",
                 "mobile-phone": "Mobile phone", "bsd-distribution": "BSD distribution"}
EOL_SUITES = {"apache": "Apache", "cncf": "CNCF", "amazon": "AWS", "microsoft": "Microsoft", "google": "Google",
              "apple": "Apple", "oracle": "Oracle", "red-hat": "Red Hat", "vmware": "VMware", "hashicorp": "HashiCorp",
              "atlassian": "Atlassian", "ibm": "IBM", "elastic": "Elastic", "suse": "SUSE", "cisco": "Cisco",
              "eclipse": "Eclipse", "gitlab": "GitLab", "jetbrains": "JetBrains", "nvidia": "NVIDIA", "meta": "Meta",
              "proxmox": "Proxmox", "progress": "Progress", "nutanix": "Nutanix", "veeam": "Veeam",
              "palo-alto-networks": "Palo Alto Networks", "alibaba": "Alibaba", "linux-foundation": "Linux Foundation"}

CNCF_CATEGORIES = {"Observability and Analysis": "DevOps & Observability", "Provisioning": "DevOps & Observability",
                   "Runtime": "Containers & Kubernetes", "Orchestration & Management": "Containers & Kubernetes",
                   "App Definition and Development": "Developer Tools", "Serverless": "Cloud & Infrastructure",
                   "Platform": "Cloud & Infrastructure", "Wasm": "Languages & Runtimes"}
CNCF_SUBCATEGORIES = {"Database": "Databases & Storage", "Cloud Native Storage": "Databases & Storage",
                      "Security & Compliance": "Security & Privacy", "Key Management": "Security & Privacy",
                      "Cloud Native Network": "Networking & Web Servers", "Service Proxy": "Networking & Web Servers",
                      "API Gateway": "Networking & Web Servers", "Streaming & Messaging": "Data & Analytics",
                      "Continuous Integration & Delivery": "DevOps & Observability",
                      "Automation & Configuration": "DevOps & Observability"}


def apache_name(release: str) -> "tuple[str, str]":
    """'Maven-Daemon-1.1.0' -> ('Apache Maven Daemon', '1.1.0')"""
    match = _RELEASE_NAME.match(release) or _RELEASE_NAME_GLUED.match(release)
    product, version = (match.group(1), match.group(2)) if match else (release, "")
    product = re.sub(r"[-_]+", " ", product).strip() or release
    return (product if product.lower().startswith("apache") else "Apache " + product), version


def apache_project(projects: dict, committee: str, product: str) -> dict:
    """The catalog entry that best describes one released product of a committee."""
    family = {key: value for key, value in projects.items() if value.get("pmc") == committee or key == committee}
    wanted = re.sub(r"[^a-z0-9]", "", product.lower().replace("apache", ""))
    for key, value in family.items():
        if re.sub(r"[^a-z0-9]", "", (value.get("name") or key).lower().replace("apache", "")) == wanted:
            return value
    return family.get(committee) or next(iter(family.values()), {})


def from_apache(cfg: dict, since: str) -> "list[dict]":
    """Every release recorded by the Apache Software Foundation, with the project's own description."""
    releases, projects = net.get_json(APACHE + "releases.json"), net.get_json(APACHE + "projects.json")
    rows = []
    for committee, entries in releases.items():
        for release, date in entries.items():
            if not date or date < since[:10] or is_future(date + "T00:00:00Z"):
                continue
            product, version = apache_name(release)
            if cfg.get("skip_prereleases", True) and PRERELEASE.search(version):
                continue
            project = apache_project(projects, committee, product)
            tags = [tag.lower() for tag in project.get("category") or []]
            category = next((APACHE_CATEGORIES[tag] for tag in tags if tag in APACHE_CATEGORIES), "")
            url = project.get("download-page") or project.get("homepage") or f"https://{committee}.apache.org/"
            row = item(f"{product} {version}".strip(), project.get("shortdesc") or project.get("description"), url,
                       date, "New version", "Apache Software Foundation", suite="Apache", lic="Apache-2.0",
                       license=classify.OPEN)
            rows.append(classify.classify(row, category=category, category_fallback="Frameworks & Libraries"))
    return rows


def eol_describe(product: dict, release: dict) -> str:
    kind = next((EOL_TAG_KINDS[tag] for tag in product["tags"] if tag in EOL_TAG_KINDS),
                EOL_KINDS.get(product["category"], "Software"))
    notes = [kind]
    if release.get("isLts"):
        notes.append("long-term support release")
    if release.get("eolFrom"):
        notes.append(f"supported until {release['eolFrom']}")
    return " · ".join(notes)


def from_endoflife(cfg: dict, since: str) -> "list[dict]":
    """All products tracked by endoflife.date: new release cycles and their latest patch versions."""
    known_use = cfg.get("descriptions", {})
    rows = []
    for product in net.get_json("https://endoflife.date/api/v1/products/full")["result"]:
        slug, label, tags = product["name"], product["label"], product.get("tags") or []
        if slug in cfg.get("skip", []):
            continue
        category = next((EOL_TAG_CATEGORIES[tag] for tag in tags if tag in EOL_TAG_CATEGORIES),
                        EOL_CATEGORIES.get(product["category"], ""))
        suite = next((EOL_SUITES[tag] for tag in tags if tag in EOL_SUITES), "")
        licence = classify.endoflife_license(slug, product["category"], tags)
        page = (product.get("links") or {}).get("html") or f"https://endoflife.date/{slug}"
        for release in product.get("releases") or []:
            latest = release.get("latest") or {}
            versions = {release.get("label") or release["name"]: (release.get("releaseDate"), page)}
            if latest.get("name") and latest.get("date"):
                versions[latest["name"]] = (latest["date"], latest.get("link") or page)
            for version, (date, url) in versions.items():
                if not date or stamp(date) < since or is_future(stamp(date)):
                    continue
                name = version if version.lower().startswith(label.lower()) else f"{label} {version}"
                row = item(name, known_use.get(slug) or eol_describe(product, release), url, date, "New version",
                           "endoflife.date", suite=suite, license=licence)
                rows.append(classify.classify(row, hint=" ".join(tags), category=category,
                                              category_fallback="Cloud & Infrastructure"))
    return rows


def from_hashicorp(cfg: dict, since: str) -> "list[dict]":
    """Releases from HashiCorp's own release API."""
    rows = []
    for slug, meta in cfg["products"].items():
        url = f"https://api.releases.hashicorp.com/v1/releases/{urllib.parse.quote(slug)}?limit=12"
        for release in net.get_json(url):
            enterprise = release.get("license_class") == "enterprise" or "+ent" in release["version"]
            if release.get("is_prerelease") or enterprise or stamp(release["timestamp_created"]) < since:
                continue
            link = release.get("url_changelog") or release.get("url_project_website") or meta.get("url", "")
            if not link.startswith("https://"):
                link = f"https://releases.hashicorp.com/{slug}/{release['version']}/"
            row = item(f"{meta['name']} {release['version']}", meta["use"], link, release["timestamp_created"],
                       "New version", "HashiCorp Releases", suite="HashiCorp",
                       license=meta.get("license", classify.SOURCE_AVAILABLE))
            rows.append(classify.classify(row, category=meta.get("category", "DevOps & Observability")))
    return rows


def from_jetbrains(cfg: dict, since: str) -> "list[dict]":
    """The latest stable release of each JetBrains product."""
    codes = ",".join(cfg["products"])
    data = net.get_json("https://data.services.jetbrains.com/products/releases?" +
                        urllib.parse.urlencode({"code": codes, "latest": "true", "type": "release"}))
    rows = []
    for code, releases in data.items():
        meta = cfg["products"].get(code)
        for release in releases[:1] if meta else []:
            if not release.get("date") or stamp(release["date"]) < since:
                continue
            licence = classify.PAID if release.get("licenseRequired") else classify.FREE
            row = item(f"{meta['name']} {release['version']}", meta["use"], release.get("notesLink") or meta["url"],
                       release["date"], "New version", "JetBrains", suite="JetBrains",
                       license=meta.get("license", licence))
            rows.append(classify.classify(row, category=meta.get("category", "Developer Tools")))
    return rows


def from_cncf(cfg: dict, since: str) -> "list[dict]":
    """Releases of every active Cloud Native Computing Foundation project (via its primary repository)."""
    projects = {}
    for project in net.get_json("https://landscape.cncf.io/api/projects/all.json"):
        if project.get("maturity") not in cfg["maturity"]:
            continue
        primary = next((repo for repo in project.get("repositories") or [] if repo.get("primary")), None)
        match = re.match(r"https://github\.com/([\w.-]+/[\w.-]+?)/?$", (primary or {}).get("url", ""))
        if match:
            projects[match.group(1).lower()] = project
    repos = github.fetch_repos(projects)
    rows = []
    for full_name, project in projects.items():
        repo = repos.get(full_name)
        if not repo:
            continue
        category = (CNCF_SUBCATEGORIES.get(project.get("subcategory")) or CNCF_CATEGORIES.get(project.get("category"))
                    or "Containers & Kubernetes")
        use = f"{clean(project.get('description'), 150)} (CNCF {project['maturity']})"
        rows += github.release_rows(repo, "CNCF Landscape", project["name"], "CNCF", category, use)
    return rows
