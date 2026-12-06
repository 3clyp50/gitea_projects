"""Configured service origins and minimal OAuth/HTTP transport."""
import base64
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
import os
import re
from urllib.parse import urlencode, urlsplit

import requests
from helpers import plugins
from helpers.secrets import SecretsManager

PROVIDER = "gitea"
PLUGIN = "gitea_projects"
LABEL = "Gitea"
CALLBACK_PATH = "/usr/plugins/" + PLUGIN + "/webui/callback.html"


def configured():
    raw = os.getenv("A0_GITEA_PROJECTS_INSTANCES", "{}")
    try:
        mapping = json.loads(raw)
        if not isinstance(mapping, dict) or not all(isinstance(p, str) and re.fullmatch(r"[A-Z][A-Z0-9_]*", p) for p in mapping.values()):
            raise ValueError
        if len(set(mapping.values())) != len(mapping):
            raise ValueError
        address = (plugins.get_plugin_config(PLUGIN) or {}).get("instance_url", "").strip().rstrip("/")
        if address and address not in {base.rstrip("/") for base in mapping}:
            mapping[address] = None
        output = {}
        for address, prefix in mapping.items():
            parsed = urlsplit(address)
            if (parsed.scheme != "https" or not parsed.hostname or parsed.username is not None
                or parsed.query or parsed.fragment
                or re.search(r"[\\\s%]", address)
                or any(p in (".", "..") for p in parsed.path.split("/"))):
                raise ValueError
            output[address.rstrip("/")] = prefix
        return output
    except (AttributeError, TypeError, ValueError):
        raise ValueError("Enter a valid HTTPS Gitea URL. Check any trusted instance mappings.") from None


def match_remote(value, hosts):
    try:
        return _match_remote(value, hosts)
    except ValueError:
        return None


def _match_remote(value, hosts):
    if re.match(r"^git@[\w.-]+:", value):
        host, path = value[4:].split(":", 1)
        value = "ssh://git@" + host + "/" + path
    parsed = urlsplit(value)
    if (parsed.scheme not in ("https", "ssh") or not parsed.hostname or parsed.password is not None
        or (parsed.username is not None and (parsed.scheme != "ssh" or parsed.username != "git"))
        or parsed.query or parsed.fragment):
        return None
    matches = []
    for base in hosts:
        site = urlsplit(base)
        if parsed.hostname != site.hostname:
            continue
        if parsed.scheme == "https" and (parsed.port or 443) != (site.port or 443):
            continue
        prefix = site.path.rstrip("/") + "/"
        if parsed.path.startswith(prefix):
            path = parsed.path[len(prefix):]
        elif parsed.scheme == "ssh":
            # Gitea SSH clone URLs can omit the HTTP reverse-proxy prefix.
            path = parsed.path.removeprefix("/")
        else:
            continue
        slug = path.removesuffix(".git")
        if not re.fullmatch(r"[\w.-]+/[\w.-]+", slug, re.ASCII) or any(p in (".", "..") for p in slug.split("/")):
            continue
        matches.append(dict(instance=base, slug=slug, url=base + "/" + slug))
    return matches[0] if len(matches) == 1 else None


def setting(prefix, key):
    if not prefix:
        return ""
    name = prefix + "_" + key
    return os.getenv(name) or SecretsManager.get_instance().load_secrets().get(name, "")


def source(prefix, key):
    """Where a credential is configured, without revealing it."""
    if prefix and os.getenv(prefix + "_" + key):
        return "environment"
    return "A0 Secrets" if setting(prefix, key) else ""


def redirect_uri():
    base = os.getenv("A0_PROJECTS_PUBLIC_URL", "").rstrip("/")
    parsed = urlsplit(base)
    if not parsed.hostname or parsed.username is not None or parsed.query or parsed.fragment or not (
            parsed.scheme == "https" or (parsed.scheme == "http" and parsed.hostname in ("localhost", "127.0.0.1", "::1"))):
        raise ValueError("Configure A0_PROJECTS_PUBLIC_URL for OAuth.")
    return base + CALLBACK_PATH


def oauth_ready(prefix):
    return bool(os.getenv("A0_PROJECTS_PUBLIC_URL") and setting(prefix, "CLIENT_ID"))


def begin(base, prefix, state, verifier):
    client = setting(prefix, "CLIENT_ID")
    if not client:
        raise ValueError("Configure this instance's OAuth application first.")
    # Earlier Gitea releases cannot restrict OAuth grants to these scopes.
    version = request(api(base) + "/version").get("version", "")
    match = re.match(r"^v?([0-9]+)\.([0-9]+)(?:[.+-]|$)", version)
    if not match or tuple(map(int, match.groups())) < (1, 23):
        raise ValueError("Scoped sign-in requires Gitea 1.23 or later.")
    args = dict(client_id=client, redirect_uri=redirect_uri(), state=state,
                code_challenge_method="S256", code_challenge=base64.urlsafe_b64encode(
                hashlib.sha256(verifier.encode()).digest()).decode().rstrip("="))
    if PROVIDER == "gitea":
        args.update(response_type="code", scope="read:user " + (
            "write:repository" if allow_push(prefix) else "read:repository"))
    return base + "/login/oauth/authorize?" + urlencode(args)


def allow_push(prefix):
    return bool(prefix) and os.getenv(prefix + "_ALLOW_PUSH", "").lower() == "true"


def request(url, *, token=None, form=None):
    headers = {"Accept": "application/json"}
    if token:
        headers["Authorization"] = "Bearer " + token
    try:
        with requests.Session() as client:
            client.trust_env = False
            response = client.request("POST" if form else "GET", url, headers=headers, data=form,
                                      allow_redirects=False, timeout=(5, 15),
                                      verify=os.getenv("REQUESTS_CA_BUNDLE") or True)
        if not 200 <= response.status_code < 300:
            raise ValueError(f"{LABEL} returned HTTP {response.status_code}. Check account and repository access.")
        return response.json()
    except requests.RequestException:
        raise ValueError(f"Could not contact {LABEL}. Check the instance URL and network.") from None


def device_ready(prefix):
    """Gitea has no one-time code sign-in."""
    return False


def exchange(base, prefix, code, verifier):
    return grant(base, prefix, dict(code=code, code_verifier=verifier, redirect_uri=redirect_uri(),
                                    grant_type="authorization_code"))


def renew(base, prefix, refresh_token):
    return grant(base, prefix, dict(refresh_token=refresh_token, grant_type="refresh_token"))


def grant(base, prefix, form):
    form["client_id"] = setting(prefix, "CLIENT_ID")
    secret = setting(prefix, "CLIENT_SECRET")
    if secret:
        form["client_secret"] = secret
    result = request(base + "/login/oauth/access_token", form=form)
    if not result.get("access_token"):
        raise ValueError("Authorization expired or was declined. Connect again.")
    return dict(token=result["access_token"], refresh=result.get("refresh_token") or "",
                expires_in=int(result.get("expires_in") or 0))


def api(base):
    return base + "/api/v1"


def account(base, token):
    identity = request(api(base) + "/user", token=token)
    return dict(login=identity["login"], id=str(identity["id"]))


def _optional(url, token):
    """A read the credential may lack permission for. None keeps the rest of the list."""
    try:
        return request(url, token=token)
    except ValueError:
        return None


PAGE = "per_page=" if PROVIDER == "github" else "limit="
PASSED = {"success", "neutral", "skipped"}
PENDING = {"pending", "queued", "in_progress", "waiting", "requested", None}


def checks(base, slug, token, sha):
    """Latest commit statuses and check runs of a commit, counted as passed, failed and pending."""
    commit = api(base) + "/repos/" + slug + "/commits/" + sha
    status = _optional(commit + "/status", token)
    runs = _optional(commit + "/check-runs?" + PAGE + "100", token) if PROVIDER == "github" else None
    if status is None and runs is None:
        return None
    states = [s.get("state") or s.get("status") for s in (status or {}).get("statuses") or []]
    states += [r.get("conclusion") if r.get("status") == "completed" else "pending"
               for r in (runs or {}).get("check_runs") or []]
    counts = dict(passed=0, failed=0, pending=0)
    for state in states:
        counts["passed" if state in PASSED else "pending" if state in PENDING else "failed"] += 1
    return counts


def review(base, slug, token, number, requested):
    """Each reviewer's latest verdict folded into changes, approved, requested or empty."""
    rows = _optional(api(base) + "/repos/" + slug + "/pulls/" + str(number) + "/reviews?" + PAGE + "100", token)
    if not isinstance(rows, list):
        return None
    latest = {}
    for row in rows:
        state = "DISMISSED" if row.get("dismissed") else row.get("state")
        if state in ("APPROVED", "CHANGES_REQUESTED", "REQUEST_CHANGES", "DISMISSED"):
            latest[(row.get("user") or {}).get("login")] = state
    verdicts = set(latest.values())
    if verdicts & {"CHANGES_REQUESTED", "REQUEST_CHANGES"}:
        return "changes"
    return "approved" if "APPROVED" in verdicts else "requested" if requested else ""


def _pull(base, slug, token, row):
    url = base + "/" + slug + ("/pull/" if PROVIDER == "github" else "/pulls/") + str(row["number"])
    reviewers = [user.get("login", "") for user in row.get("requested_reviewers") or []]
    sha = row["head"].get("sha")
    return dict(number=row["number"], title=row["title"], head=row["head"].get("label") or row["head"]["ref"],
                base=row["base"]["ref"], url=url, author=(row.get("user") or {}).get("login", ""),
                draft=bool(row.get("draft")), updated=row.get("updated_at", ""), reviewers=reviewers,
                checks=checks(base, slug, token, sha) if sha else None, checks_url=url + "/checks" if PROVIDER == "github" else url,
                review=review(base, slug, token, row["number"], reviewers))


def pulls(base, slug, token):
    rows = request(api(base) + "/repos/" + slug + "/pulls?state=open&" + PAGE + "20", token=token)
    with ThreadPoolExecutor(8) as pool:
        return list(pool.map(lambda row: _pull(base, slug, token, row), rows[:20]))


def authorization(login, token):
    user = login
    return "Authorization: Basic " + base64.b64encode((user + ":" + token).encode()).decode()
